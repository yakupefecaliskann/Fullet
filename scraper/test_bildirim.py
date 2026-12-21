import argparse
import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import requests

import bildirim as b
from freshness import iso_utc

SIMDI = datetime(2026, 12, 22, 6, 0, tzinfo=timezone.utc)


def _saat_once(saat):
    return iso_utc(SIMDI - timedelta(hours=saat))


def _olay(yakit="Motorin", yon="zam", fark=2.1, saat=3, markalar=("Opet", "Petrol Ofisi"), supheli=False):
    isaret = 1 if yon == "zam" else -1
    return {
        "yakit": yakit, "yon": yon, "fark": fark, "zaman": _saat_once(saat),
        "markalar": {m: abs(fark) * isaret for m in markalar},
        "teyitli": len(markalar) >= 2, "supheli": supheli, "supheli_neden": "oran" if supheli else None,
    }


def _kayit(marka, fiyat, fark=None, saat=None):
    degisim = {"fark": fark, "tarih": _saat_once(saat)} if fark is not None else None
    return {"marka": marka, "fiyat": fiyat, "son_degisim": degisim}


def _beklenti(yakit="Motorin", yon="zam", tutar=2.1, saat=2, durum="beklenen", uygun=True, kaynak=4):
    return {
        "yakit": yakit, "yon": yon, "tutar": tutar, "kaynak_sayisi": kaynak, "karsi_kaynak_sayisi": 0,
        "bildirime_uygun": uygun, "ilk_haber": _saat_once(saat + 20), "son_haber": _saat_once(saat),
        "durum": durum, "gerceklesen_fark": None, "gerceklesme": None,
    }


# Motorin zammı İstanbul'da iki markada, Ankara'da yalnızca Opet'te göründü;
# İzmir'de Opet indirim yaptı (zıt yön), Adana'da değişim olaydan önce.
ILLER = {
    "ISTANBUL": {
        "Motorin": [_kayit("Opet", 87.95, 2.1, 2), _kayit("Petrol Ofisi", 87.7, 2.08, 3), _kayit("Aytemiz", 86.0, -1, 200)],
        "LPG": [_kayit("Petrol Ofisi", 32.5, 0.4, 3)],
    },
    "ANKARA": {"Motorin": [_kayit("Opet", 88.4, 2.1, 1), _kayit("Petrol Ofisi", 88.1)]},
    "IZMIR": {"Motorin": [_kayit("Opet", 85.0, -0.5, 1)]},
    "ADANA": {"Motorin": [_kayit("Opet", 87.0, 2.1, 30)], "LPG": [_kayit("Petrol Ofisi", 33.0, 0.4, 2)]},
}


def _ozet(zam_akisi=(), beklentiler=()):
    return {"zam_akisi": list(zam_akisi), "beklentiler": list(beklentiler)}


def _karar(zam_akisi=(), beklentiler=(), onceki=None, simdi=SIMDI, gonder=True, iller=ILLER):
    if onceki is None:
        onceki = {"surum": 1, "bildirimler": []}
    elif onceki == "ilk":
        onceki = None
    return b.karar_ver(_ozet(zam_akisi, beklentiler), iller, onceki, simdi, gonder)


class KonuTest(unittest.TestCase):
    def test_konu_adlari_sozlesmesi(self):
        self.assertEqual(b.il_konusu("ISTANBUL", "Motorin"), "il_istanbul_motorin")
        self.assertEqual(b.il_konusu("AFYONKARAHISAR", "Kursunsuz 95"), "il_afyonkarahisar_benzin")
        self.assertEqual(b.il_konusu("VAN", "LPG"), "il_van_lpg")
        self.assertEqual(b.beklenti_konusu("Kursunsuz 95"), "beklenti_benzin")
        self.assertEqual(b.KANAL, "zam_bildirimleri")


