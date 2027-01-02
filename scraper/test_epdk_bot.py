import json
import os
import tempfile
import threading
import unittest
import unittest.mock
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape

import config
import epdk_bot as e
import sanity_gate
import zam_tespiti
from db_utils import normalize_scraped_item

BUGUN = date(2026, 12, 20)


def _satir(marka, yakit, fiyat, tarih="2026-12-18", il="ANKARA"):
    return (
        "<PetrolPiyasasiIllereGoreAkaryakitFiyatlari>"
        f"<Tarih>{tarih} 00:00:00.0</Tarih><YakitTipi>{yakit}</YakitTipi>"
        f"<Il>{il}</Il><FirmaMarkasi>{marka}</FirmaMarkasi><Fiyat>{fiyat}</Fiyat>"
        "</PetrolPiyasasiIllereGoreAkaryakitFiyatlari>"
    )


def _yanit(*satirlar, cdata=False):
    """Servisin yanıtı: sonuç XML'i <return> içinde kaçışlı metin (gerçek yanıt) ya da CDATA (EPDK belgesi)."""
    ic = "<PetrolPiyasasiIllereGoreAkaryakitFiyatlariResult>" + "".join(satirlar) + \
         "</PetrolPiyasasiIllereGoreAkaryakitFiyatlariResult>"
    govde = f"<![CDATA[{ic}]]>" if cdata else escape(ic)
    return (
        "<?xml version='1.0' encoding='UTF-8'?>"
        '<S:Envelope xmlns:S="http://schemas.xmlsoap.org/soap/envelope/"><S:Body>'
        '<ns2:genelSorguResponse xmlns:ns2="http://genel.service.ws.epvys.g222.tubitak.gov.tr/">'
        f"<return>{govde}</return></ns2:genelSorguResponse></S:Body></S:Envelope>"
    )


ANKARA = _yanit(
    _satir("SHELL", "Kurşunsuz Benzin 95 Oktan", "76.0"),
    _satir("SHELL", "Motorin", "87.1"),
    _satir("SHELL", "Kurşunsuz Benzin 95 Oktan (E10)", "75.5"),
    _satir("OPET", "Kurşunsuz Benzin 95 Oktan", "75.9"),
    _satir("OPET", "Motorin", "87.0"),
    _satir("SHELL", "Gazyağı", "90.0"),
    _satir("PO", "Kurşunsuz Benzin 95 Oktan", "76.0"),
    _satir("BP", "Motorin", "47.29", tarih="2025-02-26"),
)


class YanitCozmeTest(unittest.TestCase):
    def test_taninan_markalarin_benzin_ve_motorini_alinir(self):
        bildirimler = e.yaniti_coz(ANKARA)
        self.assertEqual(
            sorted((b.marka, b.yakit, b.fiyat, b.il) for b in bildirimler),
            [("Opet", "Kursunsuz 95", 75.9, "ANKARA"), ("Opet", "Motorin", 87.0, "ANKARA"),
             ("Petrol Ofisi", "Kursunsuz 95", 76.0, "ANKARA"),
             ("Shell", "Kursunsuz 95", 76.0, "ANKARA"), ("Shell", "Motorin", 87.1, "ANKARA")],
        )
        self.assertEqual({b.tarih for b in bildirimler}, {date(2026, 12, 18)})

    def test_yedek_markalar_servisteki_adlariyla_taninir(self):
        """Adlar 26 Aralık 2026 Ankara yanıtından; modülden okunursa yanlış ad yakalanmaz."""
        servis = {"PO": "Petrol Ofisi", "TOTALENERGİES": "TotalEnergies", "AYTEMİZ": "Aytemiz",
                  "T": "Türkiye Petrolleri"}
        yanit = _yanit(*(_satir(ad, "Motorin", "87.1") for ad in servis))
        self.assertEqual([b.marka for b in e.yaniti_coz(yanit)], list(servis.values()))

    def test_cdata_bicimi_de_okunur(self):
        cdata = _yanit(_satir("SHELL", "Motorin", "87.1"), cdata=True)
        self.assertEqual([(b.yakit, b.fiyat) for b in e.yaniti_coz(cdata)], [("Motorin", 87.1)])

    def test_bos_ya_da_bozuk_satir_atlanir(self):
        self.assertEqual(e.yaniti_coz(_yanit()), [])
        bozuk = _yanit(_satir("SHELL", "Motorin", "yok"), _satir("SHELL", "Motorin", "0"),
                       _satir("SHELL", "Kurşunsuz Benzin 95 Oktan", "76.0", tarih="?"))
        self.assertEqual(e.yaniti_coz(bozuk), [])

    def test_return_ogesi_yoksa_bos(self):
        zarf = '<S:Envelope xmlns:S="http://schemas.xmlsoap.org/soap/envelope/"><S:Body/></S:Envelope>'
        self.assertEqual(e.yaniti_coz(zarf), [])


