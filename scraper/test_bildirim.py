import argparse
import contextlib
import io
import json
import re
import os
import shutil
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import requests
from urllib3.exceptions import MaxRetryError, NewConnectionError, ProtocolError

import bildirim as b
from freshness import iso_utc
from is_akisi_metni import alt_blok, is_blogu, oku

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

    def test_ilce_fiyati_farkli_markada_il_ici_aralik_yazilir(self):
        """Total ve TP ilçe ilçe fiyat verir: marka başına tek fiyat ilin aralığını gizlerdi."""
        opet = _kayit("Opet", 87.95, 2.1, 2)
        total = {**_kayit("TotalEnergies", 88.0, 2.1, 2), "en_dusuk": 87.4, "en_yuksek": 89.1}
        olay = _olay(saat=3, markalar=("Opet", "TotalEnergies"))
        self.assertEqual(b.il_mesajlari(olay, {"VAN": {"Motorin": [opet, total]}}),
                         [("VAN", "Van: motorin artık 87,40–89,10 TL")])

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

    def test_pencereden_eski_olay_bildirilmez(self):
        # Bir gün ve sessiz saatler (22:00–08:00).
        self.assertEqual(_karar([_olay(saat=34)])[0]["bildirimler"][0]["olay_zamani"], _saat_once(34))
        self.assertEqual(_karar([_olay(saat=34.1)])[0]["bildirimler"], [])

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
        # Zıt yön ve başka yakıt geçer.
        akis, _ = _karar([_olay(saat=10, yon="indirim", fark=-1), _olay("Kursunsuz 95", saat=10)], onceki=ilk)
        self.assertEqual(len(akis["bildirimler"]), 3)

    def test_art_arda_iki_gecenin_degisimi_ayri_bildirilir(self):
        # 31 Aralık ve 1 Ocak motorin indirimleri: ikisi de 00:20 koşusunda, 23:59:59 arayla.
        ilk, _ = _karar([_olay(saat=27)])
        ikinci = {**_olay(saat=3), "zaman": iso_utc(SIMDI - timedelta(hours=3, seconds=1))}
        akis, gonderilecek = _karar([ikinci], onceki=ilk)
        self.assertEqual(len(akis["bildirimler"]), 2)
        self.assertEqual({m["konu"] for m in gonderilecek}, {"il_ankara_motorin", "il_istanbul_motorin"})

    def test_soguma_kosu_araliginin_kati_degil(self):
        # Koşular 6 saat arayla; kat olursa iki olayın sırasını saniyeler belirler.
        self.assertNotEqual(b.GERCEKLESEN_SOGUMA % timedelta(hours=6), timedelta(0))

    def test_ayni_kosuda_iki_yakin_olaydan_biri(self):
        akis, _ = _karar([_olay(saat=2), _olay(saat=12)])
        self.assertEqual([k["olay_zamani"] for k in akis["bildirimler"]], [_saat_once(2)])

    def test_ilk_kurulum_kaydi_da_sogutur(self):
        ilk, _ = _karar([_olay(saat=5)], onceki="ilk")
        akis, gonderilecek = _karar([_olay(saat=2)], onceki=ilk, simdi=SIMDI + timedelta(hours=1))
        self.assertEqual((len(akis["bildirimler"]), gonderilecek), (1, []))


def _kalan(*konular, tur="gerceklesti", yakit="Motorin", yon="zam"):
    return {(tur, yakit, yon, konu) for konu in konular}


