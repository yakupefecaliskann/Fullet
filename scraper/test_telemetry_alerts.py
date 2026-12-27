"""Alarm bildirimi yalnızca alarm YENİ açıldığında gitmeli.

Açık bir alarm her koşuda yeniden `create_system_alert`'ten geçer. Her geçişte
bildirim atılsaydı kabul edilmiş Shell arızası Discord kanalını doldurur ve
kanal, gerçek bir arızanın görülemeyeceği bir gürültüye dönüşürdü.
"""

import contextlib
import io
import os
import unittest
import unittest.mock
from datetime import datetime, timezone

import requests

import telemetry


class _FakeQuery:
    def __init__(self, table):
        self.table = table
        self.action = "select"

    def select(self, *_args, **_kwargs):
        return self

    def eq(self, *_args, **_kwargs):
        return self

    def limit(self, *_args, **_kwargs):
        return self

    def insert(self, payload):
        self.action = "insert"
        self.table.inserted.append(payload)
        return self

    def update(self, payload):
        self.action = "update"
        self.table.updated.append(payload)
        return self

    def execute(self):
        if self.table.error:
            raise self.table.error
        data = self.table.existing if self.action == "select" else []
        return unittest.mock.Mock(data=data)


class _FakeClient:
    def __init__(self, existing=None, error=None):
        self.existing = existing or []
        self.error = error
        self.inserted = []
        self.updated = []

    def table(self, _name):
        return _FakeQuery(self)


class AlertNotificationTest(unittest.TestCase):
    def _create(self, client):
        with unittest.mock.patch.object(telemetry, "supabase", client), \
             unittest.mock.patch.object(telemetry, "_send_discord_webhook") as send, \
             contextlib.redirect_stdout(io.StringIO()):
            telemetry.create_system_alert(
                severity="critical", source="bot:x.py", title="x failed", message="m"
            )
        return send

    def test_new_alert_notifies_once(self):
        client = _FakeClient()
        send = self._create(client)
        self.assertEqual(len(client.inserted), 1)
        send.assert_called_once_with("x failed", "m", "critical")

    def test_already_open_alert_is_refreshed_silently(self):
        client = _FakeClient(existing=[{"id": 7}])
        send = self._create(client)
        self.assertEqual(len(client.updated), 1)
        send.assert_not_called()

    def test_database_failure_still_notifies(self):
        send = self._create(_FakeClient(error=RuntimeError("baglanti koptu")))
        send.assert_called_once()

    def test_no_client_still_notifies(self):
        send = self._create(None)
        send.assert_called_once()


class WebhookTest(unittest.TestCase):
    ADRES = "https://discord.test/api/webhooks/1/gizli-belirtec"

    def _gonder(self, **post):
        cikti = io.StringIO()
        with unittest.mock.patch.object(telemetry, "get_env", return_value=self.ADRES), \
             unittest.mock.patch.object(telemetry.requests, "post", **post), \
             unittest.mock.patch.object(telemetry, "WEBHOOK_BEKLEMESI_SN", 0), \
             contextlib.redirect_stdout(cikti):
            telemetry._send_discord_webhook("başlık", "mesaj", "error")
        return cikti.getvalue()

    def test_ag_hatasi_adresi_gunluge_yazmaz(self):
        """requests hatası adresi belirteciyle taşır; Actions günlüğü herkese açıktır."""
        cikti = self._gonder(side_effect=requests.ConnectionError(f"Max retries: {self.ADRES}"))
        self.assertIn("ConnectionError", cikti)
        self.assertNotIn("gizli-belirtec", cikti)

    def test_reddedilen_bildirim_gunluge_duser(self):
        cikti = self._gonder(return_value=unittest.mock.Mock(ok=False, status_code=404))
        self.assertIn("HTTP 404", cikti)
        self.assertEqual(self._gonder(return_value=unittest.mock.Mock(ok=True)), "")

    def test_kisa_hatadan_sonra_ikinci_deneme_gonderir(self):
        cikti = self._gonder(side_effect=[requests.Timeout(), unittest.mock.Mock(ok=True)])
        self.assertEqual(cikti.count("[WARN]"), 1)


class DbHatasiGorunurTest(unittest.TestCase):
    """Tablo adı geçen her hata "tablo yok" sayılıp yutuluyordu; RLS hatası da öyle."""

    HATA = RuntimeError('permission denied for table "system_alerts"')

    def test_alarm_ve_kapatma_hatasi_basilir(self):
        cikti = io.StringIO()
        with unittest.mock.patch.object(telemetry, "supabase", _FakeClient(error=self.HATA)), \
             unittest.mock.patch.object(telemetry, "_send_discord_webhook") as send, \
             contextlib.redirect_stdout(cikti):
            telemetry.create_system_alert(severity="error", source="s", title="t", message="m")
            telemetry.resolve_system_alerts(source="s")
        send.assert_called_once()
        self.assertEqual(cikti.getvalue().count("[WARN]"), 2)


class KuruKosuTest(unittest.TestCase):
    def test_kuru_kosu_alarm_acmaz_kapatmaz_kosu_yazmaz(self):
        client = unittest.mock.MagicMock()
        an = datetime.now(timezone.utc)
        with unittest.mock.patch.object(telemetry, "supabase", client), \
             unittest.mock.patch.dict(os.environ, {"FULLET_DRY_RUN": "1"}), \
             unittest.mock.patch.object(telemetry, "_send_discord_webhook") as send, \
             contextlib.redirect_stdout(io.StringIO()):
            telemetry.create_system_alert(severity="error", source="s", title="t", message="m")
            telemetry.resolve_system_alerts(source="s")
            telemetry.record_bot_run(bot_name="x.py", mode="prices", status="success",
                                     started_at=an, finished_at=an)
        client.table.assert_not_called()
        send.assert_not_called()


class TopluKapatmaTest(unittest.TestCase):
    def test_suren_basliklar_acik_kalir(self):
        client = unittest.mock.MagicMock()
        sorgu = client.table.return_value.update.return_value
        for ad in ("eq", "neq", "in_"):
            getattr(sorgu, ad).return_value = sorgu
        with unittest.mock.patch.object(telemetry, "supabase", client):
            telemetry.resolve_system_alerts(source="ops_report", except_titles=["Opet: fiyatlar bayat"])
        sorgu.not_.in_.assert_called_once_with("title", ["Opet: fiyatlar bayat"])

if __name__ == "__main__":
    unittest.main()