def _b(yakit, fiyat, tarih, il="ANKARA", marka="Shell"):
    return e.Bildirim(il, marka, yakit, fiyat, tarih)


def _iki(motorin, tarih, il="ANKARA", marka="Shell"):
    """Bir ilin iki yakıtı: kazi yalnızca iki yakıtı da güncel olan ili yazar."""
    return [_b("Kursunsuz 95", 76.0, tarih, il=il, marka=marka), _b("Motorin", motorin, tarih, il=il, marka=marka)]


def _uyari(yazdir, marka="Shell"):
    """Markanın eksik bölge uyarısı; yoksa boş metin."""
    return next((c.args[0] for c in yazdir.call_args_list
                 if c.args[0].startswith(f"[WARN] EPDK {marka}: güncel fiyatı olmayan")), "")


class IlKayitlariTest(unittest.TestCase):
    def test_iki_marka_ayri_kayit_ve_kendi_kaynagi(self):
        kayitlar = e.il_kayitlari(_iki(87.1, BUGUN) + _iki(87.0, BUGUN, marka="Opet"), BUGUN)
        self.assertEqual([(k["marka"], k["fiyatlar"]["Motorin"], k["veri_kaynagi"]) for k in kayitlar],
                         [("Opet", 87.0, "epdk.gov.tr/bildirim/opet"), ("Shell", 87.1, "epdk.gov.tr/bildirim/shell")])

    def test_il_basina_tek_kayit_ve_resmi_bolgesel_kaynak(self):
        kayitlar = e.il_kayitlari([_b("Kursunsuz 95", 76.0, date(2026, 12, 18)),
                                   _b("Motorin", 87.1, date(2026, 12, 18))], BUGUN)
        self.assertEqual(kayitlar, [{"marka": "Shell", "il": "ANKARA", "ilce": "",
                                     "fiyatlar": {"Kursunsuz 95": 76.0, "Motorin": 87.1},
                                     "tarihler": {"Kursunsuz 95": "2026-12-18", "Motorin": "2026-12-18"},
                                     "veri_kaynagi": e.KAYNAKLAR["Shell"]}])

    def test_ayni_yakitta_en_yeni_bildirim_alinir_sira_fark_etmez(self):
        yeni, eski = _b("Motorin", 87.1, date(2026, 12, 18)), _b("Motorin", 85.0, date(2026, 12, 10))
        for sira in ([yeni, eski], [eski, yeni]):
            self.assertEqual(e.il_kayitlari(sira, BUGUN)[0]["fiyatlar"], {"Motorin": 87.1})

    def test_ayni_gun_iki_fiyatta_yuksek_olan_alinir_ve_uyarilir(self):
        dusuk, yuksek = _b("Motorin", 86.9, date(2026, 12, 18)), _b("Motorin", 87.1, date(2026, 12, 18))
        for sira in ([dusuk, yuksek], [yuksek, dusuk]):
            with unittest.mock.patch("builtins.print") as yazdir:
                self.assertEqual(e.il_kayitlari(sira, BUGUN)[0]["fiyatlar"], {"Motorin": 87.1})
            self.assertIn("[WARN]", yazdir.call_args.args[0])
        with unittest.mock.patch("builtins.print") as yazdir:
            e.il_kayitlari([yuksek, _b("Motorin", 87.1, date(2026, 12, 18))], BUGUN)
        yazdir.assert_not_called()

    def test_ayni_gun_cakismasindan_sonra_yeni_bildirim_gelirse_uyari_yok(self):
        cakisan = [_b("Motorin", 86.9, date(2026, 12, 17)), _b("Motorin", 87.1, date(2026, 12, 17))]
        with unittest.mock.patch("builtins.print") as yazdir:
            kayitlar = e.il_kayitlari(cakisan + [_b("Motorin", 85.0, date(2026, 12, 18))], BUGUN)
        self.assertEqual(kayitlar[0]["fiyatlar"], {"Motorin": 85.0})
        yazdir.assert_not_called()

    def test_ileri_tarihli_bildirim_atlanir(self):
        """Yarın geçerli olacak fiyat bugün pompada değildir."""
        kayitlar = e.il_kayitlari([_b("Motorin", 87.1, BUGUN), _b("Motorin", 89.0, BUGUN + timedelta(days=1))],
                                  BUGUN)
        self.assertEqual(kayitlar[0]["fiyatlar"], {"Motorin": 87.1})

    def test_bugun_turkiye_gunudur(self):
        """21:20 UTC koşusu TSİ'de ertesi gündür; o günün bildirimi ileri tarihli sayılmaz."""
        self.assertEqual(datetime(2026, 12, 20, 21, 20, tzinfo=timezone.utc).astimezone(e.TSI).date(),
                         date(2026, 12, 21))
        sorulan_gun = []

        def il_kayitlari(bildirimler, bugun):
            sorulan_gun.append(bugun)
            return []

        with unittest.mock.patch.object(e, "il_kayitlari", il_kayitlari), \
             unittest.mock.patch.object(e, "datetime", wraps=datetime) as saat, \
             unittest.mock.patch("builtins.print"):
            saat.now.side_effect = lambda tz=None: datetime(2026, 12, 20, 21, 20, tzinfo=timezone.utc).astimezone(tz)
            e.kazi(["06"], sor=lambda kod: [], bekle=lambda _: None)
        self.assertEqual(sorulan_gun, [date(2026, 12, 21)])

    def test_eski_bildirim_atlanir_sinir_dahil(self):
        sinirda = BUGUN - e.MAX_BILDIRIM_YASI
        kayitlar = e.il_kayitlari([_b("Motorin", 87.1, sinirda),
                                   _b("Kursunsuz 95", 76.0, sinirda - timedelta(days=1))], BUGUN)
        self.assertEqual(kayitlar[0]["fiyatlar"], {"Motorin": 87.1})
        self.assertEqual(e.il_kayitlari([_b("Motorin", 47.29, date(2025, 2, 26))], BUGUN), [])

    def test_istanbulun_iki_yakasi_ayri_kayit(self):
        kayitlar = e.il_kayitlari([_b("Motorin", 86.0, BUGUN, il="İSTANBUL (AVRUPA)"),
                                   _b("Motorin", 85.9, BUGUN, il="İSTANBUL (ANADOLU)")], BUGUN)
        self.assertEqual(sorted(k["il"] for k in kayitlar), ["İSTANBUL (ANADOLU)", "İSTANBUL (AVRUPA)"])


