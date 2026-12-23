import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest import mock

import kullanim_denetimi as k
from is_akisi_metni import oku


def _denetle(sayi):
    acilan, kapanan = [], []
    k.denetle(sayi, lambda **a: acilan.append(a), lambda **a: kapanan.append(a))
    return acilan, kapanan


class DenetleTest(unittest.TestCase):
    def test_kimlikler_degismez(self):
        # system_alerts'te açık alarm (source, title) ile bulunur: değişirse kapanmaz.
        self.assertEqual((k.KAYNAK, k.BASLIK), ("kullanim_sayaci", "Olağandışı yeni cihaz artışı"))

    def test_esik_altinda_alarm_kapanir(self):
        acilan, kapanan = _denetle(k.GUNLUK_YENI_CIHAZ_ESIGI - 1)
        self.assertEqual(acilan, [])
        self.assertEqual(kapanan, [{"source": k.KAYNAK, "title": k.BASLIK}])

    def test_esikte_uyari_acilir(self):
        acilan, kapanan = _denetle(k.GUNLUK_YENI_CIHAZ_ESIGI)
        self.assertEqual(kapanan, [])
        [alarm] = acilan
        self.assertEqual((alarm["severity"], alarm["source"], alarm["title"]),
                         ("warning", k.KAYNAK, k.BASLIK))
        self.assertIn(f"{k.GUNLUK_YENI_CIHAZ_ESIGI} yeni cihaz", alarm["message"])


class SayimTest(unittest.TestCase):
    def _istemci(self, sayi):
        istemci = mock.Mock()
        self.sorgu = istemci.table.return_value.select.return_value
        self.sorgu.gte.return_value.execute.return_value = SimpleNamespace(count=sayi)
        return istemci

    def test_son_24_saatin_yeni_cihazlarini_sayar(self):
        istemci = self._istemci(7)
        simdi = datetime(2026, 12, 23, 15, tzinfo=timezone.utc)
        self.assertEqual(k.yeni_cihaz_sayisi(istemci, simdi), 7)
        istemci.table.assert_called_once_with("app_heartbeats")
        istemci.table.return_value.select.assert_called_once_with(
            "install_id", count="exact", head=True)
        self.sorgu.gte.assert_called_once_with("first_seen", "2026-12-22T15:00:00+00:00")

    def test_sayi_gelmezse_sifir_sayilmaz(self):
        with self.assertRaises(RuntimeError):
            k.yeni_cihaz_sayisi(self._istemci(None), datetime.now(timezone.utc))


class IsAkisiTest(unittest.TestCase):
    def test_otopilot_denetimi_kosar(self):
        self.assertIn("python kullanim_denetimi.py", oku("otopilot.yml"))


if __name__ == "__main__":
    unittest.main()
