"""Hedef hedef (il il) okuyan botlar: bir ilin hatası öbür illeri düşürmez."""

import contextlib
import io
import runpy
import unittest
import unittest.mock

import http_utils
import total_bot
import tp_bot
from normalization import PROVINCES, covered_provinces
from run_all_bots import BOT_TIMEOUTS_SECONDS
from sanity_gate import TEYIT_BEKLEMESI_SN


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
        satirlar = http_utils.scrape_targets("Marka", range(len(sonuclar)), oku)
    return satirlar, denenen, cikti.getvalue()


class HedefOkumaTest(unittest.TestCase):
    HATA = TimeoutError("zaman aşımı")

    def test_dusen_il_oburlerini_etkilemez(self):
        satirlar, _, cikti = _oku([["a"], self.HATA, ["b"], self.HATA, ["c"]])
        self.assertEqual(satirlar, ["a", "b", "c"])
        self.assertIn("Marka 1 okunamadı: zaman aşımı", cikti)

    def test_ust_uste_hatada_durur_okunanlari_verir(self):
        satirlar, denenen, _ = _oku([["a"], self.HATA, self.HATA, ["b"]])
        self.assertEqual((satirlar, denenen), (["a"], [0, 1, 2]))


class IlBazliBotlarTest(unittest.TestCase):
    def test_total_bir_il_duserse_oburlerini_verir(self):
        iller = [{"city_id": n, "city_name": ad, "active": True} for n, ad in enumerate(("BOLU", "VAN", "RIZE"))]

        def yanit(yol):
            if yol == "/exapi/fuel_price_cities":
                return iller
            if yol.endswith("/1"):
                raise TimeoutError
            return [{"county_name": "MERKEZ", "motorin": "87,10"}]

        with unittest.mock.patch.object(total_bot, "_get_json", yanit), contextlib.redirect_stdout(io.StringIO()):
            satirlar = total_bot.scrape_data()
        self.assertEqual([s["il"] for s in satirlar], ["BOLU", "RIZE"])

    def test_total_kendi_servisindeki_otogazi_okumaz(self):
        satir = {"county_name": "MERKEZ-ANADOLU", "motorin": "87,10", "otogaz": "69,64"}
        with unittest.mock.patch.object(total_bot, "_get_json", return_value=[satir]):
            [kayit] = total_bot._scrape_city({"city_id": 1, "city_name": "ISTANBUL"})
        self.assertEqual(kayit["fiyatlar"], {"Motorin": 87.1})

    def test_listeden_cikan_il_kapsamda_eksiktir(self):
        """Payda kaynağın listesi değil 81 il: liste kısalsa da kapsam %100 görünmez."""
        self.assertEqual(len(PROVINCES), 81)
        iller = sorted(PROVINCES - {"VAN"})
        satirlar = [{"il": il, "ilce": "MERKEZ", "fiyatlar": {"Motorin": 87.1}} for il in iller] * 2
        self.assertEqual(covered_provinces(satirlar), 80)
        self.assertEqual(covered_provinces([{"il": "Kahramanmaraş"}, {"il": "kahramanmaras"}, {"il": "Kıbrıs"}]), 1)
        for bot in ("total_bot", "tp_bot"):
            with self.subTest(bot=bot), unittest.mock.patch("http_utils.HTTP.get", side_effect=TimeoutError), \
                    unittest.mock.patch("db_utils.finish_bot_run", return_value=1) as bitir, \
                    contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
                runpy.run_module(bot, run_name="__main__")
            self.assertEqual((bitir.call_args.kwargs["targets_ok"], bitir.call_args.kwargs["targets_total"]), (0, 81))

    def test_iki_asili_il_ve_yazma_bot_suresine_sigar(self):
        """Yoksa bot, durma kararından önce öldürülür ve okunan fiyatlar yazılmaz."""
        retry = http_utils.HTTP.get_adapter("https://").max_retries
        bekleme = sum(retry.backoff_factor * 2 ** (n - 1) for n in range(2, retry.total + 1))
        asili_il = (retry.total + 1) * 30 + bekleme
        for bot in ("total_bot.py", "tp_bot.py"):
            self.assertLessEqual(http_utils.MAX_CONSECUTIVE_TARGET_ERRORS * asili_il + 114 + TEYIT_BEKLEMESI_SN,
                                 BOT_TIMEOUTS_SECONDS[bot])
            # Aynı anda çalışırlar: koşunun süresini en uzun bot belirler.
            self.assertLess(BOT_TIMEOUTS_SECONDS[bot], BOT_TIMEOUTS_SECONDS["epdk_bot.py"])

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