class AykiriTest(unittest.TestCase):
    def _kayit(self, il, benzin, motorin=87.8):
        return {"marka": "Shell", "il": il, "ilce": "", "fiyatlar": {"Kursunsuz 95": benzin, "Motorin": motorin},
                "veri_kaynagi": e.KAYNAKLAR["Shell"]}

    def test_illerin_medyanindan_cok_sapan_fiyat_yazilmaz(self):
        kayitlar = [self._kayit("ADANA", 76.8), self._kayit("ANKARA", 76.6), self._kayit("IZMIR", 77.0),
                    self._kayit("MUS", 7.68)]  # ondalık kayması
        with unittest.mock.patch("builtins.print") as yazdir:
            temiz = e.aykirilari_ayikla(kayitlar)
        self.assertEqual({k["il"]: k["fiyatlar"] for k in temiz}["MUS"], {"Motorin": 87.8})
        self.assertEqual(len(temiz), 4)
        self.assertIn("MUS", yazdir.call_args.args[0])
        self.assertEqual(kayitlar[3]["fiyatlar"]["Kursunsuz 95"], 7.68)  # girdi değişmez

    def test_bir_ilin_butun_fiyatlari_aykiriysa_il_duser(self):
        kayitlar = [self._kayit("ADANA", 76.8), self._kayit("ANKARA", 76.6), self._kayit("MUS", 768.0, 878.0)]
        with unittest.mock.patch("builtins.print"):
            self.assertEqual([k["il"] for k in e.aykirilari_ayikla(kayitlar)], ["ADANA", "ANKARA"])

    def test_esik_sinirda_yazilir_ustunde_yazilmaz(self):
        medyan = 80.0
        sinirda = medyan * (1 + e.AYKIRI_ORAN)
        for fiyat, yazilir in ((sinirda, True), (sinirda + 0.1, False)):
            kayitlar = [self._kayit("A", medyan), self._kayit("B", medyan), self._kayit("C", fiyat)]
            with self.subTest(fiyat=fiyat), unittest.mock.patch("builtins.print"):
                temiz = {k["il"]: k["fiyatlar"] for k in e.aykirilari_ayikla(kayitlar)}
                self.assertEqual("Kursunsuz 95" in temiz["C"], yazilir)


class SabitTest(unittest.TestCase):
    """Davranış testleri sabiti modülden okur; değerin kendisi burada kilitlenir."""

    def test_kural_sabitleri(self):
        self.assertEqual(e.MAX_BILDIRIM_YASI, timedelta(days=21))
        self.assertEqual(e.AYKIRI_ORAN, 0.10)
        self.assertEqual(e.ARDISIK_HATA_SINIRI, 10)


class TamKayitTest(unittest.TestCase):
    def test_yakiti_eksik_il_yazilmaz(self):
        tam = {"marka": "Shell", "il": "ANKARA", "ilce": "", "fiyatlar": {"Kursunsuz 95": 76.0, "Motorin": 87.1},
               "veri_kaynagi": e.KAYNAKLAR["Shell"]}
        eksik = {**tam, "il": "MUS", "fiyatlar": {"Motorin": 87.8}}
        with unittest.mock.patch("builtins.print") as yazdir:
            self.assertEqual(e.tam_kayitlar([tam, eksik]), [tam])
        self.assertIn("MUS: güncel Kursunsuz 95 yok", yazdir.call_args.args[0])