class BildirilebilirTest(unittest.TestCase):
    TEK = {"LPG": "Petrol Ofisi"}

    def test_teyitli_olay(self):
        self.assertTrue(b.bildirilebilir_mi(_olay(), self.TEK))

    def test_supheli_olay_teyitli_olsa_da_degil(self):
        self.assertFalse(b.bildirilebilir_mi(_olay(supheli=True), self.TEK))

    def test_tek_markali_olay_yalnizca_tek_kaynakli_yakitta(self):
        self.assertTrue(b.bildirilebilir_mi(_olay("LPG", markalar=("Petrol Ofisi",)), self.TEK))
        self.assertFalse(b.bildirilebilir_mi(_olay("LPG", markalar=("TotalEnergies",)), self.TEK))
        self.assertFalse(b.bildirilebilir_mi(_olay("Motorin", markalar=("Petrol Ofisi",)), self.TEK))

    def test_bilinmeyen_yakit(self):
        self.assertFalse(b.bildirilebilir_mi(_olay("Kursunsuz 97"), self.TEK))

    def test_tek_kaynak_il_dosyalarindan(self):
        self.assertEqual(b._tek_kaynak_markalari(ILLER), {"LPG": "Petrol Ofisi"})


class IlMesajlariTest(unittest.TestCase):
    def test_olayin_gorundugu_iller_ve_fiyat_araligi(self):
        self.assertEqual(b.il_mesajlari(_olay(saat=3), ILLER), [
            ("ANKARA", "Ankara: motorin artık 88,40 TL"),
            ("ISTANBUL", "İstanbul: motorin artık 87,70–87,95 TL"),
        ])

    def test_pencere_disi_ve_baska_marka_haric(self):
        # Olayda olmayan markanın (Shell) aynı penceredeki değişimi ile fiyatı sayılmaz.
        iller = {"X": {"Motorin": [_kayit("Opet", 90.0, 2.1, 3), _kayit("Shell", 91.0, 2.1, 3)]}}
        self.assertEqual(b.il_mesajlari(_olay(saat=3, markalar=("Opet", "TP")), iller), [("X", "X: motorin artık 90,00 TL")])

    def test_piyasa_penceresinin_sonu_dahil(self):
        olay = _olay(saat=60)
        sinir = {"X": {"Motorin": [_kayit("Opet", 90.0, 2.1, 12)]}}
        disari = {"X": {"Motorin": [_kayit("Opet", 90.0, 2.1, 11)]}}
        self.assertEqual(len(b.il_mesajlari(olay, sinir)), 1)
        self.assertEqual(b.il_mesajlari(olay, disari), [])

    def test_indirim(self):
        iller = {"IZMIR": {"Motorin": [_kayit("Opet", 85.0, -0.5, 1)]}}
        self.assertEqual(b.il_mesajlari(_olay(yon="indirim", fark=-0.5, saat=2), iller), [("IZMIR", "İzmir: motorin artık 85,00 TL")])


