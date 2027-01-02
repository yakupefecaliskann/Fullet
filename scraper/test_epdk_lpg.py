import unittest
import unittest.mock
from datetime import date, datetime, timedelta, timezone
from xml.sax.saxutils import escape

import bildirim
import epdk_lpg as l
import zam_tespiti
from epdk_bot import BOLGE_KODLARI
from il_adlari import IL_ADLARI, IL_KODLARI

SIMDI = datetime(2026, 12, 25, 18, 0, tzinfo=timezone.utc)
SHELL, AYTEMIZ, MILANGAZ = l.UNVANLAR

DIGER = {"Aytemiz": 47.0, "TotalEnergies": 48.0}  # Shell sınanırken sağlam gelenler


def _yanit(*satirlar):
    ic = "<Results><Metadata/><Table>" + "".join(
        f"<Row><c1>{u}</c1><c2>{escape(d)}</c2><c3>{f}</c3></Row>" for u, d, f in satirlar) + "</Table></Results>"
    return ('<S:Envelope xmlns:S="http://schemas.xmlsoap.org/soap/envelope/"><S:Body><r>'
            f"<return>{escape(ic)}</return></r></S:Body></S:Envelope>")


def _istasyon(kimlik, marka, il="ANKARA", ilce="CANKAYA"):
    return {"id": kimlik, "marka": marka, "il": il, "ilce": ilce, "aktif": True, "visibility_status": "visible"}


class CozmeTest(unittest.TestCase):
    def test_yalnizca_taninan_markanin_otogazi(self):
        metin = _yanit(("Tüplü LPG 12 KG", SHELL, "1820.0"), ("Otogaz", SHELL, "48.1234"),
                       ("Otogaz", AYTEMIZ, "yok"), ("Otogaz", "AYGAZ ANONİM ŞİRKETİ", "49.59"),
                       ("Otogaz", MILANGAZ, "47.50"), ("Otogaz", "GÜZEL ENERJİ AKARYAKIT ANONİM ŞİRKETİ", "69.64"))
        self.assertEqual(l.yaniti_coz(metin), {"Shell": 48.12, "TotalEnergies": 47.5})

    def test_istek_gunu_ve_il_kodunu_ayri_parametreyle_yollar(self):
        with unittest.mock.patch.object(l, "_OTURUM") as oturum:
            oturum.post.return_value.text = _yanit(("Otogaz", SHELL, "48.12"))
            self.assertEqual(l.bolgeyi_sor("06", date(2026, 12, 25)), {"Shell": 48.12})
        govde = oturum.post.call_args.kwargs["data"].decode("utf-8")
        self.assertIn("<sorguNo>54</sorguNo><parametreler>25/12/2026</parametreler><parametreler>6</parametreler>",
                      govde)