class KaziTest(unittest.TestCase):
    def test_bir_markanin_eksigi_obur_markayi_etkilemez(self):
        """Opet 02'de bildirim yapmamış: Shell'in 02'si yazılır, uyarı yalnızca Opet'e yazılır."""
        def sor(kod):
            shell = _iki(87.1, BUGUN, il=f"IL{kod}")
            return shell if kod == "02" else shell + _iki(87.0, BUGUN, il=f"IL{kod}", marka="Opet")

        with unittest.mock.patch("builtins.print") as yazdir:
            kayitlar, _, _ = e.kazi(["01", "02"], sor=sor, bekle=lambda _: None, bugun=BUGUN)
        self.assertEqual([(k["marka"], k["il"]) for k in kayitlar],
                         [("Opet", "IL01"), ("Shell", "IL01"), ("Shell", "IL02")])
        self.assertIn("1 bölge: 02", _uyari(yazdir, "Opet"))
        self.assertEqual(_uyari(yazdir, "Shell"), "")

    def test_tek_yakiti_aykiri_ya_da_eski_il_butunuyle_eksik_sayilir(self):
        """Kalan yakıt yazılsaydı yazma yolu eksik yakıtı o ilde hemen unknown'a çekerdi."""
        def sor(kod):
            if kod == "02":  # benzin ondalık kayması
                return [_b("Kursunsuz 95", 7.6, BUGUN, il="IL02"), _b("Motorin", 87.1, BUGUN, il="IL02")]
            if kod == "03":  # benzinin son bildirimi çok eski
                eski = BUGUN - e.MAX_BILDIRIM_YASI - timedelta(days=1)
                return [_b("Kursunsuz 95", 76.0, eski, il="IL03"), _b("Motorin", 87.1, BUGUN, il="IL03")]
            return _iki(87.1, BUGUN, il=f"IL{kod}")

        with unittest.mock.patch("builtins.print") as yazdir:
            kayitlar, yanit_veren, _ = e.kazi(["01", "02", "03", "04"], sor=sor, bekle=lambda _: None, bugun=BUGUN)
        self.assertEqual(([k["il"] for k in kayitlar], yanit_veren), (["IL01", "IL04"], 4))
        self.assertIn("2 bölge: 02, 03", _uyari(yazdir))

    def test_aykiri_fiyatli_bolge_yazilmaz_ve_eksik_listelenir(self):
        fiyat = {"01": 87.1, "02": 86.9, "03": 8.71, "04": 87.3}  # 03: ondalık kayması

        def sor(kod):
            return _iki(fiyat[kod], BUGUN, il=f"IL{kod}")

        with unittest.mock.patch("builtins.print") as yazdir:
            kayitlar, yanit_veren, _ = e.kazi(list(fiyat), sor=sor, bekle=lambda _: None, bugun=BUGUN)
        self.assertEqual(([k["il"] for k in kayitlar], yanit_veren), (["IL01", "IL02", "IL04"], 4))
        self.assertIn("1 bölge: 03", _uyari(yazdir))

    def test_guncel_fiyati_olmayan_bolgeler_listelenir(self):
        def sor(kod):
            if kod == "03":
                raise ConnectionError("zaman aşımı")
            tarih = BUGUN if kod == "01" else BUGUN - e.MAX_BILDIRIM_YASI - timedelta(days=1)
            return _iki(87.1, tarih, il=f"IL{kod}")

        with unittest.mock.patch("builtins.print") as yazdir:
            kayitlar, yanit_veren, _ = e.kazi(["01", "02", "03"], sor=sor, bekle=lambda _: None, bugun=BUGUN)
        self.assertEqual(([k["il"] for k in kayitlar], yanit_veren), (["IL01"], 2))
        self.assertIn("2 bölge: 02, 03", _uyari(yazdir))

    def test_bir_bolgenin_hatasi_kosuyu_durdurmaz(self):
        beklemeler = []

        def sor(kod):
            if kod == "07":
                raise TimeoutError("zaman aşımı")
            return _iki(87.1, BUGUN, il={"06": "ANKARA", "35": "İZMİR"}[kod])

        with unittest.mock.patch("builtins.print"):
            kayitlar, basarili, toplam = e.kazi(["06", "07", "35"], sor=sor, bekle=beklemeler.append, bugun=BUGUN,
                                                 es_zamanli=1)
        self.assertEqual((basarili, toplam), (2, 3))
        self.assertEqual(sorted(k["il"] for k in kayitlar), ["ANKARA", "İZMİR"])
        self.assertEqual(beklemeler, [e.ISTEK_ARASI_SN] * 2)

    def test_ust_uste_hata_sinirinda_kalan_bolgeler_sorulmaz(self):
        sorulan = []

        def sor(kod):
            sorulan.append(kod)
            raise ConnectionError("erişilemez")

        bolgeler = [f"{kod:02d}" for kod in range(1, e.ARDISIK_HATA_SINIRI + 6)]
        with unittest.mock.patch("builtins.print"):
            kayitlar, basarili, toplam = e.kazi(bolgeler, sor=sor, bekle=lambda _: None, bugun=BUGUN, es_zamanli=1)
        self.assertEqual(sorulan, bolgeler[:e.ARDISIK_HATA_SINIRI])
        self.assertEqual((kayitlar, basarili, toplam), ([], 0, len(bolgeler)))

    def test_basari_ardisik_hata_sayacini_sifirlar(self):
        """Sınırın bir eksiği kadar hata, araya giren başarı, yine aynı kadar hata: koşu sürer."""
        eksik = e.ARDISIK_HATA_SINIRI - 1
        bolgeler = [f"{kod:02d}" for kod in range(1, 2 * eksik + 3)]
        basarili_kodlar = {bolgeler[eksik], bolgeler[-1]}
        sorulan = []

        def sor(kod):
            sorulan.append(kod)
            if kod not in basarili_kodlar:
                raise ConnectionError("erişilemez")
            return _iki(87.1, BUGUN, il=kod)

        with unittest.mock.patch("builtins.print"):
            _, basarili, toplam = e.kazi(bolgeler, sor=sor, bekle=lambda _: None, bugun=BUGUN, es_zamanli=1)
        self.assertEqual(sorulan[:len(bolgeler)], bolgeler)
        self.assertEqual((basarili, toplam), (2, len(bolgeler)))

    def test_kisa_kesintide_dusen_grup_sonda_yeniden_sorulur(self):
        bolgeler = [f"{kod:02d}" for kod in range(1, 4 * e.ES_ZAMANLI + 1)]
        kesinti = set(bolgeler[e.ES_ZAMANLI:2 * e.ES_ZAMANLI])

        def sor(kod):
            if kod in kesinti:
                kesinti.remove(kod)
                raise ConnectionError("503")
            return _iki(87.1, BUGUN, il=kod)

        with unittest.mock.patch("builtins.print"):
            kayitlar, yanit_veren, _ = e.kazi(bolgeler, sor=sor, bekle=lambda _: None, bugun=BUGUN)
        self.assertEqual(({k["il"] for k in kayitlar}, yanit_veren), (set(bolgeler), len(bolgeler)))

    def test_bolgeler_gruplarla_ayni_anda_sorulur(self):
        """Grubun üyeleri birbirini bekler: tek tek sorulsaydı bariyer zaman aşımına düşerdi."""
        bariyer = threading.Barrier(e.ES_ZAMANLI)
        beklemeler = []

        def sor(kod):
            bariyer.wait(timeout=5)
            return _iki(87.1, BUGUN, il=kod)

        bolgeler = [f"{kod:02d}" for kod in range(1, 2 * e.ES_ZAMANLI + 1)]
        kayitlar, yanit_veren, _ = e.kazi(bolgeler, sor=sor, bekle=beklemeler.append, bugun=BUGUN)
        self.assertEqual(([k["il"] for k in kayitlar], yanit_veren), (bolgeler, len(bolgeler)))
        self.assertEqual(beklemeler, [e.ISTEK_ARASI_SN])  # yalnızca gruplar arasında

    def test_es_zamanli_istek_sayisi_olculen_aralikta(self):
        # 1, gece kesintisinden önce bitirmez; 5'ten fazlası kamu servisinde ölçülmedi.
        self.assertIn(e.ES_ZAMANLI, range(3, 6))

    def test_bos_yanit_hata_sayilmaz_ama_eksik_listelenir(self):
        bolgeler = [f"{kod:02d}" for kod in range(1, 2 * e.ARDISIK_HATA_SINIRI + 1)]
        with unittest.mock.patch("builtins.print") as yazdir:
            kayitlar, yanit_veren, _ = e.kazi(
                bolgeler, sor=lambda kod: _iki(87.1, BUGUN, il=kod) if kod == bolgeler[-1] else [],
                bekle=lambda _: None, bugun=BUGUN)
        self.assertEqual(([k["il"] for k in kayitlar], yanit_veren), ([bolgeler[-1]], len(bolgeler)))
        self.assertIn(f"{len(bolgeler) - 1} bölge: 01, 02", _uyari(yazdir))

    def test_servis_kesilince_en_cok_basladigi_grup_tamamlanir(self):
        sorulan = []

        def sor(kod):
            sorulan.append(kod)
            raise ConnectionError("503")

        with unittest.mock.patch("builtins.print") as yazdir:
            e.kazi([f"{kod:02d}" for kod in range(1, 21)], sor=sor, bekle=lambda _: None, bugun=BUGUN)
        self.assertLess(len(sorulan), e.ARDISIK_HATA_SINIRI + e.ES_ZAMANLI)
        self.assertTrue(any("erişilemez sayıldı" in str(c) for c in yazdir.call_args_list))

    def test_sure_butcesi_dolunca_kalan_bolgeler_sorulmaz(self):
        sorulan, an = [], [0.0]

        def sor(kod):
            sorulan.append(kod)
            an[0] += 150.0  # her bölge 150 sn sürüyor
            return _iki(87.1, BUGUN, il=kod)

        bolgeler = [f"{kod:02d}" for kod in range(1, 6)]
        with unittest.mock.patch("builtins.print"):
            kayitlar, yanit_veren, toplam = e.kazi(bolgeler, sor=sor, bekle=lambda _: None,
                                                    bugun=BUGUN, saat=lambda: an[0], es_zamanli=1)
        # 0, 150, 300 ve 450. saniyede başlayanlar sorulur; 600 > 540 olunca durur.
        self.assertEqual(sorulan, bolgeler[:4])
        self.assertEqual((len(kayitlar), yanit_veren, toplam), (4, 4, 5))

    def test_zaman_asimi_butce_asili_bolge_ve_yazmayi_sigdirir(self):
        import run_all_bots

        # Bütçe dolmadan hemen önce başlayan bölge asılı bir serviste her deneme
        # okuma zaman aşımı kadar sürer; urllib3 2.x denemeler arasında 0, 2b, 4b
        # sn bekler. Değerler botun kullandığı oturumdan okunur: http_utils'in
        # yeniden deneme ayarı değişirse aşağıdaki 129 kırılır ve epdk_bot ile
        # run_all_bots yorumlarındaki 129'un da güncellenmesini zorlar.
        retry = e.HTTP.get_adapter("https://").max_retries
        bekleme = sum(retry.backoff_factor * 2 ** (n - 1) for n in range(2, retry.total + 1))
        asili_bolge = (retry.total + 1) * e.ZAMAN_ASIMI[1] + bekleme
        self.assertIn("POST", retry.allowed_methods)  # SOAP isteği POST: yeniden denenmeli
        self.assertEqual(asili_bolge, 129)  # epdk_bot ve run_all_bots yorumlarındaki değer
        yazma = 114 * len(e.MARKALAR)  # tam Shell yazması, yerel ölçüm (1.326 istasyon × 2 yakıt)
        teyit = sanity_gate.TEYIT_BEKLEMESI_SN * len(e.MARKALAR)
        self.assertLessEqual(e.SURE_BUTCESI_SN + asili_bolge + yazma + teyit,
                             run_all_bots.BOT_TIMEOUTS_SECONDS["epdk_bot.py"])
        # GitHub sunucusundan 82 bölge 300 sn sürdü: bütçe bunun altına inmemeli.
        self.assertGreaterEqual(e.SURE_BUTCESI_SN, 1.5 * 300)

    def test_bolge_kodlari_istanbulu_iki_yaka_sayar(self):
        self.assertEqual(len(e.BOLGE_KODLARI), 82)
        self.assertEqual(len(set(e.BOLGE_KODLARI)), 82)
        self.assertIn("341", e.BOLGE_KODLARI)
        self.assertIn("342", e.BOLGE_KODLARI)
        self.assertNotIn("34", e.BOLGE_KODLARI)
        # İstanbul önce: bütçe dolarsa en büyük bölge kesilmez.
        self.assertEqual(e.BOLGE_KODLARI[:2], ("341", "342"))

    def test_istek_sorgu_numarasi_ve_bolge_koduyla_gider(self):
        oturum = unittest.mock.Mock()
        oturum.post.return_value.text = ANKARA
        self.assertEqual(len(e.bolgeyi_sor("06", oturum)), 5)
        # EPDK belgesindeki sorgu numarası; modülden okunursa değişikliği yakalamaz.
        self.assertIn("<sorguNo>72</sorguNo><parametreler>06</parametreler>",
                      oturum.post.call_args.kwargs["data"].decode("utf-8"))