class KalanKararTest(unittest.TestCase):
    """Önceki gönderimde telefona gitmeyen mesajlar sonraki kararda tamamlanır."""

    SONRA = SIMDI + timedelta(hours=3)

    def _sonraki(self, zam_akisi=(), beklentiler=(), kalan=(), ilk=None, iller=ILLER):
        ilk = ilk or _karar([_olay()])[0]
        akis, mesajlar = b.karar_ver(_ozet(zam_akisi, beklentiler), iller, ilk, self.SONRA, True, kalan)
        self.assertEqual(akis["bildirimler"], ilk["bildirimler"])  # kalan, akışa yeni kayıt eklemez
        return [(m["konu"], m["metin"]) for m in mesajlar]

    def test_yalnizca_kalan_konuya_guncel_fiyatla(self):
        iller = {**ILLER, "ANKARA": {"Motorin": [_kayit("Opet", 88.9, 2.1, 1)]}}
        self.assertEqual(self._sonraki([_olay()], kalan=_kalan("il_ankara_motorin"), iller=iller),
                         [("il_ankara_motorin", "Ankara: motorin artık 88,90 TL")])

    def test_artik_dogru_olmayan_gonderilmez(self):
        self.assertEqual(self._sonraki(kalan=_kalan("il_ankara_motorin")), [])
        ilk, _ = _karar(beklentiler=[_beklenti()])
        kalan = _kalan("beklenti_motorin", tur="beklenen")
        self.assertEqual(self._sonraki(beklentiler=[_beklenti(durum="gerceklesti")], kalan=kalan, ilk=ilk), [])

    def test_beklentinin_kimligi_degisse_de_tamamlanir(self):
        ilk, _ = _karar(beklentiler=[_beklenti()])
        yeni = {**_beklenti(), "ilk_haber": _saat_once(5)}
        mesajlar = self._sonraki(beklentiler=[yeni], kalan=_kalan("beklenti_motorin", tur="beklenen"), ilk=ilk)
        self.assertEqual([konu for konu, _ in mesajlar], ["beklenti_motorin"])

    def test_ayni_konuya_iki_mesaj_gitmez(self):
        # İkisi de bilinen bildirime yakın: tek kalan mesajı iki olay birden karşılamamalı.
        mesajlar = self._sonraki([_olay(saat=2.5), _olay()], kalan=_kalan("il_ankara_motorin"))
        self.assertEqual([konu for konu, _ in mesajlar], ["il_ankara_motorin"])

    def test_yeni_bildirimle_birlikte(self):
        akis, mesajlar = b.karar_ver(_ozet([_olay(), _olay("LPG", fark=0.4, markalar=("Petrol Ofisi",))]), ILLER,
                                     _karar([_olay()])[0], self.SONRA, True, _kalan("il_istanbul_motorin"))
        self.assertEqual(len(akis["bildirimler"]), 2)
        self.assertEqual([m["konu"] for m in mesajlar], ["il_istanbul_motorin", "il_adana_lpg", "il_istanbul_lpg"])


class SessizSaatTest(unittest.TestCase):
    def test_sinirlar_turkiye_saatiyle(self):
        for saat, sessiz in (("21:59", False), ("22:00", True), ("00:28", True), ("07:59", True), ("08:00", False)):
            an = datetime.fromisoformat(f"2026-12-22T{saat}:00+03:00").astimezone(timezone.utc)
            with self.subTest(saat=saat):
                self.assertEqual(b.sessiz_mi(an), sessiz)

    def test_sabah_haber_kosusu_sessiz_saatten_sonra(self):
        # Bekleyenleri 08:50 TSİ haber koşusu gönderir; bitiş onu geçerse öğleni beklerler.
        zamanlayici = os.path.join(os.path.dirname(__file__), "..", "supabase", "migrations",
                                   "20261223130000_otopilot_zamanlayici.sql")
        with open(zamanlayici, encoding="utf-8") as f:
            self.assertIn("50 5,17 * * *", f.read())
        self.assertFalse(b.sessiz_mi(datetime(2026, 12, 22, 5, 50, tzinfo=timezone.utc)))


class BeklenenKararTest(unittest.TestCase):
    def test_uygun_beklenti_ulke_konusuna(self):
        akis, gonderilecek = _karar(beklentiler=[_beklenti()])
        [kayit] = akis["bildirimler"]
        self.assertEqual(kayit["baslik"], "Motorine 2,10 TL zam bekleniyor")
        self.assertEqual(kayit["metin"], "4 haber kaynağı yazıyor; kesinleşmedi.")
        self.assertEqual((kayit["tur"], kayit["konu_sayisi"], kayit["olay_zamani"]), ("beklenen", 1, _saat_once(2)))
        self.assertEqual(kayit["kimlik"], f"beklenti:Motorin:zam:{_saat_once(22)}")
        self.assertEqual([(m["konu"], m["metin"]) for m in gonderilecek], [("beklenti_motorin", kayit["metin"])])

    def test_beklenen_gun_metne_girer(self):
        [kayit] = _karar(beklentiler=[{**_beklenti(), "beklenen_gun": "2027-01-01"}])[0]["bildirimler"]
        self.assertEqual(kayit["metin"], "1 Ocak için 4 haber kaynağı yazıyor; kesinleşmedi.")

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

    def post(self, *args, **kwargs):
        self.cagrilar.append((args, kwargs))
        yanit = self.yanitlar.pop(0)
        if isinstance(yanit, Exception):
            raise yanit
        return yanit


def _gecerli_kayit(**degisen):
    return {"kimlik": "gerceklesti:Motorin:zam:x", "tur": "gerceklesti", "yakit": "Motorin", "yon": "zam",
            "olay_zamani": _saat_once(3), "karar": _saat_once(0), "gonderim": "kuru", **degisen}