class TarifeTest(unittest.TestCase):
    def _oku(self, sor, yedek=lambda gun, sure_doldu, markalar: {}):
        with unittest.mock.patch("builtins.print"):
            return l.epdkden_oku(date(2026, 12, 25), sor=sor, yedek=yedek)

    def test_dusen_bolge_ve_aykiri_fiyat_atlanir(self):
        def sor(kod, _):
            if kod == "06":
                raise TimeoutError
            return {**DIGER, "Shell": 480.0 if kod == "35" else 48.0}

        tarife, sorunlu = self._oku(sor)
        self.assertEqual(sorunlu, [])
        self.assertNotIn(("Shell", "06"), tarife)
        self.assertNotIn(("Shell", "35"), tarife)
        self.assertEqual(tarife[("Aytemiz", "35")], 47.0)

    def test_servisten_okunamayan_bolge_sayfadan_tamamlanir(self):
        def sor(kod, _):
            if kod == "06":
                raise TimeoutError
            return {**DIGER, "Shell": 48.0}

        tarife, sorunlu = self._oku(sor, lambda gun, sure_doldu, markalar: {"06": {"Shell": 48.5}, "35": {"Shell": 49.0}})
        self.assertEqual((sorunlu, tarife[("Shell", "06")], tarife[("Shell", "35")]), ([], 48.5, 48.0))

    def test_servis_kapaliyken_butun_fiyatlar_sayfadan_gelir(self):
        def kapali(kod, _):
            raise ConnectionError("503")

        tarife, sorunlu = self._oku(kapali, lambda gun, sure_doldu, markalar: {k: {**DIGER, "Shell": 48.0} for k in BOLGE_KODLARI})
        self.assertEqual((sorunlu, len(tarife)), ([], 3 * len(BOLGE_KODLARI)))

    def test_servis_tamsa_sayfa_sorulmaz(self):
        yedek = unittest.mock.Mock()
        self._oku(lambda kod, _: {**DIGER, "Shell": 48.0}, yedek)
        yedek.assert_not_called()

    def test_sayfada_her_bolgenin_en_yeni_gecerli_bildirimi_alinir(self):
        def satir(il, fiyat, tarih):
            return {"Il": il, "FirmaMarkasi": SHELL, "YakitTipi": "Otogaz", "Fiyat": fiyat, "Tarih": tarih}

        oku = unittest.mock.Mock(return_value=[
            satir("ANKARA", "48.14", "2027-01-01"), satir("ANKARA", "47.31", "2026-12-03"),
            satir("ANKARA", "99", "2027-01-05"), satir("İSTANBUL (AVRUPA)", "47.9", "2027-01-01"),
            satir("İSTANBUL (AVRUPA)", "48.3", "2027-01-01"), satir("VAN", "yok", "2027-01-01"),
            satir("BİLİNMEYEN", "48", "2027-01-01")])
        gun = date(2027, 1, 2)
        self.assertEqual(l.sayfadan_oku(gun, bool, ["Shell"], oku), {"06": {"Shell": 48.14}, "342": {"Shell": 48.3}})
        self.assertEqual(oku.call_args.args, ([SHELL], ["Otogaz"], gun - l.MAX_BILDIRIM_YASI, gun, bool, l.epdk_sayfa.LPG))

    def test_yarim_okunan_marka_alinmaz(self):
        az = set(BOLGE_KODLARI[:l.MIN_BOLGE - 1])
        tarife, sorunlu = self._oku(lambda kod, _: {**DIGER, **({"Shell": 48.0} if kod in az else {})})
        self.assertEqual((sorunlu, {marka for marka, _ in tarife}), (["Shell"], set(DIGER)))

    def test_yavas_servis_yayini_bekletmez(self):
        an, sorulan = [0.0], []

        def sor(kod, _):
            sorulan.append(kod)
            an[0] += l.SURE_SINIRI_SN
            return {**DIGER, "Shell": 48.0}

        with unittest.mock.patch("builtins.print"), unittest.mock.patch.object(l, "ES_ZAMANLI", 1):
            tarife, sorunlu = l.epdkden_oku(date(2026, 12, 25), sor=sor, saat=lambda: an[0],
                                              yedek=lambda gun, sure_doldu, markalar: {})
        self.assertEqual((len(sorulan), tarife, sorunlu), (2, {}, ["Shell", "Aytemiz", "TotalEnergies"]))

    def test_kapali_servise_butun_bolgeler_sorulmaz(self):
        for hata, en_cok in ((ConnectionError("503"), l.ARDISIK_HATA_SINIRI), (l.ErisimReddi("418"), 1)):
            sorulan = []

            def sor(kod, _):
                sorulan.append(kod)
                raise hata

            with self.subTest(hata=hata), unittest.mock.patch.object(l, "ES_ZAMANLI", 1):
                self._oku(sor)
                self.assertEqual(len(sorulan), en_cok)

    def test_istanbulun_bir_yakasi_eksikse_oburu_de_alinmaz(self):
        tarife, sorunlu = self._oku(lambda kod, _: {**DIGER, **({} if kod == "342" else {"Shell": 48.0})})
        self.assertEqual(sorunlu, [])
        self.assertEqual({m for m, kod in tarife if kod in ("341", "342")}, set(DIGER))
        self.assertIn(("Shell", "06"), tarife)

    def test_alarm_taze_fiyati_kalmayan_markada_acilir_okunanda_kapanir(self):
        def alarmlar(shell_durumu):
            iller = {"ANKARA": {"LPG": [{"marka": "Shell", "durum": shell_durumu, "degisim_izlenmez": True}]}}
            acilan, kapanan = [], []
            l.alarmlari_guncelle(["Shell"], iller, lambda **k: acilan.append(k["title"]),
                                 lambda **k: kapanan.append(k["title"]))
            return acilan, kapanan

        oburleri = [f"{marka}: EPDK'dan LPG fiyatı gelmedi" for marka in DIGER]
        self.assertEqual(alarmlar("stale"), (["Shell: EPDK'dan LPG fiyatı gelmedi"], oburleri))
        self.assertEqual(alarmlar("fresh"), ([], oburleri))