class SorguSayfasiYedegiTest(unittest.TestCase):
    BOLGELER = [f"{kod:02d}" for kod in range(1, 21)]

    def _kazi(self, sor, yedek, **ek):
        with unittest.mock.patch("builtins.print"):
            return e.kazi(self.BOLGELER, sor=sor, bekle=lambda _: None, bugun=BUGUN, yedek=yedek, **ek)

    @staticmethod
    def _kapali(kod):
        raise ConnectionError("503")

    def test_servis_kapaliyken_fiyatlar_yedekten_gelir(self):
        def yedek(bugun, sure_doldu):
            self.assertEqual((bugun, sure_doldu()), (BUGUN, False))
            return [b for il in self.BOLGELER for b in _iki(87.1, BUGUN, il=il)]

        kayitlar, yanit_veren, toplam = self._kazi(self._kapali, yedek)
        self.assertEqual(([k["il"] for k in kayitlar], yanit_veren, toplam), (self.BOLGELER, 0, 20))
        self.assertEqual({k["veri_kaynagi"] for k in kayitlar}, {e.KAYNAKLAR["Shell"]})

    def test_servis_tam_yanit_verirse_yedege_gidilmez(self):
        yedek = unittest.mock.Mock()
        self._kazi(lambda kod: _iki(87.1, BUGUN, il=kod), yedek)
        yedek.assert_not_called()

    def test_kismi_kesintide_eksik_bolge_tamamlanir_ve_yeni_bildirim_kazanir(self):
        def sor(kod):
            if kod == "20":
                raise ConnectionError("503")
            return _iki(87.1, BUGUN, il=kod)

        dun = BUGUN - timedelta(days=1)
        kayitlar, yanit_veren, _ = self._kazi(
            sor, lambda *_: [b for il in ("19", "20") for b in _iki(88.0, dun, il=il)])
        motorin = {k["il"]: k["fiyatlar"]["Motorin"] for k in kayitlar}
        self.assertEqual((len(motorin), yanit_veren), (20, 19))
        self.assertEqual((motorin["19"], motorin["20"]), (87.1, 88.0))

    def test_yedek_botun_sure_butcesini_paylasir(self):
        an = [0.0]

        def yedek(bugun, sure_doldu):
            once = sure_doldu()
            an[0] = e.SURE_BUTCESI_SN + 1
            self.assertEqual((once, sure_doldu()), (False, True))
            return []

        self._kazi(self._kapali, yedek, saat=lambda: an[0])

    def test_sayfa_yalniz_shell_ve_opeti_bildirim_yasi_kadar_geriye_sorar(self):
        satir = {"Tarih": "2026-12-20", "Il": "ANKARA", "FirmaMarkasi": "OPET", "YakitTipi": "Motorin", "Fiyat": "87.0"}
        with unittest.mock.patch.object(e.epdk_sayfa, "bildirimleri_oku", return_value=[satir]) as oku:
            self.assertEqual(e.sayfadan_oku(BUGUN, bool), [e.Bildirim("ANKARA", "Opet", "Motorin", 87.0, BUGUN)])
        markalar, yakitlar, baslangic, bitis, _ = oku.call_args.args
        # Öbür dört marka kendi sitesinden okunuyor; düşen olursa yedek_fiyat sorar.
        self.assertEqual((list(markalar), set(yakitlar)), (["SHELL", "OPET"], set(e.YAKITLAR)))
        self.assertEqual((baslangic, bitis), (BUGUN - e.MAX_BILDIRIM_YASI, BUGUN))

    def test_servis_alarmi(self):
        for yanit_veren, fiyatli, acilir, kapanir in (
                (0, 164, [e.SERVIS_ALARMI], [e.KESINTI_ALARMI]), (0, 0, [e.KESINTI_ALARMI], [e.SERVIS_ALARMI]),
                (82, 164, [], [e.KESINTI_ALARMI, e.SERVIS_ALARMI])):
            with self.subTest(yanit_veren=yanit_veren, fiyatli=fiyatli):
                ac, kapat = unittest.mock.Mock(), unittest.mock.Mock()
                e.servis_alarmi(yanit_veren, fiyatli, 164, ac, kapat)
                self.assertEqual(([c.kwargs["title"] for c in ac.call_args_list],
                                  [c.kwargs["title"] for c in kapat.call_args_list]), (acilir, kapanir))

    def test_servis_istegi_reddederse_kalan_bolgeler_sorulmaz(self):
        sorulan = []

        def sor(kod):
            sorulan.append(kod)
            raise e.ErisimReddi("HTTP 418")

        self._kazi(sor, lambda *_: [], es_zamanli=5)
        self.assertEqual(len(sorulan), 5)  # yalnızca ilk grup