class OncekiAkisTest(unittest.TestCase):
    def setUp(self):
        self.kok = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.kok, True)
        self.yol = os.path.join(self.kok, "bildirimler.json")

    def _yaz(self, icerik):
        with open(self.yol, "w", encoding="utf-8") as f:
            f.write(icerik if isinstance(icerik, str) else json.dumps(icerik))

    def test_dosya_yoksa_ilk_kurulum(self):
        self.assertIsNone(b.onceki_akisi_oku(self.yol))

    def test_gecerli_dosya(self):
        self._yaz({"surum": 1, "guncelleme": "x", "bildirimler": [_gecerli_kayit()]})
        self.assertEqual(len(b.onceki_akisi_oku(self.yol)["bildirimler"]), 1)

    def test_bozuk_dosya_istisna(self):
        for icerik in ({"surum": 2, "bildirimler": []}, {"surum": 1}, [], "{yarım"):
            self._yaz(icerik)
            with self.assertRaises(ValueError, msg=str(icerik)):
                b.onceki_akisi_oku(self.yol)

    def test_bozuk_kayit_karardan_once_yakalanir(self):
        # Denetlenmeseydi _soguk_mu KeyError ya da TypeError atardı (yakalanan hata kümesinde değiller).
        bozuklar = [{}, "metin", _gecerli_kayit(yon=None), _gecerli_kayit(karar="dün"),
                    _gecerli_kayit(olay_zamani=5), {k: v for k, v in _gecerli_kayit().items() if k != "tur"}]
        for kayit in bozuklar:
            self._yaz({"surum": 1, "bildirimler": [_gecerli_kayit(), kayit]})
            with self.subTest(kayit=kayit), self.assertRaisesRegex(ValueError, "1. kayd"):
                b.onceki_akisi_oku(self.yol)


class GonderTest(unittest.TestCase):
    MESAJ = {"konu": "beklenti_motorin", "baslik": "b", "metin": "m", "tur": "beklenen", "kimlik": "k",
             "yakit": "Motorin", "yon": "zam"}

    def test_basarili(self):
        oturum = _SahteOturum(_yanit(200), _yanit(200))
        self.assertEqual(b.gonder([self.MESAJ, self.MESAJ], "fullet-x", "belirtec", oturum), [])
        (args, kwargs) = oturum.cagrilar[0]
        self.assertEqual(args, ("https://fcm.googleapis.com/v1/projects/fullet-x/messages:send",))
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer belirtec")
        self.assertEqual(kwargs["json"], b.fcm_mesaji(self.MESAJ))
        self.assertEqual(kwargs["timeout"], (5, 10))

    def test_hata_digerlerini_durdurmaz(self):
        oturum = _SahteOturum(_yanit(404, b"topic yok"), requests.ConnectionError("x"), _yanit(200))
        hatalar = b.gonder([self.MESAJ] * 3, "p", "t", oturum)
        self.assertEqual([(h.mesaj, h.neden) for h in hatalar],
                         [(self.MESAJ, "HTTP 404: topic yok"), (self.MESAJ, "ConnectionError")])
        self.assertEqual(len(oturum.cagrilar), 3)

    def test_yalnizca_gitmedigi_kesin_olan_yeniden_denenir(self):
        adsiz = MaxRetryError(None, "/", NewConnectionError(None, "ad çözülemedi"))
        kopan = MaxRetryError(None, "/", ProtocolError("bağlantı koptu"))
        for yanit, tekrar in ((_yanit(503), True), (_yanit(429), True), (_yanit(401), True), (_yanit(403), True),
                              (_yanit(400), False), (_yanit(404), False), (_yanit(504), False),
                              (requests.ConnectTimeout("x"), True), (requests.ConnectionError(adsiz), True),
                              (requests.ConnectionError(kopan), False), (requests.ConnectionError("x"), False),
                              (requests.ReadTimeout("x"), False)):
            with self.subTest(yanit=repr(yanit)):
                [hata] = b.gonder([self.MESAJ], "p", "t", _SahteOturum(yanit))
                self.assertEqual(hata.tekrar, tekrar)

    def test_sure_dolunca_kalanlar_gonderilmez(self):
        zamanlar = iter([0.0, 10.0, 479.0, 481.0, 482.0])  # başlangıç, sonra her mesajdan önce
        oturum = _SahteOturum(_yanit(200), _yanit(200))
        hatalar = b.gonder([self.MESAJ] * 4, "p", "t", oturum, saat=lambda: next(zamanlar))
        self.assertEqual(len(oturum.cagrilar), 2)
        self.assertEqual(hatalar, [(self.MESAJ, "gönderim süresi doldu, gönderilmedi", True)] * 2)

    def test_oturum_okuma_hatasini_ve_retry_after_i_yeniden_denemez(self):
        retry = b._oturum().get_adapter("https://fcm.googleapis.com").max_retries
        self.assertEqual((retry.read, retry.allowed_methods, retry.respect_retry_after_header),
                         (0, frozenset({"POST"}), False))
        self.assertIn(429, retry.status_forcelist)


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