class GerceklesenKararTest(unittest.TestCase):
    def test_teyitli_zam_her_il_konusuna(self):
        akis, gonderilecek = _karar([_olay(saat=3)])
        [kayit] = akis["bildirimler"]
        self.assertEqual(kayit, {
            "kimlik": f"gerceklesti:Motorin:zam:{_saat_once(3)}", "tur": "gerceklesti", "yakit": "Motorin",
            "yon": "zam", "tutar": 2.1, "baslik": "Motorine 2,10 TL zam geldi", "metin": "2 marka uyguladı.",
            "olay_zamani": _saat_once(3), "konu_sayisi": 2, "karar": iso_utc(SIMDI), "gonderim": "planlandi",
        })
        self.assertEqual([(m["konu"], m["metin"]) for m in gonderilecek], [
            ("il_ankara_motorin", "Ankara: motorin artık 88,40 TL"),
            ("il_istanbul_motorin", "İstanbul: motorin artık 87,70–87,95 TL"),
        ])
        self.assertEqual({(m["kimlik"], m["tur"], m["yakit"], m["baslik"]) for m in gonderilecek},
                         {(kayit["kimlik"], "gerceklesti", "Motorin", "Motorine 2,10 TL zam geldi")})
        self.assertEqual((akis["surum"], akis["guncelleme"]), (1, iso_utc(SIMDI)))

    def test_indirim_ve_lpg_basligi(self):
        akis, _ = _karar([_olay("LPG", fark=0.4, saat=3, markalar=("Petrol Ofisi",)),
                          _olay("Kursunsuz 95", "indirim", -1.25, saat=4)])
        self.assertEqual([k["baslik"] for k in akis["bildirimler"]],
                         ["LPG'ye 0,40 TL zam geldi", "Benzine 1,25 TL indirim geldi"])
        self.assertEqual(akis["bildirimler"][1]["tutar"], 1.25)

    def test_24_saatten_eski_olay_bildirilmez(self):
        self.assertEqual(_karar([_olay(saat=24)])[0]["bildirimler"][0]["olay_zamani"], _saat_once(24))
        self.assertEqual(_karar([_olay(saat=24.1)])[0]["bildirimler"], [])

    def test_teyitsiz_ve_supheli_bildirilmez(self):
        akis, gonderilecek = _karar([_olay(markalar=("Opet",)), _olay("LPG", supheli=True)])
        self.assertEqual((akis["bildirimler"], gonderilecek), ([], []))

    def test_firebase_yoksa_kuru(self):
        akis, gonderilecek = _karar([_olay()], gonder=False)
        self.assertEqual([k["gonderim"] for k in akis["bildirimler"]], ["kuru"])
        self.assertEqual(gonderilecek, [])

    def test_ilk_kurulumda_gonderilmeden_yazilir(self):
        akis, gonderilecek = _karar([_olay()], onceki="ilk")
        self.assertEqual([k["gonderim"] for k in akis["bildirimler"]], ["ilk_kurulum"])
        self.assertEqual(gonderilecek, [])

    def test_ayni_olay_ikinci_kez_gonderilmez(self):
        ilk, _ = _karar([_olay()])
        akis, gonderilecek = _karar([_olay()], onceki=ilk, simdi=SIMDI + timedelta(hours=1))
        self.assertEqual((akis["bildirimler"], gonderilecek), (ilk["bildirimler"], []))
        self.assertEqual(akis["guncelleme"], iso_utc(SIMDI + timedelta(hours=1)))

    def test_soguma_olay_zamanina_gore(self):
        ilk, _ = _karar([_olay(saat=20)])
        # Aynı yakıt ve yönde 10 sa sonra başlayan ikinci olay: aynı zammın geç kalan markası.
        akis, gonderilecek = _karar([_olay(saat=10)], onceki=ilk)
        self.assertEqual((len(akis["bildirimler"]), gonderilecek), (1, []))
        # Zıt yön, başka yakıt ve 24 sa sonraki olay geçer.
        akis, _ = _karar([_olay(saat=10, yon="indirim", fark=-1), _olay("Kursunsuz 95", saat=10)], onceki=ilk)
        self.assertEqual(len(akis["bildirimler"]), 3)
        sonra, _ = _karar([_olay(saat=20)], onceki=ilk, simdi=SIMDI + timedelta(hours=10))
        akis, _ = _karar([_olay(saat=-4)], onceki=sonra, simdi=SIMDI + timedelta(hours=10))
        self.assertEqual(len(akis["bildirimler"]), 2)

    def test_ayni_kosuda_iki_yakin_olaydan_biri(self):
        akis, _ = _karar([_olay(saat=2), _olay(saat=12)])
        self.assertEqual([k["olay_zamani"] for k in akis["bildirimler"]], [_saat_once(2)])

    def test_ilk_kurulum_kaydi_da_sogutur(self):
        ilk, _ = _karar([_olay(saat=5)], onceki="ilk")
        akis, gonderilecek = _karar([_olay(saat=2)], onceki=ilk, simdi=SIMDI + timedelta(hours=1))
        self.assertEqual((len(akis["bildirimler"]), gonderilecek), (1, []))