class KayipMarkaAlarmiTest(unittest.TestCase):
    def test_epdk_markalari_tek_kaynak_sayilir(self):
        """EPDK'ya eklenen marka zam teyidinde de ortak kaynağa yazılmalı."""
        self.assertEqual(set(zam_tespiti.ORTAK_KAYNAK), set(e.MARKALAR.values()))

    def test_hic_fiyati_gelmeyen_marka_kendi_hata_alarmini_acar(self):
        acilan, kapanan = [], []
        gelen = [{"marka": marka} for marka in ("Shell", "Petrol Ofisi", "TotalEnergies", "Aytemiz")]
        e.kayip_marka_alarmi(gelen, lambda **k: acilan.append(k), lambda **k: kapanan.append(k))
        self.assertEqual([(a["severity"], a["source"], a["title"]) for a in acilan],
                         [("error", "epdk", "Opet: EPDK'dan hiç fiyat gelmedi"),
                          ("warning", "epdk", "Türkiye Petrolleri: EPDK'dan hiç fiyat gelmedi")])
        self.assertIn("48 saat sonra gizlenir", acilan[0]["message"])
        self.assertIn("yedeği ve ikinci kaynak denetimi yok", acilan[1]["message"])
        self.assertEqual([k["title"].split(":")[0] for k in kapanan], [k["marka"] for k in gelen])

    def test_servis_tumden_kapaliysa_marka_alarmi_acilmaz(self):
        import db_utils

        with unittest.mock.patch.object(e, "kazi", return_value=([], 0, 82)), \
             unittest.mock.patch.object(e, "kayip_marka_alarmi") as alarm, \
             unittest.mock.patch.object(db_utils, "save_to_supabase"), \
             unittest.mock.patch.object(db_utils, "finish_bot_run", return_value=1), \
             unittest.mock.patch("builtins.print"):
            e.main()
        alarm.assert_not_called()


