import unittest
import unittest.mock
from datetime import date, timedelta
from xml.sax.saxutils import escape

import config
import epdk_bot as e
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
    _satir("SHELL", "Gazyağı", "90.0"),
    _satir("PO", "Kurşunsuz Benzin 95 Oktan", "76.0"),
    _satir("BP", "Motorin", "47.29", tarih="2025-02-26"),
)


class YanitCozmeTest(unittest.TestCase):
    def test_yalnizca_shell_benzin_ve_motorin_alinir(self):
        bildirimler = e.yaniti_coz(ANKARA)
        self.assertEqual(
            sorted((b.marka, b.yakit, b.fiyat, b.il) for b in bildirimler),
            [("Shell", "Kursunsuz 95", 76.0, "ANKARA"), ("Shell", "Motorin", 87.1, "ANKARA")],
        )
        self.assertEqual({b.tarih for b in bildirimler}, {date(2026, 12, 18)})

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


def _b(yakit, fiyat, tarih, il="ANKARA"):
    return e.Bildirim(il, "Shell", yakit, fiyat, tarih)


class IlKayitlariTest(unittest.TestCase):
    def test_il_basina_tek_kayit_ve_resmi_bolgesel_kaynak(self):
        kayitlar = e.il_kayitlari([_b("Kursunsuz 95", 76.0, date(2026, 12, 18)),
                                   _b("Motorin", 87.1, date(2026, 12, 18))], BUGUN)
        self.assertEqual(kayitlar, [{"marka": "Shell", "il": "ANKARA", "ilce": "",
                                     "fiyatlar": {"Kursunsuz 95": 76.0, "Motorin": 87.1},
                                     "veri_kaynagi": e.KAYNAK}])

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


class KaziTest(unittest.TestCase):
    def test_bir_bolgenin_hatasi_kosuyu_durdurmaz(self):
        beklemeler = []

        def sor(kod):
            if kod == "07":
                raise TimeoutError("zaman aşımı")
            return [_b("Motorin", 87.1, BUGUN, il={"06": "ANKARA", "35": "İZMİR"}[kod])]

        with unittest.mock.patch("builtins.print"):
            kayitlar, basarili, toplam = e.kazi(["06", "07", "35"], sor=sor, bekle=beklemeler.append, bugun=BUGUN)
        self.assertEqual((basarili, toplam), (2, 3))
        self.assertEqual(sorted(k["il"] for k in kayitlar), ["ANKARA", "İZMİR"])
        self.assertEqual(beklemeler, [e.ISTEK_ARASI_SN] * 2)

    def test_ust_uste_hata_sinirinda_kalan_bolgeler_sorulmaz(self):
        sorulan = []

        def sor(kod):
            sorulan.append(kod)
            raise ConnectionError("erişilemez")

        bolgeler = [f"{kod:02d}" for kod in range(1, 11)]
        with unittest.mock.patch("builtins.print"):
            kayitlar, basarili, toplam = e.kazi(bolgeler, sor=sor, bekle=lambda _: None, bugun=BUGUN)
        self.assertEqual(sorulan, bolgeler[:e.ARDISIK_HATA_SINIRI])
        self.assertEqual((kayitlar, basarili, toplam), ([], 0, 10))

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
            return [_b("Motorin", 87.1, BUGUN, il=kod)]

        with unittest.mock.patch("builtins.print"):
            _, basarili, toplam = e.kazi(bolgeler, sor=sor, bekle=lambda _: None, bugun=BUGUN)
        self.assertEqual(sorulan, bolgeler)
        self.assertEqual((basarili, toplam), (2, len(bolgeler)))

    def test_sure_butcesi_dolunca_kalan_bolgeler_sorulmaz(self):
        sorulan, an = [], [0.0]

        def sor(kod):
            sorulan.append(kod)
            an[0] += 200.0  # her bölge 200 sn sürüyor
            return [_b("Motorin", 87.1, BUGUN, il=kod)]

        bolgeler = [f"{kod:02d}" for kod in range(1, 6)]
        with unittest.mock.patch("builtins.print"):
            kayitlar, yanit_veren, toplam = e.kazi(bolgeler, sor=sor, bekle=lambda _: None,
                                                    bugun=BUGUN, saat=lambda: an[0])
        # 0, 200 ve 400. saniyede başlayanlar sorulur; 600 > 480 olunca durur.
        self.assertEqual(sorulan, bolgeler[:3])
        self.assertEqual((len(kayitlar), yanit_veren, toplam), (3, 3, 5))

    def test_bolge_kodlari_istanbulu_iki_yaka_sayar(self):
        self.assertEqual(len(e.BOLGE_KODLARI), 82)
        self.assertEqual(len(set(e.BOLGE_KODLARI)), 82)
        self.assertIn("341", e.BOLGE_KODLARI)
        self.assertIn("342", e.BOLGE_KODLARI)
        self.assertNotIn("34", e.BOLGE_KODLARI)
        self.assertIn("<parametreler>06</parametreler>", e.istek_govdesi("06"))
        # EPDK belgesindeki sorgu numarası; modülden okunursa değişikliği yakalamaz.
        self.assertIn("<sorguNo>72</sorguNo>", e.istek_govdesi("06"))


