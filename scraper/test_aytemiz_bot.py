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
        yanit = unittest.mock.Mock(text=sayfa, status_code=200)
        with unittest.mock.patch.object(aytemiz_bot.HTTP, "get", return_value=yanit), \
             unittest.mock.patch.object(aytemiz_bot.aytemiz_arsiv, "oku", side_effect=ConnectionError("503")), \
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


def _ilce(il, ilce, benzin, motorin):
    return {"City": il, "County": ilce, "Price1": benzin, "Price3": motorin, "Price10": 46.7}


class BayatSayfaTest(unittest.TestCase):
    """2 Ocak 2027: sayfa benzini 64,79 TL gösterdi, sitenin arşivinde 79 TL'ydi."""

    def _oku(self, ankara, yanit=None, arsiv=None):
        yanit = yanit or unittest.mock.Mock(status_code=200, text=_tablo(BASLIKLAR, ADANA, ("Ankara", *ankara)))
        satirlar = [_ilce("Adana", "Adana", 79.3, 86.3), _ilce("Adana", "Ceyhan", 79.9, 86.9),
                    _ilce("İstanbul", "İstanbul / Avrupa", 77.5, 84.3), _ilce("İstanbul", "Kadıköy", 77.3, 84.2),
                    _ilce("Ankara", "Ankara", 78.5, 85.4)]
        with unittest.mock.patch.object(aytemiz_bot.HTTP, "get", return_value=yanit), \
             unittest.mock.patch.object(aytemiz_bot.aytemiz_arsiv, "oku", **(arsiv or {"return_value": satirlar})) as oku, \
             unittest.mock.patch("builtins.print"):
            return {k["il"]: k["fiyatlar"]["Motorin"] for k in aytemiz_bot.scrape_data()}, oku

    def test_guncel_sayfada_arsivden_yalniz_ankara_sorulur(self):
        # Zam gecesi: sayfa arşivden önce yenilendi.
        fiyatlar, oku = self._oku(("81,50", "88,90", "88,90", "54,80", "44,20"))
        self.assertEqual(fiyatlar, {"Adana": 86.3, "Ankara": 88.9})
        oku.assert_called_once_with([aytemiz_bot.aytemiz_arsiv.ANKARA])

    def test_bayat_sayfada_il_fiyatlari_arsivden_gelir(self):
        fiyatlar, _ = self._oku(("63,93", "66,20", "66,20", "48,80", "40,10"))
        self.assertEqual(fiyatlar, {"ADANA": 86.3, "ISTANBUL / Avrupa": 84.3, "ANKARA": 85.4})

    def test_tablosuz_sayfada_arsiv_okunur_ret_edende_okunmaz(self):
        bos = unittest.mock.Mock(status_code=200, text="<p>bakım</p>")
        self.assertEqual(len(self._oku((), bos)[0]), 3)
        fiyatlar, oku = self._oku((), unittest.mock.Mock(status_code=403, text=""))
        self.assertEqual(fiyatlar, {})
        oku.assert_not_called()


if __name__ == "__main__":
    unittest.main()
