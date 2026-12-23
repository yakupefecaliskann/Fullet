import contextlib
import io
import unittest
import unittest.mock

from postgrest.exceptions import APIError

import backend_health_check as saglik


class AnonYazmaDenetimiTest(unittest.TestCase):
    """Yalnızca yetki hatası "yazma engellendi" demektir."""

    def _denetle(self, hata=None, silinen=()):
        anon, servis = unittest.mock.MagicMock(), unittest.mock.MagicMock()
        anon.table.return_value.insert.return_value.execute.side_effect = hata
        silme = servis.table.return_value.delete.return_value.eq
        silme.return_value.execute.return_value.data = list(silinen)
        with unittest.mock.patch.object(saglik, "_basarisiz", []) as basarisiz, \
                contextlib.redirect_stdout(io.StringIO()):
            saglik._anon_yazma_denetimi(anon, servis)
        return basarisiz, silme

    def test_yetki_hatasi_engellendi_demektir(self):
        basarisiz, silme = self._denetle(APIError({"code": "42501", "message": "row-level security"}))
        self.assertEqual(basarisiz, [])
        silme.assert_not_called()

    def test_ag_hatasi_engellendi_sayilmaz(self):
        for hata in (TimeoutError("zaman aşımı"), APIError({"code": "23505", "message": "duplicate"})):
            with self.subTest(hata=hata):
                basarisiz, silme = self._denetle(hata)
                self.assertEqual(len(basarisiz), 1)
                self.assertIn("denetlenemedi", basarisiz[0])
                silme.assert_called_once()  # satır eklenmiş, yanıt kaybolmuş olabilir

    def test_basarili_yazma_hatadir_ve_satir_silinir(self):
        basarisiz, silme = self._denetle(silinen=[{"id": 1}])
        self.assertIn("unexpectedly succeeded", basarisiz[0])
        self.assertEqual(silme.call_args.args[0], "isim")
        self.assertTrue(silme.call_args.args[1].startswith("RLS_TEST_"))


class AlarmTest(unittest.TestCase):
    """Sağlık kontrolünün kırmızısı yalnızca Actions'ta kalmamalı."""

    def _calistir(self, denetle):
        yama = unittest.mock.patch.object
        with yama(saglik, "_denetle", denetle), yama(saglik, "create_system_alert") as ac, \
                yama(saglik, "resolve_system_alerts") as kapat, contextlib.redirect_stdout(io.StringIO()):
            return saglik.main(), ac, kapat

    def test_basarisiz_denetim_alarm_acar(self):
        def denetle():
            saglik._fail("news freshness", "50.0h old")
            saglik._fail("bot silence epdk_bot.py")

        kod, ac, kapat = self._calistir(denetle)
        self.assertEqual(kod, 1)
        self.assertEqual(ac.call_args.kwargs["message"], "news freshness: 50.0h old\nbot silence epdk_bot.py")
        kapat.assert_not_called()

    def test_yarida_kesilen_denetim_de_alarm_acar(self):
        kod, ac, _ = self._calistir(unittest.mock.Mock(side_effect=ValueError("x")))
        self.assertEqual(kod, 1)
        self.assertIn("ValueError", ac.call_args.kwargs["message"])

    def test_temiz_denetim_alarmi_kapatir(self):
        kod, ac, kapat = self._calistir(lambda: None)
        self.assertEqual(kod, 0)
        ac.assert_not_called()
        kapat.assert_called_once_with(source=saglik.ALARM_KAYNAGI)


if __name__ == "__main__":
    unittest.main()