class MainTest(unittest.TestCase):
    def test_kapsam_guncel_fiyat_veren_bolgeyi_sayar(self):
        """Üç bölge yanıt verdi ama yalnızca birinde güncel Shell fiyatı var."""
        import db_utils

        kayit = {"marka": "Shell", "il": "ANKARA", "ilce": "", "fiyatlar": {"Motorin": 87.1},
                 "veri_kaynagi": e.KAYNAK}
        with unittest.mock.patch.object(e, "kazi", return_value=([kayit], 3, 3)), \
             unittest.mock.patch.object(db_utils, "save_to_supabase") as kaydet, \
             unittest.mock.patch.object(db_utils, "finish_bot_run", return_value=0) as bitir, \
             unittest.mock.patch("builtins.print"):
            self.assertEqual(e.main(), 0)
        kaydet.assert_called_once_with([kayit], default_brand="Shell")
        self.assertEqual((bitir.call_args.kwargs["targets_ok"], bitir.call_args.kwargs["targets_total"]), (1, 3))


class KayitHattiTest(unittest.TestCase):
    """Bot çıktısı mevcut il fiyatı yazma yoluna olduğu gibi girer."""

    def test_kaynak_resmi_bolgesel_kaynaklarda(self):
        self.assertIn(e.KAYNAK, config.OFFICIAL_REGIONAL_SOURCES)

    def test_istanbul_yakasi_ilce_bolgesine_cevrilir(self):
        kayit = {"marka": "Shell", "il": "İSTANBUL (AVRUPA)", "ilce": "",
                 "fiyatlar": {"Motorin": 86.0}, "veri_kaynagi": e.KAYNAK}
        sonuc = normalize_scraped_item(kayit, default_brand="Shell")
        self.assertEqual((sonuc["il"], sonuc["ilce"], sonuc["veri_kapsami"]), ("ISTANBUL", "AVRUPA", "regional_official"))

    def test_yayindaki_uygulama_kaynagi_shell_diye_etiketler(self):
        # fullet_flutter station_bottom_sheet._sourceLabel sırayla bu parçaları arar;
        # ilk eşleşen etiketi yazar. Kaynak metni yalnızca "shell"e takılmalı.
        onceki_parcalar = ("opet", "bp", "petrolofisi", "aytemiz", "guzelenerji", "total", "tppd", "tp")
        kaynak = e.KAYNAK.lower()
        self.assertIn("shell", kaynak)
        self.assertEqual([p for p in onceki_parcalar if p in kaynak], [])


if __name__ == "__main__":
    unittest.main()