class BeklenenKararTest(unittest.TestCase):
    def test_uygun_beklenti_ulke_konusuna(self):
        akis, gonderilecek = _karar(beklentiler=[_beklenti()])
        [kayit] = akis["bildirimler"]
        self.assertEqual(kayit["baslik"], "Motorine 2,10 TL zam bekleniyor")
        self.assertEqual(kayit["metin"], "4 haber kaynağı yazıyor. Kesinleşmedi; uygulanırsa ayrıca bildiririz.")
        self.assertEqual((kayit["tur"], kayit["konu_sayisi"], kayit["olay_zamani"]), ("beklenen", 1, _saat_once(2)))
        self.assertEqual(kayit["kimlik"], f"beklenti:Motorin:zam:{_saat_once(22)}")
        self.assertEqual([(m["konu"], m["metin"]) for m in gonderilecek], [("beklenti_motorin", kayit["metin"])])

    def test_tutarsiz_beklenti(self):
        [kayit] = _karar(beklentiler=[_beklenti("LPG", "indirim", None)])[0]["bildirimler"]
        self.assertEqual((kayit["baslik"], kayit["tutar"]), ("LPG'ye indirim bekleniyor", None))

    def test_uygun_olmayanlar(self):
        beklentiler = [_beklenti(uygun=False), _beklenti(durum="gerceklesti"), _beklenti(durum="yansimadi"),
                       _beklenti(saat=25), _beklenti("Kursunsuz 97")]
        self.assertEqual(_karar(beklentiler=beklentiler)[0]["bildirimler"], [])

    def test_soguma_72_saat_karar_zamanina_gore(self):
        ilk, _ = _karar(beklentiler=[_beklenti(saat=1)], simdi=SIMDI - timedelta(hours=71))
        yeni = _beklenti(saat=1)
        yeni["ilk_haber"] = _saat_once(5)
        self.assertEqual(len(_karar(beklentiler=[yeni], onceki=ilk)[0]["bildirimler"]), 1)
        ilk, _ = _karar(beklentiler=[_beklenti(saat=1)], simdi=SIMDI - timedelta(hours=73))
        self.assertEqual(len(_karar(beklentiler=[yeni], onceki=ilk)[0]["bildirimler"]), 2)

    def test_uzun_suren_beklenti_ayni_kimlikle_tekrarlanmaz(self):
        # Haber 72 sa'ten uzun sürerse soğuma biter ama kimlik (ilk haber) aynıdır:
        # akışta aynı kimlikli iki kayıt olmamalı.
        ilk, _ = _karar(beklentiler=[_beklenti(saat=1)], simdi=SIMDI - timedelta(hours=80))
        ayni = _beklenti(saat=1)
        ayni["ilk_haber"] = ilk["bildirimler"][0]["kimlik"].split(":", 3)[3]
        akis, gonderilecek = _karar(beklentiler=[ayni], onceki=ilk)
        self.assertEqual((akis["bildirimler"], gonderilecek), (ilk["bildirimler"], []))

    def test_beklenti_gerceklesen_bildirimini_engellemez(self):
        akis, _ = _karar([_olay(saat=1)], [_beklenti(saat=3)])
        self.assertEqual([k["tur"] for k in akis["bildirimler"]], ["gerceklesti", "beklenen"])


class AkisTest(unittest.TestCase):
    def _eski(self, gun, sira=0):
        karar = iso_utc(SIMDI - timedelta(days=gun, minutes=sira))
        return {"kimlik": f"eski:{gun}:{sira}", "tur": "beklenen", "yakit": "LPG", "yon": "zam", "karar": karar,
                "olay_zamani": karar}

    def test_30_gunden_eski_kayit_duser_yeni_en_basta(self):
        onceki = {"surum": 1, "bildirimler": [self._eski(31), self._eski(29)]}
        akis, _ = _karar([_olay()], onceki=onceki)
        self.assertEqual([k["kimlik"].split(":")[0] for k in akis["bildirimler"]], ["gerceklesti", "eski"])
        self.assertEqual(akis["bildirimler"][1]["kimlik"], "eski:29:0")

    def test_en_cok_200_kayit(self):
        onceki = {"surum": 1, "bildirimler": [self._eski(1, i) for i in range(250)]}
        akis, _ = _karar(onceki=onceki)
        self.assertEqual(len(akis["bildirimler"]), b.AKIS_UZUNLUGU)
        self.assertEqual(akis["bildirimler"][-1]["kimlik"], "eski:1:199")


