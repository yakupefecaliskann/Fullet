import contextlib
import io
import os
import unittest
import unittest.mock
from types import SimpleNamespace

import purge_inactive_stations
from sayfalama import tum_satirlar


class _Sorgu:
    """PostgREST gibi: istenen aralık ne olursa olsun en çok 1000 satır döner."""

    def __init__(self, satirlar):
        self.satirlar = satirlar
        self.aralik = (0, 999)

    def order(self, kolon):
        assert kolon == "id"
        return self

    def range(self, ilk, son):
        self.aralik = (ilk, min(son, ilk + 999))
        return self

    def execute(self):
        ilk, son = self.aralik
        return SimpleNamespace(data=self.satirlar[ilk:son + 1])

    def __getattr__(self, _ad):  # select, eq, lt
        return lambda *_a, **_k: self


class SayfalamaTest(unittest.TestCase):
    def test_sayfa_sinirlari(self):
        for adet in (0, 1, 999, 1000, 1001, 2500):
            with self.subTest(adet=adet):
                satirlar = [{"id": n} for n in range(adet)]
                self.assertEqual(tum_satirlar(lambda: _Sorgu(satirlar)), satirlar)

    def test_temizlik_bin_kayittan_fazlasini_da_gorur(self):
        """Sayfalamasız okuma 1000'den sonrasını sessizce bırakıyordu."""
        tablolar = {"istasyonlar": [{"id": n, "marka": "Opet"} for n in range(1500)]}
        istemci = SimpleNamespace(table=lambda ad: _Sorgu(tablolar.get(ad, [])))
        with unittest.mock.patch.object(purge_inactive_stations, "supabase", istemci), \
                unittest.mock.patch.dict(os.environ, {"FULLET_ALLOW_DB_WRITE": "0"}), \
                contextlib.redirect_stdout(io.StringIO()) as cikti:
            self.assertEqual(purge_inactive_stations.main(), 0)
        self.assertIn("Silinecek: 1500 istasyon", cikti.getvalue())


if __name__ == "__main__":
    unittest.main()