BOS_AKIS = {"surum": 1, "bildirimler": []}


class KararKomutuTest(unittest.TestCase):
    def setUp(self):
        self.kok = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.kok, True)
        self.v1 = _yayin_klasoru(self.kok, _ozet([_olay()]))
        self.onceki = os.path.join(self.kok, "onceki.json")
        self.kalan = os.path.join(self.kok, "kalan.json")

    def _kos(self, onceki=BOS_AKIS, gonder=True, deneme=1, simdi=SIMDI):
        """onceki: dosyaya yazılacak akış, metin ya da None (dosya yok)."""
        if onceki is not None:
            with open(self.onceki, "w", encoding="utf-8") as f:
                f.write(onceki if isinstance(onceki, str) else json.dumps(onceki))
        args = argparse.Namespace(klasor=self.kok, onceki_dosya=self.onceki, kalan_dosya=self.kalan,
                                  gonder=gonder, deneme=deneme)
        with contextlib.redirect_stdout(io.StringIO()) as cikti:
            kod = b.karar_komutu(args, simdi)
        return kod, cikti.getvalue()

    def _gonderilecek(self):
        return _oku(os.path.join(self.kok, "gonderilecek.json"))

    def test_akis_yayina_gonderilecek_disariya(self):
        kod, cikti = self._kos(deneme=2)
        self.assertEqual(kod, 0)
        self.assertEqual(len(_oku(os.path.join(self.v1, "bildirimler.json"))["bildirimler"]), 1)
        gonderilecek = self._gonderilecek()
        self.assertEqual((gonderilecek["olusturma"], gonderilecek["deneme"]), (iso_utc(SIMDI), 2))
        self.assertEqual(len(gonderilecek["mesajlar"]), 2)
        self.assertIn("planlandi: Motorine 2,10 TL zam geldi (2 konu, olaydan 3.0 sa sonra)", cikti)
        self.assertIn("[OK] 1 yeni bildirim, 2 mesaj; akışta 1 kayıt.", cikti)

    GECE = datetime(2026, 12, 22, 4, 0, tzinfo=timezone.utc)  # 07:00 TSİ

    def test_sessiz_saatte_onceki_akis_aynen_kalir_sabah_gonderilir(self):
        onceki = {**BOS_AKIS, "guncelleme": "2026-12-21T17:54:00Z"}
        kod, cikti = self._kos(onceki, simdi=self.GECE)
        self.assertEqual(kod, 0)
        self.assertIn("Sessiz saatler (22:00–08:00): karar sabaha bırakıldı.", cikti)
        gece_akisi = _oku(os.path.join(self.v1, "bildirimler.json"))
        self.assertEqual((gece_akisi, self._gonderilecek()["mesajlar"]), (onceki, []))
        self._kos(gece_akisi)
        self.assertEqual(len(self._gonderilecek()["mesajlar"]), 2)

    def test_ilk_kurulum_sessiz_saati_beklemez(self):
        # Beklese gece görülen olaylar sabah toplu bildirim olarak giderdi.
        self._kos(None, simdi=self.GECE)
        self.assertEqual([k["gonderim"] for k in _oku(os.path.join(self.v1, "bildirimler.json"))["bildirimler"]],
                         ["ilk_kurulum"])

    def _kalanla(self, kalan, simdi=SIMDI):
        """İlk karar SIMDI - 1 sa'te verildi; `kalan` onun gönderiminden artan dosyadır."""
        self._kos(simdi=SIMDI - timedelta(hours=1))
        onceki = _oku(os.path.join(self.v1, "bildirimler.json"))
        with open(self.kalan, "w", encoding="utf-8") as f:
            f.write(kalan if isinstance(kalan, str) else json.dumps(kalan))
        _, cikti = self._kos(onceki, simdi=simdi)
        return [m["konu"] for m in self._gonderilecek()["mesajlar"]], cikti

    ANKARA = {"tur": "gerceklesti", "yakit": "Motorin", "yon": "zam", "konu": "il_ankara_motorin"}

    def test_onceki_gonderimin_kalani_tamamlanir(self):
        konular, cikti = self._kalanla({"karar": _saat_once(1), "mesajlar": [self.ANKARA]})
        self.assertEqual(konular, ["il_ankara_motorin"])
        self.assertIn("Önceki gönderimden 1 mesaj kalmıştı, 1 tanesi bu koşuda gidiyor.", cikti)

    def test_baska_kararin_ya_da_bozuk_kalan_yok_sayilir(self):
        # Araya giren karar kalanları devralmıştır; onun gönderimi yarıda ölse de ikinci kez gitmemeli.
        self.assertEqual(self._kalanla({"karar": _saat_once(5), "mesajlar": [self.ANKARA]})[0], [])
        for bozuk in ("{yarım", [], {"karar": _saat_once(1), "mesajlar": [{"tur": "gerceklesti"}]}):
            with self.subTest(bozuk=bozuk):
                konular, cikti = self._kalanla(bozuk)
                self.assertEqual(konular, [])
                self.assertIn("[WARN] Gönderilemeyen bildirimler okunamadı", cikti)

    def test_yalnizca_yeni_kayitlar_yeni_sayilir(self):
        eski = _gecerli_kayit(kimlik="beklenti:LPG:indirim:x", tur="beklenen", yakit="LPG", yon="indirim",
                              karar=iso_utc(SIMDI))  # aynı karar zamanı: yeni sanılmamalı
        _, cikti = self._kos({"surum": 1, "bildirimler": [eski]})
        self.assertIn("[OK] 1 yeni bildirim, 2 mesaj; akışta 2 kayıt.", cikti)

    def _okunamadi(self, kod, cikti):
        self.assertEqual(kod, 1)
        self.assertFalse(os.path.exists(os.path.join(self.v1, "bildirimler.json")))
        self.assertFalse(os.path.exists(os.path.join(self.kok, "gonderilecek.json")))
        self.assertIn("[FAIL] Önceki bildirim akışı okunamadı", cikti)

    def test_onceki_bozuksa_hicbir_sey_yazilmaz(self):
        for onceki in ("{yarım", {"surum": 2, "bildirimler": []}):
            with self.subTest(onceki=onceki):
                self._okunamadi(*self._kos(onceki))

    def test_onceki_yolu_okunamazsa_hicbir_sey_yazilmaz(self):
        os.mkdir(self.onceki)  # var ama dosya değil: OSError, ilk kurulum değil
        self._okunamadi(*self._kos(None))

    def test_ilk_kurulum_uyarisi(self):
        kod, cikti = self._kos(None)
        self.assertEqual(kod, 0)
        self.assertIn("ilk kurulum", cikti)
        self.assertEqual(self._gonderilecek()["mesajlar"], [])

    def test_ilk_kurulumdan_sonra_ikinci_kosuda_tekrar_yok(self):
        argv = ["karar", "--klasor", self.kok, "--onceki-dosya", self.onceki, "--kalan-dosya", self.kalan, "--gonder"]
        with contextlib.redirect_stdout(io.StringIO()), mock.patch.object(b, "datetime", wraps=datetime) as saat:
            saat.now.return_value = SIMDI
            self.assertEqual(b.main(argv), 0)  # dosya yok: ilk kurulum, gönderim yok
            self.assertEqual(self._gonderilecek()["mesajlar"], [])
            shutil.copy(os.path.join(self.v1, "bildirimler.json"), self.onceki)
            self.assertEqual(b.main(argv), 0)
        self.assertEqual(self._gonderilecek()["mesajlar"], [])
        akis = _oku(os.path.join(self.v1, "bildirimler.json"))["bildirimler"]
        self.assertEqual([k["gonderim"] for k in akis], ["ilk_kurulum"])

    def test_onceki_dosya_zorunlu(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            b.main(["karar", "--klasor", "k"])

    def test_konusuz_olay_uyarisi(self):
        with mock.patch.object(b, "il_mesajlari", return_value=[]):
            _, cikti = self._kos()
        self.assertIn("(0 konu", cikti)
        self.assertIn("[WARN] gerceklesti:Motorin:zam:", cikti)


class GonderKomutuTest(unittest.TestCase):
    ANAHTAR = {"FIREBASE_SERVICE_ACCOUNT": json.dumps({"project_id": "fullet-x"})}

    def setUp(self):
        self.kok = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.kok, True)

    def _kos(self, mesajlar, ortam, oturum=None, deneme=1, karar_denemesi=1, saat_once=0.5,
             belirtec_al=lambda hesap: f"belirtec-{hesap['project_id']}", saat=time.monotonic):
        yol = os.path.join(self.kok, "gonderilecek.json")
        with open(yol, "w", encoding="utf-8") as f:
            json.dump({"olusturma": _saat_once(saat_once), "deneme": karar_denemesi, "mesajlar": mesajlar}, f)
        self.kalan = os.path.join(self.kok, "bildirim-kalan", "kalan.json")
        args = argparse.Namespace(dosya=yol, deneme=deneme, kalan_dosya=self.kalan)
        with mock.patch.dict(os.environ, ortam, clear=False), contextlib.redirect_stdout(io.StringIO()) as cikti:
            if "FIREBASE_SERVICE_ACCOUNT" not in ortam:
                os.environ.pop("FIREBASE_SERVICE_ACCOUNT", None)
            kod = b.gonder_komutu(args, belirtec_al, oturum, SIMDI, saat)
        return kod, cikti.getvalue()

    def test_belirtec_alinamazsa_kontrollu_hata(self):
        def bozuk(hesap):
            raise RuntimeError("invalid_grant: Invalid JWT Signature.")
        oturum = _SahteOturum()
        kod, cikti = self._kos([GonderTest.MESAJ], self.ANAHTAR, oturum, belirtec_al=bozuk)
        self.assertEqual(kod, 1)
        self.assertIn("[FAIL] Firebase erişim belirteci alınamadı (RuntimeError: invalid_grant", cikti)
        self.assertEqual(oturum.cagrilar, [])

    def test_sure_belirtec_istegini_de_kapsar(self):
        # Belirteç 8 dakikadan uzun sürdüyse hiçbir mesaj denenmez.
        saatler = iter([0, 500, 500])
        oturum = _SahteOturum(_yanit(200))
        kod, cikti = self._kos([GonderTest.MESAJ], self.ANAHTAR, oturum, saat=lambda: next(saatler))
        self.assertEqual(kod, 1)
        self.assertIn("gönderim süresi doldu", cikti)
        self.assertEqual(oturum.cagrilar, [])

    def test_mesaj_yoksa_anahtar_gerekmez(self):
        self.assertEqual(self._kos([], {})[0], 0)

    def test_anahtar_yoksa_kirmizi(self):
        kod, cikti = self._kos([GonderTest.MESAJ], {})
        self.assertEqual(kod, 1)
        self.assertIn("FIREBASE_SERVICE_ACCOUNT yok; 1 mesaj", cikti)

    def test_bozuk_anahtar_kirmizi(self):
        for ham in ("{yarım", json.dumps({"type": "service_account"}), json.dumps(["x"])):
            with self.subTest(ham=ham):
                kod, cikti = self._kos([GonderTest.MESAJ], {"FIREBASE_SERVICE_ACCOUNT": ham}, _SahteOturum())
                self.assertEqual(kod, 1)
                self.assertIn("servis hesabı JSON'u değil ya da project_id yok; 1 mesaj", cikti)

    def test_gonderim(self):
        oturum = _SahteOturum(_yanit(200))
        kod, cikti = self._kos([GonderTest.MESAJ], self.ANAHTAR, oturum)
        self.assertEqual(kod, 0)
        self.assertIn("1/1 mesaj gönderildi", cikti)
        self.assertEqual(oturum.cagrilar[0][1]["headers"]["Authorization"], "Bearer belirtec-fullet-x")

    def test_kismi_hata_kirmizi(self):
        kod, cikti = self._kos([GonderTest.MESAJ] * 2, self.ANAHTAR, _SahteOturum(_yanit(200), _yanit(500, b"x")))
        self.assertEqual(kod, 1)
        self.assertIn("[FAIL] 1/2 mesaj gönderildi.", cikti)

    def test_kalan_dosyasini_sonraki_karar_okur(self):
        ankara = {**GonderTest.MESAJ, "konu": "il_ankara_motorin", "tur": "gerceklesti"}
        self._kos([GonderTest.MESAJ, ankara], self.ANAHTAR, _SahteOturum(_yanit(200), _yanit(503)), saat_once=1)
        self.assertEqual(b.kalani_oku(self.kalan, {"guncelleme": _saat_once(1)}),
                         {("gerceklesti", "Motorin", "zam", "il_ankara_motorin")})

    def test_kalan_yoksa_dosya_yazilmaz(self):
        self._kos([GonderTest.MESAJ], self.ANAHTAR, _SahteOturum(_yanit(200)))
        self.assertFalse(os.path.exists(self.kalan))

    def test_kabul_ve_kalan_sayisi_adim_ciktisina_yazilir(self):
        adim = os.path.join(self.kok, "cikti")
        for oturum, anahtar, deneme, beklenen in (
                (_SahteOturum(_yanit(200), _yanit(500, b"x")), self.ANAHTAR, 1, "kabul=1\nkalan=1\n"),
                (_SahteOturum(_yanit(200), _yanit(400, b"x")), self.ANAHTAR, 1, "kabul=1\nkalan=0\n"),
                (_SahteOturum(), {}, 1, "kabul=0\nkalan=2\n"),
                (_SahteOturum(), self.ANAHTAR, 2, "kabul=yeniden\nkalan=0\n")):
            open(adim, "w", encoding="utf-8").close()
            self._kos([GonderTest.MESAJ] * 2, {**anahtar, "GITHUB_OUTPUT": adim}, oturum, deneme=deneme)
            with open(adim, encoding="utf-8") as f:
                self.assertEqual(f.read(), beklenen)

    def test_yeniden_calistirmada_gonderilmez(self):
        oturum = _SahteOturum()
        kod, cikti = self._kos([GonderTest.MESAJ] * 3, self.ANAHTAR, oturum, deneme=2, karar_denemesi=1)
        self.assertEqual((kod, oturum.cagrilar), (1, []))
        self.assertIn("Karar 1. denemede verildi, bu 2. deneme", cikti)
        # Bütün koşu yeniden çalıştırıldıysa karar da o denemede yeniden verilmiştir: gönderilir.
        kod, _ = self._kos([GonderTest.MESAJ], self.ANAHTAR, _SahteOturum(_yanit(200)), deneme=2, karar_denemesi=2)
        self.assertEqual(kod, 0)

    def test_eski_karar_gonderilmez(self):
        oturum = _SahteOturum(_yanit(200))
        self.assertEqual(self._kos([GonderTest.MESAJ], self.ANAHTAR, oturum, saat_once=2)[0], 0)
        oturum = _SahteOturum()
        kod, cikti = self._kos([GonderTest.MESAJ], self.ANAHTAR, oturum, saat_once=2.1)
        self.assertEqual((kod, oturum.cagrilar), (1, []))
        self.assertIn("Karar 2.1 saat önce verilmiş (sınır 2 sa)", cikti)


