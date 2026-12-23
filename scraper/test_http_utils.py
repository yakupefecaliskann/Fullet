"""Hedef hedef (il il) okuyan botlar: bir ilin hatası öbür illeri düşürmez."""

import contextlib
import io
import unittest
import unittest.mock

import http_utils
import total_bot
import tp_bot


def _oku(sonuclar):
    """Her hedef için sıradaki sonucu verir; istisna ise fırlatır."""
    denenen = []

    def oku(hedef):
        denenen.append(hedef)
        sonuc = sonuclar[hedef]
        if isinstance(sonuc, Exception):
            raise sonuc
        return sonuc

    with contextlib.redirect_stdout(io.StringIO()) as cikti:
        satirlar, basarili = http_utils.scrape_targets("Marka", range(len(sonuclar)), oku)
    return satirlar, basarili, denenen, cikti.getvalue()


class HedefOkumaTest(unittest.TestCase):
    HATA = TimeoutError("zaman aşımı")

    def test_dusen_il_oburlerini_etkilemez(self):
        satirlar, basarili, _, cikti = _oku([["a"], self.HATA, ["b"], self.HATA, ["c"]])
        self.assertEqual((satirlar, basarili), (["a", "b", "c"], 3))
        self.assertIn("Marka 1 okunamadı: zaman aşımı", cikti)

    def test_satirsiz_il_kapsamda_eksiktir(self):
        self.assertEqual(_oku([["a"], []])[:2], (["a"], 1))

    def test_ust_uste_hatada_durur_okunanlari_verir(self):
        satirlar, basarili, denenen, _ = _oku([["a"], self.HATA, self.HATA, ["b"]])
        self.assertEqual((satirlar, basarili, denenen), (["a"], 1, [0, 1, 2]))


class IlBazliBotlarTest(unittest.TestCase):
    def test_total_bir_il_duserse_oburlerini_verir_ve_kapsami_bildirir(self):
        iller = [{"city_id": n, "city_name": ad, "active": True} for n, ad in enumerate(("BOLU", "VAN", "RIZE"))]

        def yanit(yol):
            if yol == "/exapi/fuel_price_cities":
                return iller
            if yol.endswith("/1"):
                raise TimeoutError
            return [{"county_name": "MERKEZ", "motorin": "87,10"}]

        with unittest.mock.patch.object(total_bot, "_get_json", yanit), contextlib.redirect_stdout(io.StringIO()):
            satirlar, basarili, toplam = total_bot.scrape_data()
        self.assertEqual(([s["il"] for s in satirlar], basarili, toplam), (["BOLU", "RIZE"], 2, 3))

    def test_tp_il_olmayan_sayfalari_hedef_saymaz(self):
        """Sitede il olmayan sayfalar da var; sayılsalardı kapsam hiç %100 olmazdı."""
        adlar = ("bolu", "gecmis", "yeni-sehir0", "kahramanmaras")
        html = "".join(f'<a href="/{ad}-akaryakit-fiyatlari">x</a>' for ad in adlar)
        with unittest.mock.patch.object(tp_bot.HTTP, "get", return_value=unittest.mock.Mock(text=html)):
            self.assertEqual(tp_bot._price_page_urls(), [
                "https://www.tppd.com.tr/bolu-akaryakit-fiyatlari",
                "https://www.tppd.com.tr/kahramanmaras-akaryakit-fiyatlari",
            ])


if __name__ == "__main__":
    unittest.main()
