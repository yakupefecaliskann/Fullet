"""Kaynak arızalarında fiyat koşusunun bütünü ne yapar? (bkz. ariza_provasi.py)"""
import re
import unittest

from ariza_provasi import (
    AYTEMIZ, BENZIN, ILLER, LPG, MARKALAR, MOTORIN, OPET, PO, SAYFA, SERVIS, SHELL, SITE, TP, TOTAL, Internet, Prova)

TAZE, BAYAT, GIZLI = {"fresh": 81}, {"stale": 81}, {"unknown": 81}
KENDI_SITESI = (PO, TOTAL, AYTEMIZ, TP, SHELL)


class ArizaProvasi(unittest.TestCase):
    def setUp(self):
        self.p = self.enterContext(Prova())
        self.assertEqual(self.p.kos(), 0, self.p.gunluk)
        self.assertEqual(self.p.alarmlar(), set())
        self.p.fiyatlar_eskiden_beri_ayni()
        self.p.zaman_gecir(6)

    def boz(self, **durum):
        adres = {"servis": SERVIS, "sayfa": SAYFA, "po": SITE[PO], "aytemiz": SITE[AYTEMIZ], "tp": SITE[TP], "total": SITE[TOTAL],
                 "shell": SITE[SHELL]}
        self.p.net.ariza.update({adres[ad]: deger for ad, deger in durum.items()})

    def zam(self, benzin=0.0, motorin=0.0, markalar=MARKALAR):
        for marka in markalar:
            self.p.net.seviye[marka][BENZIN] += benzin
            self.p.net.seviye[marka][MOTORIN] += motorin

    def durum(self, *markalar, beklenen=TAZE):
        for marka in markalar:
            for yakit in (BENZIN, MOTORIN):
                self.assertEqual(self.p.durumlar(marka, yakit), beklenen, f"{marka} {yakit}")

    def dogru(self, *markalar):
        """Gösterilen her fiyat kaynağın şu anki gerçek fiyatıdır."""
        for marka in markalar or MARKALAR:
            for yakit in (BENZIN, MOTORIN):
                taban = self.p.net.seviye[marka][yakit]
                self.assertEqual(self.p.yanlis(marka, yakit, lambda il: {round(taban + ILLER.index(il) % 20 / 100, 2)}),
                                 [], f"{marka} {yakit}")

    def alarm(self, parca):
        self.assertTrue([b for _, b in self.p.alarmlar() if parca in b], self.p.alarmlar())


class KaynakKapaninca(ArizaProvasi):
    def test_servis_kapali_sayfa_az_istekle_yeter_calisan_markalar_sorulmaz(self):
        self.boz(servis=503)
        self.zam(3, 3)
        self.assertEqual(self.p.kos(), 0)
        self.durum(*MARKALAR)
        self.dogru()
        self.assertEqual({marka for marka, _ in self.p.net.sorulan}, {OPET})
        self.assertLessEqual(self.p.net.istekler[SAYFA], 25)  # eskiden ~300, altı markayla ~750
        self.alarm("EPDK servisi kapalı")

    def test_sayfa_reddederse_tek_istekle_durulur(self):
        self.boz(servis=503, sayfa=418)
        self.assertEqual(self.p.kos(), 1)
        self.assertEqual(self.p.net.istekler[SAYFA], 1)  # botun ikinci denemesi dahil
        self.durum(*KENDI_SITESI)
        self.alarm("EPDK'nın iki yolu da kapalı")
        self.assertTrue([b for b in self.p.net.discord if "iki yolu da kapalı" in b])

    def test_uzun_epdk_kesintisinde_eski_fiyat_guncel_gorunmez(self):
        self.boz(servis=503, sayfa=418)
        for saat, beklenen in ((14, BAYAT), (30, GIZLI)):
            self.p.zaman_gecir(saat)
            self.p.kos()
            self.durum(OPET, beklenen=beklenen)
            self.durum(*KENDI_SITESI)

    def test_bes_site_birden_kapaninca_epdk_bildirimi_yazilir(self):
        self.boz(po=403, aytemiz=403, tp=403, total=403, shell=403)
        self.zam(3, 3)
        self.p.kos()
        self.durum(*MARKALAR)
        self.dogru()
        # Reddeden siteye hedef hedef gidilmez: ilk istek ve botun bir kez yinelenmesi.
        self.assertEqual([self.p.net.istekler[SITE[marka]] for marka in KENDI_SITESI], [2, 2, 2, 2, 2])

    def test_site_ve_servis_birlikte_kapaninca_yalniz_dusen_marka_sayfadan_okunur(self):
        self.boz(po=403, servis=503)
        self.zam(3, 3)
        self.p.kos()
        self.durum(*MARKALAR)
        self.dogru()
        self.assertEqual({marka for marka, _ in self.p.net.sorulan}, {OPET, PO})

    def test_shell_sitesi_ve_epdk_servisi_kapaninca_shell_sayfadan_surer(self):
        self.boz(shell=503, servis=503)
        self.zam(3, 3)
        self.p.kos()
        self.durum(*MARKALAR)
        self.dogru()
        self.assertEqual({marka for marka, _ in self.p.net.sorulan}, {SHELL, OPET})

    def test_shell_listesi_birakilmissa_eski_fiyat_yazilmaz(self):
        self.boz(shell=lambda _, metin: re.sub(r"\d\d\.\d\d\.20\d\d", "01.09.2026", metin))
        self.zam(3, 3)
        self.p.kos()
        self.durum(SHELL)
        self.dogru(SHELL)  # EPDK'dan
        self.alarm("Shell fiyatı yedek kaynaktan")

    def test_markanin_getiremedigi_iller_epdkdan_surer(self):
        def kirk_il(_, metin):
            parcalar = metin.split("<tr>")
            return "<tr>".join(parcalar[:41]) + "</table>"

        self.boz(po=kirk_il)
        for _ in range(3):
            self.p.kos()
            self.p.zaman_gecir(7)
        self.p.kos()
        self.durum(PO)
        self.alarm("po_bot.py hedeflerin bir kısmını okuyamadı")


