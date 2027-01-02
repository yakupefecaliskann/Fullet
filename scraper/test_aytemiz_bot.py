import unittest
import unittest.mock

import aytemiz_bot

BASLIKLAR = ("İl", "Benzin (Aytemiz Optimum Kurş. 95 Oktan) (TL/lt)", "Motorin (Aytemiz Dizel) (TL/lt)",
             "Motorin (Aytemiz Optimum Euro Dizel) (TL/lt)", "Kalorifer Yakıtı (TL/kg)", "Fuel Oil (TL/kg)")
ADANA = ("Adana", "79,30", "86,30", "86,40", "54,76", "44,16")


def _tablo(basliklar, *satirlar, kapanis=""):
    """Site hücreleri kapatmıyor; `kapanis` verilirse düzgün HTML olur."""
    def satir(etiket, hucreler):
        return "<tr>" + "".join(f"<{etiket}>{h}{kapanis and f'</{etiket}>'}" for h in hucreler)
    return "<table>" + satir("th", basliklar) + "".join(satir("td", s) for s in satirlar) + "</table>"


class AytemizParserTest(unittest.TestCase):
    def _oku(self, sayfa):
        yanit = unittest.mock.Mock(text=sayfa)
        with unittest.mock.patch.object(aytemiz_bot.HTTP, "get", return_value=yanit), \
             unittest.mock.patch("builtins.print"):
            return {k["il"]: k["fiyatlar"] for k in aytemiz_bot.scrape_data()}

    def test_yalnizca_pompa_yakitlari_okunur_kapanmayan_hucrede_de(self):
        son = ("Zonguldak", "79,50", "86,50", "86,50", "54,80", "44,20")
        for kapanis in ("", "x"):
            with self.subTest(kapanis=kapanis):
                self.assertEqual(self._oku(_tablo(BASLIKLAR, ADANA, son, kapanis=kapanis)),
                                 {"Adana": {"Kursunsuz 95": 79.3, "Motorin": 86.3},
                                  "Zonguldak": {"Kursunsuz 95": 79.5, "Motorin": 86.5}})

    def test_sutun_sirasi_degisirse_basliktan_bulunur(self):
        sira = (0, 2, 4, 1, 3, 5)
        sayfa = _tablo([BASLIKLAR[i] for i in sira], [ADANA[i] for i in sira])
        self.assertEqual(self._oku(sayfa), {"Adana": {"Kursunsuz 95": 79.3, "Motorin": 86.3}})

    def test_hucresi_eksik_satir_alinmaz(self):
        """Benzin hücresi düşerse motorin onun yerine kayardı."""
        self.assertEqual(self._oku(_tablo(BASLIKLAR, ADANA, ("Ankara", "86,30", "86,30", "54,76", "44,16"))),
                         {"Adana": {"Kursunsuz 95": 79.3, "Motorin": 86.3}})


if __name__ == "__main__":
    unittest.main()
