import contextlib
import io
import unittest
import unittest.mock
from datetime import datetime, timedelta

import config
import shell_bot as s
from http_utils import ErisimReddi


def _urun(kod, ad):
    return {"fepProductCode": kod, "webProductName": ad}


# 2 Ocak 2027'de sitenin verdiği ürün adları.
BENZIN = _urun("37  ", "K.Benzin&nbsp;95&nbsp;Oktan</br>(TL/Lt)&nbsp;</br>Shell&nbsp;V-Power&nbsp;")
MOTORIN = _urun("34  ", "Motorin&nbsp;</br>(TL/Lt)&nbsp;</br>Shell&nbsp;V-Power&nbsp;Diesel&nbsp;")
FUEL_OIL = _urun("73  ", "Yüksek</br>Kükürtlü</br>Fuel&nbsp;Oil</br>(TL/Kg)")
KALYAK = _urun("72  ", "Kalyak</br>(TL/Kg)")
LPG = _urun("5   ", "Otogaz&nbsp;</br>(TL/Lt)</br>Shell&nbsp;Autogas&nbsp;LPG")
FIYATLAR = {"34  ": 86.4, "37  ": 79.5, "5   ": 47.33, "72  ": 60.27, "73  ": 42.57}


def _liste(*urunler, **ilceler):
    return {"products": list(urunler), "groups": [{"cityName": "ADANA", "counties": [
        {"countyName": ad, "prices": fiyatlar} for ad, fiyatlar in ilceler.items()]}]}


class ListeTest(unittest.TestCase):
    def _coz(self, liste):
        with contextlib.redirect_stdout(io.StringIO()):
            return s.listeyi_coz(liste)

    def test_urun_gorunen_adindan_taninir_sirasi_onemsiz(self):
        beklenen = {"Kursunsuz 95": 79.5, "Motorin": 86.4, "LPG": 47.33}
        for urunler in ((BENZIN, MOTORIN, KALYAK, FUEL_OIL, LPG), (LPG, FUEL_OIL, MOTORIN, KALYAK, BENZIN)):
            satir, = self._coz(_liste(*urunler, SEYHAN=FIYATLAR))
            self.assertEqual((satir["il"], satir["ilce"], satir["fiyatlar"]), ("ADANA", "SEYHAN", beklenen))

    def test_eksik_fiyatin_yerine_baska_urun_gecmez(self):
        lpgsiz = {kod: fiyat for kod, fiyat in FIYATLAR.items() if kod != "5   "}
        satir, = self._coz(_liste(BENZIN, MOTORIN, FUEL_OIL, LPG, SEYHAN=lpgsiz))
        self.assertNotIn("LPG", satir["fiyatlar"])


class KaziTest(unittest.TestCase):
    def _kazi(self, gun_once=0, hata=None):
        gun = datetime.now(s.TSI) - timedelta(days=gun_once)
        yanitlar = {"sources": {"EFFECTIVE_DATE": {"content": f"{gun:%d.%m.%Y}"}},
                    "prices": _liste(BENZIN, MOTORIN, LPG, SEYHAN=FIYATLAR, CEYHAN={"5   ": 47.33})}
        with unittest.mock.patch.object(s, "_json", side_effect=hata or yanitlar.get), \
                contextlib.redirect_stdout(io.StringIO()):
            return s.scrape_data()

    def test_istasyona_lpg_yazilmaz(self):
        self.assertEqual(self._kazi(), [{"marka": "Shell", "il": "ADANA", "ilce": "SEYHAN", "veri_kaynagi": s.KAYNAK,
                                         "fiyatlar": {"Kursunsuz 95": 79.5, "Motorin": 86.4}}])
        self.assertIn(s.KAYNAK, config.OFFICIAL_REGIONAL_SOURCES)

    def test_eski_liste_ve_ret_kayit_uretmez(self):
        self.assertEqual(self._kazi(gun_once=s.MAX_LISTE_YASI.days + 1), [])
        self.assertEqual(self._kazi(hata=ErisimReddi("403")), [])


if __name__ == "__main__":
    unittest.main()