class BozukFiyatGelince(ArizaProvasi):
    def test_sutun_sirasi_basligiyla_degisirse_dogru_okunur(self):
        def degistir(_, metin):
            metin = re.sub(r"<th>(Benzin[^<]*)<th>(Motorin[^<]*)", r"<th>\2<th>\1", metin, count=1)
            return re.sub(r"</a><td>([\d,]+)<td>([\d,]+)", r"</a><td>\2<td>\1", metin)

        self.boz(aytemiz=degistir)
        self.assertEqual(self.p.kos(), 0)
        self.dogru()

    def test_karisan_sutun_yazilmaz_yerine_epdk_gelir(self):
        """Fark %9: 2 Ocak 2027'ye kadar kapıdan geçip 81 ilde yanlış fiyat yazıyordu."""
        self.boz(po=lambda _, metin: re.sub(r"(<tr><td>[^<]*</td>)(<td>[^<]*</td>)(<td>[^<]*</td>)", r"\1\3\2", metin))
        self.zam(1, 1)
        self.p.kos()
        self.durum(PO)
        self.dogru()
        self.alarm("Petrol Ofisi fiyatı yedek kaynaktan")

    def test_tek_ildeki_bozuk_fiyat_yazilmaz_ve_haber_verilir(self):
        for marka in KENDI_SITESI:
            self.p.net.il_fiyati[(marka, "IZMIR", BENZIN)] = 57.50
        self.p.kos()
        self.dogru()
        for marka in KENDI_SITESI:
            self.alarm(f"{marka}: bazı illerde bozuk fiyat geldi")

    def test_lpg_sutunu_kaybolunca_eski_lpg_korunur(self):
        self.boz(po=lambda _, metin: metin.replace("PO/gaz Otogaz", "Yeni ürün"))
        self.p.kos()
        self.assertEqual(self.p.durumlar(PO, LPG), TAZE)
        self.alarm("po_bot.py failed")


