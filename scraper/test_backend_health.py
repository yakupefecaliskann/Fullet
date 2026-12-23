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
        with unittest.mock.patch.object(saglik, "_basarisiz", {}) as basarisiz, \
                contextlib.redirect_stdout(io.StringIO()):
            saglik._anon_yazma_denetimi(anon, servis)
        return basarisiz, silme

    def test_yetki_hatasi_engellendi_demektir(self):
        basarisiz, silme = self._denetle(APIError({"code": "42501", "message": "row-level security"}))
        self.assertEqual(basarisiz, {})
        silme.assert_not_called()

    def test_ag_hatasi_engellendi_sayilmaz(self):
        for hata in (TimeoutError("zaman aşımı"), APIError({"code": "23505", "message": "duplicate"})):
            with self.subTest(hata=hata):
                basarisiz, silme = self._denetle(hata)
                self.assertEqual(len(basarisiz), 1)
                self.assertIn("denetlenemedi", basarisiz["anon station write blocked"])
                silme.assert_called_once()  # satır eklenmiş, yanıt kaybolmuş olabilir

    def test_basarili_yazma_hatadir_ve_satir_silinir(self):
        basarisiz, silme = self._denetle(silinen=[{"id": 1}])
        self.assertIn("unexpectedly succeeded", basarisiz["anon station write blocked"])
        self.assertEqual(silme.call_args.args[0], "isim")
        self.assertTrue(silme.call_args.args[1].startswith("RLS_TEST_"))


class AlarmTest(unittest.TestCase):
    """Sağlık kontrolünün kırmızısı yalnızca Actions'ta kalmamalı."""

    def _calistir(self, denetle):
        yama = unittest.mock.patch.object
        with yama(saglik, "_denetle", denetle), yama(saglik, "create_system_alert") as ac, \
                yama(saglik, "resolve_system_alerts") as kapat, contextlib.redirect_stdout(io.StringIO()):
            return saglik.main(), ac, kapat

    def test_her_denetim_kendi_alarmini_acar(self):
        """Eski haber alarmı açıkken RLS açığı da Discord'a düşmeli."""
        def denetle():
            saglik._fail("news freshness", "50.0h old")
            saglik._fail("anon station write blocked", "anon insert unexpectedly succeeded")
            return True

        kod, ac, kapat = self._calistir(denetle)
        self.assertEqual(kod, 1)
        self.assertEqual({c.kwargs["title"]: c.kwargs["message"] for c in ac.call_args_list}, {
            "Sağlık kontrolü: news freshness": "50.0h old",
            "Sağlık kontrolü: anon station write blocked": "anon insert unexpectedly succeeded",
        })
        # Süren sorunun alarmı kapanıp yeniden açılsaydı her koşuda mesaj giderdi.
        self.assertEqual(set(kapat.call_args.kwargs["except_titles"]), {c.kwargs["title"] for c in ac.call_args_list})

    def test_yarida_kesilen_denetim_alarm_acar_ama_kapatmaz(self):
        kod, ac, kapat = self._calistir(unittest.mock.Mock(side_effect=ValueError("x")))
        self.assertEqual(kod, 1)
        self.assertIn("ValueError", ac.call_args.kwargs["message"])
        kapat.assert_not_called()

    def test_temiz_denetim_alarmlari_kapatir(self):
        kod, ac, kapat = self._calistir(lambda: True)
        self.assertEqual(kod, 0)
        ac.assert_not_called()
        kapat.assert_called_once_with(source=saglik.ALARM_KAYNAGI, except_titles={})

    def test_veritabani_erisilemezse_tek_alarm(self):
        istemci = unittest.mock.MagicMock()
        istemci.table.side_effect = TimeoutError("zaman aşımı")
        ortam = {"SUPABASE_URL": "https://x.supabase.co", "SUPABASE_SERVICE_ROLE_KEY": "sb_secret_x",
                 "SUPABASE_ANON_KEY": "sb_publishable_x"}
        with unittest.mock.patch.dict("os.environ", ortam), \
                unittest.mock.patch.object(saglik, "create_client", return_value=istemci):
            _, ac, kapat = self._calistir(saglik._denetle)
        self.assertEqual([c.kwargs["title"] for c in ac.call_args_list], ["Sağlık kontrolü: database unreachable"])
        kapat.assert_not_called()


if __name__ == "__main__":
    unittest.main()