class UctanUcaTest(unittest.TestCase):
    """yayin_verisi'nin gerçek çıktısıyla bildirim kararı (modüller arası sözleşme).

    81 ilde Opet ve Aytemiz benzini 3 saat önce 47,21'den 49,31'e çıkardı.
    """

    def test_yayin_verisinden_il_bildirimlerine(self):
        import yayin_verisi
        from test_yayin_verisi import IL_ADLARI
        from test_zam_tespiti import _SahteIstemci

        simdi = datetime.now(timezone.utc)
        once = iso_utc(simdi - timedelta(hours=3))
        istasyonlar, gecmis, fiyatlar = [], [], []
        for i, il in enumerate(IL_ADLARI):
            for marka, onek in (("Opet", "o"), ("Aytemiz", "a")):
                sid = f"{onek}{i}"
                istasyonlar.append({"id": sid, "marka": marka, "il": il, "aktif": True, "visibility_status": "visible"})
                gecmis.append({"id": len(gecmis), "istasyon_id": sid, "yakit_tipi": "Kursunsuz 95",
                               "eski_fiyat": 47.21, "yeni_fiyat": 49.31, "degisim_tarihi": once})
                fiyatlar.append({"id": len(fiyatlar), "istasyon_id": sid, "yakit_tipi": "Kursunsuz 95", "fiyat": 49.31,
                                 "price_status": "fresh", "son_dogrulama": iso_utc(simdi - timedelta(hours=1))})
        istemci = _SahteIstemci({"istasyonlar": istasyonlar, "fiyat_gecmisi": gecmis, "fiyatlar": fiyatlar})
        kok = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, kok, True)
        onceki = os.path.join(kok, "onceki.json")
        with open(onceki, "w", encoding="utf-8") as f:
            json.dump(BOS_AKIS, f)
        # Veri şimdiki zamana göre kurulur; test gece koşarsa karar sabahı beklerdi.
        with contextlib.redirect_stdout(io.StringIO()) as cikti, mock.patch.object(b, "sessiz_mi", return_value=False):
            self.assertEqual(yayin_verisi.main(["--gun", "14", "--klasor", os.path.join(kok, "v1")],
                                               istemci=istemci, lpg_oku=lambda _: ({}, [])), 0)
            self.assertEqual(b.main(["karar", "--klasor", kok, "--onceki-dosya", onceki,
                                     "--kalan-dosya", os.path.join(kok, "kalan.json"), "--gonder"]), 0, cikti.getvalue())
        mesajlar = _oku(os.path.join(kok, "gonderilecek.json"))["mesajlar"]
        self.assertEqual(len(mesajlar), 81, cikti.getvalue())
        self.assertEqual({m["konu"] for m in mesajlar}, {f"il_{il.lower()}_benzin" for il in IL_ADLARI})
        self.assertEqual({m["baslik"] for m in mesajlar}, {"Benzine 2,10 TL zam geldi"})
        self.assertEqual(mesajlar[0]["metin"], f"{IL_ADLARI[0]}: benzin artık 49,31 TL")