class PetrolOfisiLpgYedegi(ArizaProvasi):
    """Petrol Ofisi'nin LPG'si sitesinden gelmeyince EPDK tarifesinden sürer."""

    def lpg_dogru(self):
        taban = self.p.net.seviye[PO][LPG]
        self.assertEqual(self.p.durumlar(PO, LPG), TAZE)
        self.assertEqual(self.p.yanlis(PO, LPG, lambda il: {round(taban + ILLER.index(il) % 20 / 100, 2)}), [])

    def test_site_kapaliyken_servisten_sonra_sayfadan_surer_site_donunce_uyari_kapanir(self):
        self.boz(po=403)
        self.p.kos()  # son doğrulama 6 saat önce: LPG sorulmaz
        self.assertNotIn("Petrol Ofisi LPG", self.p.gunluk)
        self.p.zaman_gecir(6)
        self.p.net.seviye[PO][LPG] += 4
        self.p.kos()
        self.lpg_dogru()
        self.alarm("Petrol Ofisi LPG fiyatı yedek kaynaktan")
        self.boz(servis=503)
        self.p.fiyatlar_eskiden_beri_ayni()
        self.p.zaman_gecir(12)
        self.p.net.seviye[PO][LPG] -= 3
        self.p.kos()
        self.lpg_dogru()
        self.assertIn((PO, "Otogaz"), self.p.net.sorulan)
        self.p.net.ariza.clear()
        self.p.zaman_gecir(6)
        self.assertEqual(self.p.kos(), 0)
        self.assertEqual([b for _, b in self.p.alarmlar() if "LPG" in b], [])

    def test_kapidan_gecemeyen_lpg_de_yedekten_surer(self):
        # Sütun adı doğru, içindeki fiyat LPG olamaz: bot LPG'yi yazmaz ama çalışmaya devam eder.
        self.boz(po=lambda _, metin: re.sub(r"<td>4[67]\.\d\d TL/LT</td></tr>", "<td>75.00 TL/LT</td></tr>", metin))
        self.p.zaman_gecir(6)
        self.p.kos()
        self.lpg_dogru()

    def test_uc_kaynak_da_kapaliysa_eski_lpg_guncel_gorunmez(self):
        self.boz(po=403, servis=503, sayfa=418)
        for saat, beklenen in ((14, BAYAT), (30, GIZLI)):
            self.p.zaman_gecir(saat)
            self.p.kos()
            self.assertEqual(self.p.durumlar(PO, LPG), beklenen)
        self.alarm("Petrol Ofisi LPG: yedek fiyat yazılamadı")


class ZamGecesi(ArizaProvasi):
    def test_butun_markalarin_buyuk_degisimi_ayni_kosuda_yazilir(self):
        for benzin, motorin in ((0, 10.5), (4, -10.5), (-4, 0)):
            self.zam(benzin, motorin)
            self.assertEqual(self.p.kos(), 0, self.p.gunluk[-2000:])
            self.dogru()
            self.assertEqual(self.p.alarmlar(), set())
            self.p.zaman_gecir(6)

    def test_zam_gecesi_epdk_kapaliyken_site_markalari_dogru_kalanlar_uyarili(self):
        self.boz(servis=503, sayfa=418)
        self.zam(3, 3)
        self.p.kos()
        self.durum(*KENDI_SITESI)
        self.dogru(*KENDI_SITESI)
        self.alarm("Opet: Motorin piyasadan kopuk")

    def test_tek_markada_gorulen_buyuk_sicrama_tutulur(self):
        self.zam(motorin=10.5, markalar=[PO])
        self.p.kos()
        self.assertLess(max(f for f, _ in self.p.fiyatlar(PO, MOTORIN).values()), 90)
        self.alarm("Petrol Ofisi Motorin çapraz doğrulamayı geçemedi")


class VeritabaniArizasi(ArizaProvasi):
    def test_denetlenemeyen_ya_da_yazilamayan_fiyat_kosuyu_kirmizi_yapar(self):
        self.zam(3, 3)
        onceki = {marka: self.p.fiyatlar(marka, MOTORIN) for marka in MARKALAR}
        for islem in ("select", "upsert"):
            self.p.db.hata = lambda tablo, i, islem=islem: (tablo, i) == ("fiyatlar", islem)
            with self.subTest(islem):
                self.assertEqual(self.p.kos(), 1)
                self.assertEqual({m: {il: f for il, (f, _) in self.p.fiyatlar(m, MOTORIN).items()} for m in MARKALAR},
                                 {m: {il: f for il, (f, _) in iller.items()} for m, iller in onceki.items()})


class ProvaKapaliDevre(unittest.TestCase):
    def test_taninmayan_adrese_istek_gitmez(self):
        import requests
        with Prova(), self.assertRaises(AssertionError):
            requests.get("https://example.com")

    def test_sahte_siteler_gercek_basliklari_tasir(self):
        self.assertIn("PO/gaz Otogaz", Internet()._po(None))


if __name__ == "__main__":
    unittest.main()