class YedekDosyasiTest(unittest.TestCase):
    def test_bos_ikinci_okuma_ilkinin_dosyasini_ezmez(self):
        with tempfile.TemporaryDirectory() as klasor:
            yol = Path(klasor) / "yedek.json"
            with unittest.mock.patch.dict(os.environ, {e.YEDEK_DOSYASI_DEGISKENI: str(yol)}):
                e.yedegi_kaydet([{"marka": "Aytemiz"}])
                e.yedegi_kaydet([])
            self.assertEqual(json.loads(yol.read_text(encoding="utf-8")), [{"marka": "Aytemiz"}])


class MainTest(unittest.TestCase):
    def test_kapsam_marka_basina_guncel_fiyat_veren_bolgeyi_sayar(self):
        """Üç bölge yanıt verdi: Shell ikisinde güncel, Opet'in hiç fiyatı yok."""
        import db_utils

        kayitlar = [{"marka": "Shell", "il": il, "ilce": "", "fiyatlar": {"Motorin": 87.1},
                     "veri_kaynagi": e.KAYNAKLAR["Shell"]} for il in ("ANKARA", "IZMIR")]
        with unittest.mock.patch.object(e, "kazi", return_value=(kayitlar, 3, 3)), \
             unittest.mock.patch.object(e, "kayip_marka_alarmi") as alarm, \
             unittest.mock.patch.object(db_utils, "save_to_supabase") as kaydet, \
             unittest.mock.patch.object(db_utils, "finish_bot_run", return_value=0) as bitir, \
             unittest.mock.patch("builtins.print"):
            self.assertEqual(e.main(), 0)
        alarm.assert_called_once()
        kaydet.assert_called_once_with(kayitlar)
        self.assertEqual((bitir.call_args.kwargs["targets_ok"], bitir.call_args.kwargs["targets_total"]), (2, 6))