class FcmMesajiTest(unittest.TestCase):
    def test_bicim(self):
        mesaj = {"konu": "il_istanbul_motorin", "baslik": "Motorine 2,10 TL zam geldi", "metin": "İstanbul: motorin artık 87,70 TL",
                 "tur": "gerceklesti", "kimlik": "gerceklesti:Motorin:zam:2026-12-22T03:00:00Z", "yakit": "Motorin"}
        self.assertEqual(b.fcm_mesaji(mesaj), {"message": {
            "topic": "il_istanbul_motorin",
            "notification": {"title": "Motorine 2,10 TL zam geldi", "body": "İstanbul: motorin artık 87,70 TL"},
            "data": {"tur": "gerceklesti", "kimlik": "gerceklesti:Motorin:zam:2026-12-22T03:00:00Z", "yakit": "Motorin"},
            "android": {"priority": "high", "ttl": "43200s",
                        "notification": {"channel_id": "zam_bildirimleri", "tag": "gerceklesti_motorin"}},
        }})


def _yanit(durum, govde=b"{}"):
    yanit = requests.Response()
    yanit.status_code = durum
    yanit._content = govde if isinstance(govde, bytes) else json.dumps(govde).encode()
    yanit.url = "https://ornek.invalid"
    return yanit


class _SahteOturum:
    def __init__(self, *yanitlar):
        self.yanitlar = list(yanitlar)
        self.cagrilar = []

    def _sonraki(self, *args, **kwargs):
        self.cagrilar.append((args, kwargs))
        yanit = self.yanitlar.pop(0)
        if isinstance(yanit, Exception):
            raise yanit
        return yanit

    get = post = _sonraki


class OncekiAkisTest(unittest.TestCase):
    URL = "https://ornek.invalid/veri/v1/bildirimler.json"

    def test_404_ilk_kurulum(self):
        self.assertIsNone(b.onceki_akisi_oku(self.URL, _SahteOturum(_yanit(404))))

    def test_gecerli_akis(self):
        oturum = _SahteOturum(_yanit(200, {"surum": 1, "bildirimler": []}))
        self.assertEqual(b.onceki_akisi_oku(self.URL, oturum), {"surum": 1, "bildirimler": []})
        (args, _), = oturum.cagrilar
        self.assertEqual(args, (self.URL,))

    def test_diger_hatalar_istisna(self):
        with self.assertRaises(requests.HTTPError):
            b.onceki_akisi_oku(self.URL, _SahteOturum(_yanit(500)))
        with self.assertRaises(ValueError):
            b.onceki_akisi_oku(self.URL, _SahteOturum(_yanit(200, {"surum": 2, "bildirimler": []})))
        with self.assertRaises(ValueError):
            b.onceki_akisi_oku(self.URL, _SahteOturum(_yanit(200, b"<html>")))


class OncekiDosyaTest(unittest.TestCase):
    def setUp(self):
        self.kok = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.kok, True)
        self.yol = os.path.join(self.kok, "bildirimler.json")

    def _yaz(self, icerik):
        with open(self.yol, "w", encoding="utf-8") as f:
            f.write(icerik if isinstance(icerik, str) else json.dumps(icerik))

    def test_dosya_yoksa_ilk_kurulum(self):
        self.assertIsNone(b.onceki_akisi_dosyadan(self.yol))

    def test_gecerli_dosya(self):
        self._yaz({"surum": 1, "guncelleme": "x", "bildirimler": []})
        self.assertEqual(b.onceki_akisi_dosyadan(self.yol)["bildirimler"], [])

    def test_bozuk_dosya_istisna(self):
        for icerik in ({"surum": 2, "bildirimler": []}, {"surum": 1}, [], "{yarım"):
            self._yaz(icerik)
            with self.assertRaises(ValueError, msg=str(icerik)):
                b.onceki_akisi_dosyadan(self.yol)