class KaynakSirasiTest(unittest.TestCase):
    """Önce dağıtıcının sitesi, yalnızca okunamayan marka EPDK'dan."""

    def _oku(self, siteler, epdk):
        with unittest.mock.patch("builtins.print"):
            return l.tarifeyi_oku(lambda: {kod: siteler for kod in BOLGE_KODLARI}, epdk)

    def test_siteler_tamsa_epdk_sorulmaz(self):
        epdk = unittest.mock.Mock()
        tarife, sorunlu = self._oku({**DIGER, "Shell": 47.3}, epdk)
        self.assertEqual((sorunlu, len(tarife), tarife[("Shell", "06")]), ([], 3 * len(BOLGE_KODLARI), 47.3))
        epdk.assert_not_called()

    def test_yalniz_okunamayan_marka_epdkdan_tamamlanir(self):
        epdk = unittest.mock.Mock(return_value=({("Shell", "06"): 48.0}, []))
        tarife, sorunlu = self._oku(DIGER, epdk)
        epdk.assert_called_once_with(markalar=["Shell"])
        self.assertEqual((sorunlu, tarife[("Shell", "06")], tarife[("Aytemiz", "06")]), ([], 48.0, 47.0))

    def test_oburlerinden_kopuk_site_fiyati_alinmaz(self):
        """Aytemiz'in LPG sayfası 2 Ocak 2027'de 32,33 TL gösterdi; öbürleri 47 TL'ydi."""
        epdk = unittest.mock.Mock(return_value=({}, ["Aytemiz"]))
        tarife, sorunlu = self._oku({"Shell": 47.3, "TotalEnergies": 46.1, "Aytemiz": 32.33}, epdk)
        epdk.assert_called_once_with(markalar=["Aytemiz"])
        self.assertEqual({marka for marka, _ in tarife}, {"Shell", "TotalEnergies"})

    def test_ikisi_de_okunamayan_marka_sorunludur(self):
        tarife, sorunlu = self._oku(DIGER, lambda markalar: ({}, list(markalar)))
        self.assertEqual((sorunlu, {marka for marka, _ in tarife}), (["Shell"], set(DIGER)))


class OkumaYukuTest(unittest.TestCase):
    def _gerekli(self, **yaslar):
        return l.okuma_gerekli({"ANKARA": {"LPG": [
            {"marka": marka, "degisim_izlenmez": True, "son_dogrulama": l.iso_utc(SIMDI - timedelta(hours=saat))}
            for marka, saat in yaslar.items()]}}, SIMDI)

    def test_kaynaklara_ancak_fiyat_eskiyince_ya_da_hic_yoksa_gidilir(self):
        self.assertFalse(self._gerekli(Shell=6, Aytemiz=6, TotalEnergies=10))
        self.assertTrue(self._gerekli(Shell=6, Aytemiz=6, TotalEnergies=12))
        self.assertTrue(self._gerekli(Shell=6, Aytemiz=6))
        self.assertTrue(l.okuma_gerekli({}, SIMDI))


class PoLpgDenetimiTest(unittest.TestCase):
    def _denetle(self, po, durum="fresh"):
        lpg = [{"marka": "Petrol Ofisi", "fiyat": po, "durum": "fresh"},
               {"marka": "Shell", "fiyat": 47.9, "durum": durum, "degisim_izlenmez": True},
               {"marka": "Aytemiz", "fiyat": 46.8, "durum": durum, "degisim_izlenmez": True}]
        ac, kapat = unittest.mock.Mock(), unittest.mock.Mock()
        l.po_lpgsini_denetle({"ANKARA": {"LPG": lpg}}, ac, kapat)
        return ac.call_count, kapat.call_count

    def test_yanlis_sutun_uyari_acar_olagan_fiyat_kapatir(self):
        self.assertEqual(self._denetle(59.45), (1, 0))  # kalorifer yakıtı sütunu; oran bandından geçiyordu
        self.assertEqual(self._denetle(46.6), (0, 1))

    def test_taze_karsilastirma_yoksa_uyariya_dokunulmaz(self):
        self.assertEqual(self._denetle(59.45, durum="stale"), (0, 0))