class IsAkisiSozlesmesiTest(unittest.TestCase):
    """bildirim.py ile iş akışları arasındaki elle tutulan sözleşmeler (YAML ayrıştırıcısı olmadan)."""

    def test_onbellek_anahtari_akis_surumunu_tasir(self):
        # Sürüm değişince eski akış hiç okunmaz (ilk kurulum); okunsaydı her koşu kararı düşürürdü.
        onek = f"yayin-v1-s{b.SURUM}-"
        for ad in ("otopilot.yml", "admin-panel-pages.yml"):
            metin = oku(ad)
            self.assertTrue(f"key: {onek}" in metin and f"restore-keys: {onek}" in metin, ad)
            self.assertNotRegex(metin.replace(onek, ""), r"yayin-v1-", ad)

    def test_cagrilan_is_akisi_cagiranin_izinlerini_ve_sirlarini_asmaz(self):
        # Aşarsa GitHub otopilot'u hiç başlatmaz: botlar, sağlık kontrolü ve alarm da koşmaz.
        pages = oku("admin-panel-pages.yml")
        oto = oku("otopilot.yml")
        pages_isi = is_blogu(oto, "pages")
        cagiran = set(alt_blok(pages_isi, "\n    permissions:", 4))
        cagrilan = set(alt_blok(pages, "\npermissions:", 0))
        self.assertTrue(cagiran and cagrilan, "izin blokları bulunamadı")
        self.assertTrue(cagrilan <= cagiran, f"fazla izin: {sorted(cagrilan - cagiran)}")
        gonder_isi = is_blogu(pages, "gonder")
        self.assertTrue(set(alt_blok(gonder_isi, "\n    permissions:", 4)) <= cagrilan, "gonder izinleri")
        sirlar = pages[pages.index("    secrets:\n"):pages.index("\npermissions:")]
        zorunlu = re.findall(r"\n      ([A-Z_]+):\n        required: true", sirlar)
        self.assertTrue(zorunlu, "zorunlu sır bulunamadı")
        for ad in zorunlu:
            self.assertTrue(f"{ad}: ${{{{ secrets.{ad} }}}}" in pages_isi, ad)

    def test_kalan_bildirimler_ayni_yoldan_ve_anahtardan_tasinir(self):
        # actions/cache yolu da eşleştirir: iki iş akışında farklıysa kayıt hiç bulunmaz.
        for ad, anahtar in (("otopilot.yml", "restore-keys: bildirim-kalan-v1-\n"),
                            ("admin-panel-pages.yml", "key: bildirim-kalan-v1-${{ github.run_id }}-")):
            metin = oku(ad)
            for parca in (anahtar, "path: bildirim-kalan\n", "--kalan-dosya ../bildirim-kalan/kalan.json"):
                self.assertTrue(parca in metin, f"{ad}: {parca}")

    def test_onbellek_her_zaman_en_yeni_kayittan_okunur(self):
        # GitHub `key`i de ön ek sayar: run_id taşısa yeniden çalıştırılan eski koşu kendi eski
        # kaydını okur, sonraki koşunun gönderdiği bildirimi ikinci kez gönderirdi.
        okumalar = [adim for ad in ("otopilot.yml", "admin-panel-pages.yml")
                    for adim in oku(ad).split("- name: ") if "actions/cache/restore@" in adim and "lookup-only" not in adim]
        self.assertEqual(len(okumalar), 3)
        for adim in okumalar:
            with self.subTest(adim=adim.splitlines()[0]):
                self.assertRegex(adim, r"\n +key: ([a-z0-9-]+-)son\n +restore-keys: \1\n")

    def test_kararla_gonderim_ayni_deneme_numarasini_verir(self):
        for ad in ("otopilot.yml", "admin-panel-pages.yml"):
            self.assertTrue('--deneme "${{ github.run_attempt }}"' in oku(ad), ad)

    def test_firebase_anahtari_yalnizca_gonderim_isinde(self):
        metin = oku("admin-panel-pages.yml")
        gonder_isi = is_blogu(metin, "gonder")
        diger_isler = metin[metin.index("\njobs:\n"):].replace(gonder_isi, "")
        self.assertNotIn("FIREBASE_SERVICE_ACCOUNT }}", diger_isler)
        self.assertIn("secrets.FIREBASE_SERVICE_ACCOUNT }}", gonder_isi)
        self.assertNotIn("npm", gonder_isi)
        self.assertNotIn("secrets: inherit", oku("otopilot.yml"))


if __name__ == "__main__":
    unittest.main()