class GonderTest(unittest.TestCase):
    MESAJ = {"konu": "beklenti_motorin", "baslik": "b", "metin": "m", "tur": "beklenen", "kimlik": "k", "yakit": "Motorin"}

    def test_basarili(self):
        oturum = _SahteOturum(_yanit(200), _yanit(200))
        self.assertEqual(b.gonder([self.MESAJ, self.MESAJ], "fullet-x", "belirtec", oturum), [])
        (args, kwargs) = oturum.cagrilar[0]
        self.assertEqual(args, ("https://fcm.googleapis.com/v1/projects/fullet-x/messages:send",))
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer belirtec")
        self.assertEqual(kwargs["json"], b.fcm_mesaji(self.MESAJ))

    def test_hata_digerlerini_durdurmaz(self):
        oturum = _SahteOturum(_yanit(404, b"topic yok"), requests.ConnectionError("x"), _yanit(200))
        hatalar = b.gonder([self.MESAJ] * 3, "p", "t", oturum)
        self.assertEqual(hatalar, [("beklenti_motorin", "HTTP 404: topic yok"), ("beklenti_motorin", "ConnectionError")])
        self.assertEqual(len(oturum.cagrilar), 3)

    def test_post_okuma_hatasi_yeniden_denenmez(self):
        oturum = b._oturum("POST")
        retry = oturum.get_adapter("https://fcm.googleapis.com").max_retries
        self.assertEqual((retry.read, retry.allowed_methods), (0, frozenset({"POST"})))
        self.assertIsNone(b._oturum("GET").get_adapter("https://x").max_retries.read)


def _yayin_klasoru(kok, ozet):
    v1 = os.path.join(kok, "v1")
    os.makedirs(os.path.join(v1, "il"))
    iller = {}
    for il, yakitlar in ILLER.items():
        dosya = f"il/{il.lower()}.json"
        iller[il] = {"ad": il, "dosya": dosya}
        with open(os.path.join(v1, dosya), "w", encoding="utf-8") as f:
            json.dump({"surum": 1, "il": il, "yakitlar": yakitlar}, f)
    with open(os.path.join(v1, "ozet.json"), "w", encoding="utf-8") as f:
        json.dump({**ozet, "surum": 1, "iller": iller}, f)
    return v1


def _oku(yol):
    with open(yol, encoding="utf-8") as f:
        return json.load(f)


class KararKomutuTest(unittest.TestCase):
    def _kos(self, okuyucu, gonder=True):
        kok = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, kok, True)
        v1 = _yayin_klasoru(kok, _ozet([_olay()]))
        args = argparse.Namespace(klasor=kok, onceki_url="u", onceki_dosya=None, gonder=gonder)
        cikti = io.StringIO()
        with contextlib.redirect_stdout(cikti):
            kod = b.karar_komutu(args, okuyucu, SIMDI)
        return kod, kok, v1, cikti.getvalue()

    def test_akis_yayina_gonderilecek_disariya(self):
        kod, kok, v1, cikti = self._kos(lambda url: {"surum": 1, "bildirimler": []})
        self.assertEqual(kod, 0)
        self.assertEqual(len(_oku(os.path.join(v1, "bildirimler.json"))["bildirimler"]), 1)
        self.assertEqual(len(_oku(os.path.join(kok, "gonderilecek.json"))["mesajlar"]), 2)
        self.assertIn("planlandi: Motorine 2,10 TL zam geldi (2 konu, olaydan 3.0 sa sonra)", cikti)

    def test_onceki_okunamazsa_hicbir_sey_yazilmaz(self):
        hatalar = (requests.ConnectionError("dns"), PermissionError("önbellek dosyası okunamadı"),
                   ValueError("biçim"))
        for hata in hatalar:
            def okuyucu(kaynak, hata=hata):
                raise hata
            kod, kok, v1, cikti = self._kos(okuyucu)
            self.assertEqual(kod, 1, type(hata).__name__)
            self.assertFalse(os.path.exists(os.path.join(v1, "bildirimler.json")))
            self.assertFalse(os.path.exists(os.path.join(kok, "gonderilecek.json")))
            self.assertIn("[FAIL]", cikti)

    def test_ilk_kurulum_uyarisi(self):
        kod, kok, _, cikti = self._kos(lambda url: None)
        self.assertEqual(kod, 0)
        self.assertIn("ilk kurulum", cikti)
        self.assertEqual(_oku(os.path.join(kok, "gonderilecek.json")), {"mesajlar": []})

    def test_onceki_dosyadan_ikinci_koşuda_tekrar_yok(self):
        kok = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, kok, True)
        v1 = _yayin_klasoru(kok, _ozet([_olay()]))
        onceki = os.path.join(kok, "onceki.json")
        argv = ["karar", "--klasor", kok, "--onceki-dosya", onceki, "--gonder"]
        cikti = io.StringIO()
        with contextlib.redirect_stdout(cikti), mock.patch.object(b, "datetime", wraps=datetime) as saat:
            saat.now.return_value = SIMDI
            self.assertEqual(b.main(argv), 0)  # dosya yok: ilk kurulum, gönderim yok
            self.assertEqual(_oku(os.path.join(kok, "gonderilecek.json")), {"mesajlar": []})
            shutil.copy(os.path.join(v1, "bildirimler.json"), onceki)
            self.assertEqual(b.main(argv), 0)
        self.assertIn("ilk kurulum", cikti.getvalue())
        self.assertEqual(_oku(os.path.join(kok, "gonderilecek.json")), {"mesajlar": []})
        self.assertEqual([k["gonderim"] for k in _oku(os.path.join(v1, "bildirimler.json"))["bildirimler"]], ["ilk_kurulum"])

    def test_onceki_kaynagi_zorunlu_ve_tek(self):
        with contextlib.redirect_stderr(io.StringIO()):
            for argv in (["karar", "--klasor", "k"], ["karar", "--klasor", "k", "--onceki-dosya", "a", "--onceki-url", "b"]):
                with self.assertRaises(SystemExit):
                    b.main(argv)

    def test_konusuz_olay_uyarisi(self):
        with mock.patch.object(b, "il_mesajlari", return_value=[]):
            _, _, _, cikti = self._kos(lambda url: {"surum": 1, "bildirimler": []})
        self.assertIn("(0 konu", cikti)
        self.assertIn("[WARN] gerceklesti:Motorin:zam:", cikti)