class IlOzetiTest(unittest.TestCase):
    ISTASYONLAR = [
        _istasyon("s1", "Shell"), _istasyon("a1", "Aytemiz"), _istasyon("o1", "Opet"), _istasyon("p1", "Petrol Ofisi"),
        _istasyon("s2", "Shell", "ISTANBUL", "KADIKOY"), _istasyon("s3", "Shell", "ISTANBUL", "SISLI"),
        _istasyon("s4", "Shell", "ISTANBUL", ""), _istasyon("a2", "Aytemiz", "VAN"),
    ]
    TARIFE = {("Shell", "06"): 48.12, ("Aytemiz", "06"): 46.71, ("Shell", "341"): 47.9, ("Shell", "342"): 48.3}

    def _ozet(self):
        po = [{"istasyon_id": "p1", "yakit_tipi": "LPG", "fiyat": 46.59, "price_status": "fresh",
               "son_dogrulama": "2026-12-25T17:00:00Z"}]
        ek = l.il_satirlari(self.TARIFE, self.ISTASYONLAR, SIMDI)
        return zam_tespiti.ozet_olustur([], po, self.ISTASYONLAR, SIMDI, il_ek_satirlari=ek)["iller"]

    def test_il_fiyati_markanin_istasyonu_olan_ilde_gorunur(self):
        iller = self._ozet()
        self.assertEqual([(k["marka"], k["fiyat"], k.get("degisim_izlenmez")) for k in iller["ANKARA"]["LPG"]],
                         [("Aytemiz", 46.71, True), ("Petrol Ofisi", 46.59, None), ("Shell", 48.12, True)])
        self.assertNotIn("VAN", iller)  # Aytemiz'in Van tarifesi yok: uydurulmaz

    def test_istanbulun_iki_yakasi_aralik_olur(self):
        kayit, = self._ozet()["ISTANBUL"]["LPG"]
        self.assertEqual((kayit["en_dusuk"], kayit["en_yuksek"], kayit["istasyon"]), (47.9, 48.3, 2))

    def test_po_lpg_zammi_hala_bildirilebilir(self):
        """Üç markanın LPG'si görünse de zammı yalnızca PO'dan izlenir: teyit beklenmez."""
        tek_kaynak = bildirim._tek_kaynak_markalari(self._ozet())
        self.assertEqual(tek_kaynak.get("LPG"), "Petrol Ofisi")
        olay = {"supheli": False, "yakit": "LPG", "teyitli": False, "markalar": {"Petrol Ofisi": 1.5}}
        self.assertTrue(bildirim.bildirilebilir_mi(olay, tek_kaynak))


    def test_istasyon_satiriyla_karisan_grup_isaretlenmez(self):
        """İstasyona yazılan LPG de varsa markanın zammı akıştan izlenir."""
        istasyonlar = [_istasyon("s1", "Shell"), _istasyon("s2", "Shell")]
        kendi = [{"istasyon_id": "s2", "yakit_tipi": "LPG", "fiyat": 48.0, "price_status": "fresh"}]
        ek = l.il_satirlari({("Shell", "06"): 48.12}, istasyonlar[:1], SIMDI)
        kayit, = zam_tespiti.ozet_olustur([], kendi, istasyonlar, SIMDI, il_ek_satirlari=ek)["iller"]["ANKARA"]["LPG"]
        self.assertEqual((kayit["istasyon"], kayit.get("degisim_izlenmez")), (2, None))


class TasimaTest(unittest.TestCase):
    def _tasi(self, yas_saat, simdiki=(), **alanlar):
        onceki = {"marka": "Shell", "fiyat": 48.12, "durum": "fresh", "degisim_izlenmez": True,
                  "son_dogrulama": l.iso_utc(SIMDI - timedelta(hours=yas_saat)), **alanlar}
        iller = {"ANKARA": {"LPG": [{"marka": m, "fiyat": 47.0} for m in simdiki]} if simdiki else {}}
        sayi = l.eksikleri_tasi(iller, {"ANKARA": {"LPG": [onceki]}, "VAN": {"LPG": [onceki]}}, SIMDI)
        self.assertEqual(set(iller), {"ANKARA"})
        return sayi, iller["ANKARA"].get("LPG", [])

    def test_eksik_marka_eski_dogrulama_zamaniyla_eklenir(self):
        sayi, kayitlar = self._tasi(6, ["Aytemiz", "TotalEnergies"])
        self.assertEqual((sayi, [k["marka"] for k in kayitlar]), (1, ["Aytemiz", "Shell", "TotalEnergies"]))
        self.assertEqual((kayitlar[1]["durum"], kayitlar[1]["son_dogrulama"]), ("fresh", "2026-12-25T12:00:00Z"))

    def test_hic_lpg_okunamayan_il(self):
        self.assertEqual(self._tasi(6)[0], 1)

    def test_yaslanan_fiyat_once_bayatlar_sonra_duser(self):
        self.assertEqual(self._tasi(18)[1][0]["durum"], "fresh")
        self.assertEqual(self._tasi(19)[1][0]["durum"], "stale")
        self.assertEqual(self._tasi(48)[0], 1)
        self.assertEqual(self._tasi(49), (0, []))

    def test_yeni_fiyatin_yerine_gecmez(self):
        self.assertEqual(self._tasi(6, ["Shell"]), (0, [{"marka": "Shell", "fiyat": 47.0}]))

    def test_istasyon_fiyati_ve_zamansiz_kayit_tasinmaz(self):
        self.assertEqual(self._tasi(6, degisim_izlenmez=False)[0], 0)
        self.assertEqual(self._tasi(6, son_dogrulama=None)[0], 0)


class IlKoduTest(unittest.TestCase):
    def test_81_il_ve_bilinen_kodlar(self):
        self.assertEqual(set(IL_KODLARI), set(IL_ADLARI))
        self.assertEqual({il: IL_KODLARI[il] for il in ("ADANA", "ANKARA", "ISTANBUL", "IZMIR", "MERSIN", "DUZCE")},
                         {"ADANA": "01", "ANKARA": "06", "ISTANBUL": "34", "IZMIR": "35", "MERSIN": "33", "DUZCE": "81"})


if __name__ == "__main__":
    unittest.main()