class KayitHattiTest(unittest.TestCase):
    """Bot çıktısı mevcut il fiyatı yazma yoluna olduğu gibi girer."""

    def test_kaynak_resmi_bolgesel_kaynaklarda(self):
        self.assertEqual(set(e.KAYNAKLAR), set(e.MARKALAR.values()))
        self.assertLessEqual(set(e.KAYNAKLAR.values()), config.OFFICIAL_REGIONAL_SOURCES)

    def test_istanbul_yakasi_ilce_bolgesine_cevrilir(self):
        kayit = {"marka": "Shell", "il": "İSTANBUL (AVRUPA)", "ilce": "",
                 "fiyatlar": {"Motorin": 86.0}, "veri_kaynagi": e.KAYNAKLAR["Shell"]}
        sonuc = normalize_scraped_item(kayit)
        self.assertEqual((sonuc["il"], sonuc["ilce"], sonuc["veri_kaynagi"]),
                         ("ISTANBUL", "AVRUPA", e.KAYNAKLAR["Shell"]))

    def test_yayindaki_uygulama_kaynagi_markanin_adiyla_etiketler(self):
        # fullet_flutter station_bottom_sheet._sourceLabel sırayla bu parçaları arar;
        # ilk eşleşen etiketi yazar. Kaynak metni yalnızca kendi markasına takılmalı.
        parcalar = ("opet", "bp", "petrolofisi", "aytemiz", "guzelenerji", "total", "tppd", "tp", "shell")
        for marka, kaynak in e.KAYNAKLAR.items():
            with self.subTest(marka=marka):
                self.assertEqual([p for p in parcalar if p in kaynak.lower()], [marka.lower()])


if __name__ == "__main__":
    unittest.main()