class GonderKomutuTest(unittest.TestCase):
    def _dosya(self, mesajlar):
        yol = os.path.join(tempfile.mkdtemp(), "gonderilecek.json")
        with open(yol, "w", encoding="utf-8") as f:
            json.dump({"mesajlar": mesajlar}, f)
        return argparse.Namespace(dosya=yol)

    def _kos(self, mesajlar, ortam, oturum=None):
        cikti = io.StringIO()
        with mock.patch.dict(os.environ, ortam, clear=False), contextlib.redirect_stdout(cikti):
            os.environ.pop("FIREBASE_SERVICE_ACCOUNT", None) if not ortam else None
            kod = b.gonder_komutu(self._dosya(mesajlar), lambda hesap: f"belirtec-{hesap['project_id']}", oturum)
        return kod, cikti.getvalue()

    def test_mesaj_yoksa_anahtar_gerekmez(self):
        self.assertEqual(self._kos([], {})[0], 0)

    def test_anahtar_yoksa_kirmizi(self):
        kod, cikti = self._kos([GonderTest.MESAJ], {})
        self.assertEqual(kod, 1)
        self.assertIn("FIREBASE_SERVICE_ACCOUNT yok; 1 mesaj", cikti)

    def test_gonderim(self):
        ortam = {"FIREBASE_SERVICE_ACCOUNT": json.dumps({"project_id": "fullet-x"})}
        oturum = _SahteOturum(_yanit(200))
        kod, cikti = self._kos([GonderTest.MESAJ], ortam, oturum)
        self.assertEqual(kod, 0)
        self.assertIn("1/1 mesaj gönderildi", cikti)
        self.assertEqual(oturum.cagrilar[0][1]["headers"]["Authorization"], "Bearer belirtec-fullet-x")

    def test_kismi_hata_kirmizi(self):
        ortam = {"FIREBASE_SERVICE_ACCOUNT": json.dumps({"project_id": "p"})}
        kod, cikti = self._kos([GonderTest.MESAJ] * 2, ortam, _SahteOturum(_yanit(200), _yanit(500, b"x")))
        self.assertEqual(kod, 1)
        self.assertIn("[FAIL] 1/2 mesaj gönderildi.", cikti)


if __name__ == "__main__":
    unittest.main()
