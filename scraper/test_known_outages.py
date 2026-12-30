"""Bilinen kaynak arızası mekanizmasının regresyon kilidi.

Bu testlerin varlık sebebi, mekanizmanın KÖTÜYE gidebileceği üç yol:
  1. Parser kırıklığını da susturmaya başlaması,
  2. Süresi dolduğu hâlde susturmaya devam etmesi,
  3. Kaynak geri döndükten sonra kaydın sessizce yerinde kalması.
Üçü de mekanizmayı, kaldırılan "tolere edilen botlar" listesine geri
çevirirdi. Aşağıdaki testler üçünü de kilitler.
"""

import contextlib
import io
import unittest
import unittest.mock
from datetime import date, datetime, timedelta, timezone

import config
import known_outages
import run_all_bots
from db_utils import finish_bot_run
from known_outages import (
    EXIT_SOURCE_GONE,
    KNOWN_OUTAGES,
    KnownOutage,
    active_outage_for_bot,
    active_outage_for_brand,
    outage_for_bot,
)
from models import SaveSummary


def _outage(**overrides) -> KnownOutage:
    # `review_by` bugüne GÖRELİ olmak zorunda: sabit tarih yazıldığında fikstür
    # o gün "süresi dolmuş" kayda dönüşür. 2026-10-31 yazılıydı; test 1 Kasım'da
    # kod değişmeden kırıldı ve CI yalnızca push'ta koştuğu için görünmedi.
    defaults = dict(
        bot="dummy_bot.py",
        brand="Dummy",
        url="https://example.invalid/prices",
        reason="test",
        since=date(2026, 9, 9),
        review_by=datetime.now(timezone.utc).date() + timedelta(days=30),
    )
    defaults.update(overrides)
    return KnownOutage(**defaults)


class ExitCodeContractTest(unittest.TestCase):
    """`source_gone`, 'parser kırık' ile 'kaynak yok'u AYIRMALI."""

    def test_source_gone_returns_its_own_exit_code(self):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = finish_bot_run(
                "dummy_bot.py",
                scraped=0,
                summary=SaveSummary(),
                targets_ok=0,
                targets_total=280,
                source_gone=True,
            )
        self.assertEqual(code, EXIT_SOURCE_GONE)
        self.assertNotEqual(EXIT_SOURCE_GONE, 1)
        self.assertIn("[KAYNAK-YOK]", buffer.getvalue())

    def test_source_gone_still_reports_honest_coverage(self):
        # Kapsama satırı düşerse "hiçbir hedef tazelenmedi" bilgisi kaybolur
        # ve arıza telemetride 0/0 olarak görünmez hâle gelir.
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            finish_bot_run(
                "dummy_bot.py",
                scraped=0,
                summary=SaveSummary(),
                targets_ok=0,
                targets_total=280,
                source_gone=True,
            )
        self.assertIn("targets_ok=0 targets_total=280", buffer.getvalue())

    def test_broken_parser_is_not_disguised_as_a_dead_source(self):
        """Kaynak ayakta ama 0 kayıt geldiyse çıkış kodu 1 KALMALI."""
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = finish_bot_run("dummy_bot.py", scraped=0, summary=SaveSummary())
        self.assertEqual(code, 1)


class ExpiryTest(unittest.TestCase):
    """Kayıt kalıcı bir göz bağına dönüşememeli."""

    def test_active_before_review_date(self):
        outage = _outage(review_by=date(2026, 10, 31))
        self.assertFalse(outage.is_expired(date(2026, 10, 30)))
        self.assertFalse(outage.is_expired(date(2026, 10, 31)))

    def test_expired_after_review_date(self):
        outage = _outage(review_by=date(2026, 10, 31))
        self.assertTrue(outage.is_expired(date(2026, 11, 1)))

    def test_expired_record_stops_suppressing(self):
        expired = _outage(bot="dummy_bot.py", review_by=date(2020, 1, 1))
        with unittest.mock.patch.object(known_outages, "KNOWN_OUTAGES", (expired,)):
            # Kayıt hâlâ BULUNUR (sağlık kontrolü sebebi yazabilsin diye)...
            self.assertIsNotNone(outage_for_bot("dummy_bot.py"))
            # ...ama artık susturma YETKİSİ yoktur.
            self.assertIsNone(active_outage_for_bot("dummy_bot.py"))
            self.assertIsNone(active_outage_for_brand("Dummy"))

    def test_describe_names_the_expiry(self):
        expired = _outage(review_by=date(2026, 10, 31))
        self.assertIn("GEÇTİ", expired.describe(date(2026, 11, 5)))
        self.assertIn("gün kaldı", expired.describe(date(2026, 10, 1)))


class OrchestratorOutcomeTest(unittest.TestCase):
    """EXIT_SOURCE_GONE yalnızca GEÇERLİ bir kayıt varsa hoş görülür."""

    def _run_once(self, returncode, outage):
        completed = unittest.mock.Mock(
            returncode=returncode,
            stdout="[RECORDS] scraped=0 stations=0 prices=0 targets_ok=0 targets_total=280\n",
            stderr="",
        )
        buffer = io.StringIO()
        with unittest.mock.patch.object(run_all_bots.subprocess, "run", return_value=completed), \
             unittest.mock.patch.object(run_all_bots, "active_outage_for_bot", return_value=outage), \
             unittest.mock.patch.object(run_all_bots, "record_bot_run") as record, \
             contextlib.redirect_stdout(buffer):
            outcome = run_all_bots._run_subprocess_once(
                "dummy_bot.py", 60, "prices"
            )
        return outcome, record, buffer.getvalue()

    def test_acknowledged_dead_source_is_skipped_not_failed(self):
        outcome, record, output = self._run_once(EXIT_SOURCE_GONE, _outage())
        self.assertEqual(outcome, run_all_bots.OUTCOME_OUTAGE)
        self.assertEqual(record.call_args.kwargs["status"], "skipped")
        # Tırmandırma kapalı: kalıcı `critical` alarm üretilmemeli.
        self.assertFalse(record.call_args.kwargs["escalate_failures"])
        self.assertIn("[BILINEN-ARIZA]", output)

    def test_unacknowledged_dead_source_is_a_hard_failure(self):
        """Kaydı olmayan (ya da süresi dolmuş) ölü kaynak HABERDİR."""
        outcome, record, output = self._run_once(EXIT_SOURCE_GONE, None)
        self.assertEqual(outcome, run_all_bots.OUTCOME_FAILED)
        self.assertEqual(record.call_args.kwargs["status"], "failed")
        self.assertIn("known_outages.py", output)

    def test_ordinary_failure_is_untouched_by_the_mechanism(self):
        outcome, record, _ = self._run_once(1, _outage())
        self.assertEqual(outcome, run_all_bots.OUTCOME_FAILED)
        self.assertEqual(record.call_args.kwargs["status"], "failed")
        self.assertTrue(record.call_args.kwargs.get("escalate_failures", True))

    def test_dead_source_is_not_retried(self):
        """404'ü ikinci kez sormanın tek kazandığı günlüğü ikiye katlamak."""
        calls = []

        def fake_once(*args, **kwargs):
            calls.append(args)
            return run_all_bots.OUTCOME_OUTAGE

        with unittest.mock.patch.object(run_all_bots, "_run_subprocess_once", fake_once), \
             unittest.mock.patch.object(run_all_bots, "active_outage_for_bot", return_value=_outage()), \
             unittest.mock.patch.object(run_all_bots, "create_system_alert"), \
             unittest.mock.patch.object(run_all_bots, "resolve_system_alerts"), \
             contextlib.redirect_stdout(io.StringIO()):
            outcome = run_all_bots.run_bot_with_retries("dummy_bot.py", mode="prices")
        self.assertEqual(outcome, run_all_bots.OUTCOME_OUTAGE)
        self.assertEqual(len(calls), 1)

    def test_outage_supersedes_the_old_critical_alerts(self):
        resolved, created = [], []
        with unittest.mock.patch.object(
            run_all_bots, "_run_subprocess_once", return_value=run_all_bots.OUTCOME_OUTAGE
        ), unittest.mock.patch.object(
            run_all_bots, "active_outage_for_bot", return_value=_outage()
        ), unittest.mock.patch.object(
            run_all_bots, "create_system_alert", side_effect=lambda **kw: created.append(kw)
        ), unittest.mock.patch.object(
            run_all_bots, "resolve_system_alerts", side_effect=lambda **kw: resolved.append(kw)
        ), contextlib.redirect_stdout(io.StringIO()):
            run_all_bots.run_bot_with_retries("dummy_bot.py", mode="prices")

        resolved_titles = {entry.get("title") for entry in resolved}
        self.assertIn("dummy_bot.py arka arkaya başarısız", resolved_titles)
        self.assertIn("dummy_bot.py failed", resolved_titles)
        self.assertEqual(len(created), 1)
        self.assertEqual(created[0]["severity"], "warning")

    def test_record_expiring_mid_run_fails_instead_of_crashing(self):
        """Koşu gece yarısını geçerse kayıt iki çağrı arasında süresini
        doldurabilir. Bir raporlama ayrıntısı uğruna orkestratör ölmemeli."""
        with unittest.mock.patch.object(
            run_all_bots, "_run_subprocess_once", return_value=run_all_bots.OUTCOME_OUTAGE
        ), unittest.mock.patch.object(
            run_all_bots, "active_outage_for_bot", return_value=None
        ), unittest.mock.patch.object(
            run_all_bots, "create_system_alert"
        ), unittest.mock.patch.object(
            run_all_bots, "resolve_system_alerts"
        ), contextlib.redirect_stdout(io.StringIO()):
            outcome = run_all_bots.run_bot_with_retries("dummy_bot.py", mode="prices")
        self.assertEqual(outcome, run_all_bots.OUTCOME_FAILED)

    def test_recovered_bot_closes_the_outage_alert(self):
        resolved = []
        with unittest.mock.patch.object(
            run_all_bots, "_run_subprocess_once", return_value=run_all_bots.OUTCOME_OK
        ), unittest.mock.patch.object(
            run_all_bots, "resolve_system_alerts", side_effect=lambda **kw: resolved.append(kw)
        ), contextlib.redirect_stdout(io.StringIO()):
            outcome = run_all_bots.run_bot_with_retries("dummy_bot.py", mode="prices")
        self.assertEqual(outcome, run_all_bots.OUTCOME_OK)
        self.assertIn(
            "dummy_bot.py kaynağı kapalı (bilinen arıza)",
            {entry.get("title") for entry in resolved},
        )


class HealthCheckSilenceTest(unittest.TestCase):
    """Sağlık kontrolünün sessiz-bot kararı."""

    def _levels(self, **kwargs):
        from backend_health_check import evaluate_bot_silence

        params = dict(
            yas=200.0,
            son_kosu=datetime(2026, 9, 9, tzinfo=timezone.utc),
            warn_hours=12,
            fail_hours=24,
            outage=None,
        )
        params.update(kwargs)
        rows = evaluate_bot_silence("dummy_bot.py", **params)
        return [level for level, _, _ in rows], rows

    def test_silent_bot_without_record_fails(self):
        levels, _ = self._levels()
        self.assertEqual(levels, ["fail"])

    def test_silent_bot_with_active_record_only_warns(self):
        levels, rows = self._levels(outage=_outage())
        self.assertEqual(levels, ["warn"])
        self.assertIn("gözden geçirme", rows[0][2])

    def test_silent_bot_with_expired_record_fails_again(self):
        levels, rows = self._levels(outage=_outage(review_by=date(2020, 1, 1)))
        self.assertEqual(levels, ["fail"])
        self.assertIn("GEÇTİ", rows[0][2])

    def test_recovered_bot_with_lingering_record_demands_cleanup(self):
        levels, rows = self._levels(
            yas=1.0, son_kosu=datetime(2026, 9, 10, tzinfo=timezone.utc), outage=_outage(since=date(2026, 9, 9))
        )
        self.assertIn("fail", levels)
        self.assertIn("kaydı SİL", rows[0][2])

    def test_success_before_the_outage_is_not_recovery(self):
        """Haftalık botun son başarısı arızadan önce ama hâlâ eşik içinde: kayıt bayat değil."""
        levels, _ = self._levels(
            yas=100.0, warn_hours=192, fail_hours=216,
            son_kosu=datetime(2026, 12, 20, 7, tzinfo=timezone.utc), outage=_outage(since=date(2026, 12, 24)),
        )
        self.assertEqual(levels, ["ok"])

    def test_healthy_bot_without_record_is_ok(self):
        levels, _ = self._levels(yas=1.0)
        self.assertEqual(levels, ["ok"])

    def test_record_never_suppresses_an_unrelated_bot(self):
        """Kayıt bot adına bağlı; başka bir botun sessizliği etkilenmemeli."""
        with unittest.mock.patch.object(known_outages, "KNOWN_OUTAGES", (_outage(),)):
            self.assertIsNotNone(active_outage_for_bot("dummy_bot.py"))
            self.assertIsNone(active_outage_for_bot("po_bot.py"))


class RegistryIntegrityTest(unittest.TestCase):
    """Kayıt defterinin kendisi tutarlı kalmalı."""

    def test_every_record_has_a_review_date_after_its_start(self):
        for outage in KNOWN_OUTAGES:
            with self.subTest(bot=outage.bot):
                self.assertGreater(outage.review_by, outage.since)
                self.assertTrue(outage.reason.strip())
                self.assertTrue(outage.url.startswith("http"))

    def test_recorded_bots_actually_exist_in_the_rotation(self):
        """Kaydı olan bot rotasyondan çıkarılırsa kayıt ölü koda dönüşür —
        ve "kaynak geri döndü mü?" yoklaması da sessizce durur."""
        rotation = set(run_all_bots.PRICE_BOTS) | set(run_all_bots.STATION_BOTS) | {"news_bot.py"}
        for outage in KNOWN_OUTAGES:
            with self.subTest(bot=outage.bot):
                self.assertIn(outage.bot, rotation)

    def test_default_fixture_is_never_expired(self):
        """Tarih bombası kilidi: varsayılan fikstür takvimle eskimemeli."""
        self.assertFalse(_outage().is_expired())


class RetiredBrandTest(unittest.TestCase):
    """BP kalıcı olarak çıkarıldı (10 Kas 2026, §G): PO'ya devroldu, sayfası 404."""

    def test_bp_is_not_in_rotation_or_brand_lists(self):
        import ops_report

        self.assertNotIn("bp_bot.py", run_all_bots.PRICE_BOTS)
        self.assertNotIn("BP", config.VALID_BRANDS)
        self.assertNotIn("BP", ops_report.BRANDS)
        self.assertNotIn("BP", ops_report.MIN_ACTIVE_STATIONS)
        self.assertNotIn("BP", ops_report.EXPECTED_FUELS)

    def test_every_price_bot_file_exists(self):
        """Rotasyondaki ad diske bağlı kalmalı; yoksa her koşu kırmızı olur."""
        for bot in run_all_bots.PRICE_BOTS + run_all_bots.STATION_BOTS:
            with self.subTest(bot=bot):
                self.assertTrue((run_all_bots.SCRAPER_DIR / bot).is_file())


class ShellRotationTest(unittest.TestCase):
    """Shell fiyatı EPDK'dan gelir: envanter de fiyat da rotasyonda, sağlık raporu fiyatı denetler."""

    def test_shell_rotation_matches_the_product_decision(self):
        import ops_report

        self.assertNotIn("shell_bot.py", run_all_bots.PRICE_BOTS)
        self.assertIn("epdk_bot.py", run_all_bots.PRICE_BOTS)
        self.assertIn("shell_station_bot.py", run_all_bots.STATION_BOTS)
        self.assertNotIn("Shell", ops_report.LOCATION_ONLY_BRANDS)
        self.assertEqual(ops_report.EXPECTED_FUELS["Shell"], ("Kursunsuz 95", "Motorin"))
        self.assertIn("Shell", ops_report.BRANDS)


class OpetRotationTest(unittest.TestCase):
    """Opet API'si GitHub'ı reddediyor: fiyat EPDK'dan, envanter yerel görevden."""

    def test_opet_fiyati_epdk_botundan_gelir(self):
        import epdk_bot
        import ops_report

        self.assertNotIn("opet_bot.py", run_all_bots.PRICE_BOTS)
        self.assertIn("Opet", epdk_bot.MARKALAR.values())
        self.assertEqual(ops_report.EXPECTED_FUELS["Opet"], ("Kursunsuz 95", "Motorin"))

    def _kosan_botlar(self, mod):
        with unittest.mock.patch("sys.argv", ["run_all_bots.py", "--mode", mod]), \
                unittest.mock.patch.object(run_all_bots, "_run_bot_group") as grup, \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(run_all_bots.main(), 0)
        return [bot for cagri in grup.call_args_list for bot in cagri.args[0]]

    def test_envanter_yalnizca_yerel_gorevde_kosar(self):
        sunucu = self._kosan_botlar("stations")
        self.assertNotIn("opet_station_bot.py", sunucu)
        self.assertEqual(len(sunucu), len(run_all_bots.STATION_BOTS) - 1)
        self.assertEqual(self._kosan_botlar("yerel"), ["opet_station_bot.py"])

    def test_envanter_sessizligi_izlenir(self):
        """Görev durursa susturacak kayıt yok; bot sağlık taramasının listesinde kalır."""
        self.assertIsNone(outage_for_bot("opet_station_bot.py"))
        self.assertLessEqual(set(run_all_bots.YEREL_BOTLAR), set(run_all_bots.STATION_BOTS))


class OpetEnvanterErisimiTest(unittest.TestCase):
    """403 "kaynak kapalı", başka her hata "bot kırık" sayılır."""

    def _kos(self, durum):
        import requests

        import opet_station_bot
        import station_inventory_common

        yanit = requests.Response()
        yanit.status_code = durum
        with unittest.mock.patch.object(opet_station_bot.HTTP, "post", return_value=yanit), \
                unittest.mock.patch.object(station_inventory_common, "save_station_inventory_to_supabase",
                                           return_value=SaveSummary()) as kaydet, \
                unittest.mock.patch.object(station_inventory_common, "supabase", None), \
                contextlib.redirect_stdout(io.StringIO()):
            return opet_station_bot.main(), kaydet.called

    def test_403_kaynak_kapali_doner_ve_yazma_denenmez(self):
        self.assertEqual(self._kos(403), (EXIT_SOURCE_GONE, False))

    def test_baska_hata_kirmizi_kalir(self):
        for durum in (401, 404, 500):
            with self.subTest(durum=durum):
                self.assertEqual(self._kos(durum)[0], 1)


class SupabaseKeyRoleTest(unittest.TestCase):
    """Sağlık kontrolü eski JWT ve yeni önekli anahtarları tanımalı."""

    def test_new_format_keys_map_to_roles(self):
        from backend_health_check import _jwt_role

        self.assertEqual(_jwt_role("sb_secret_abc"), "service_role")
        self.assertEqual(_jwt_role("sb_publishable_abc"), "anon")

    def test_garbage_key_has_no_role(self):
        from backend_health_check import _jwt_role

        self.assertIsNone(_jwt_role("rastgele-metin"))
        self.assertIsNone(_jwt_role(None))


class SonCalisanKosuTest(unittest.TestCase):
    """Sessizlik taraması 'degraded' koşuyu da botun çalıştığı sayar."""

    def test_degraded_da_sayilir_basarisiz_sayilmaz(self):
        import backend_health_check

        satirlar = [  # en yeni başta
            {"started_at": "2026-12-21T16:46:19+00:00", "status": "failed"},
            {"started_at": "2026-12-21T10:46:19+00:00", "status": "degraded"},
            {"started_at": "2026-12-21T04:46:19+00:00", "status": "success"},
        ]

        class Sorgu:
            """Yalnızca durum süzgecini uygulayan sahte PostgREST sorgusu."""

            def __init__(self):
                self.kalan = list(satirlar)

            def in_(self, alan, degerler):
                self.kalan = [r for r in self.kalan if r[alan] in degerler]
                return self

            def eq(self, alan, deger):
                if alan != "bot_name":
                    self.kalan = [r for r in self.kalan if r[alan] == deger]
                return self

            def select(self, *_):
                return self

            def order(self, *_, **__):
                return self

            def limit(self, n):
                self.kalan = self.kalan[:n]
                return self

            def execute(self):
                return unittest.mock.Mock(data=self.kalan)

        servis = unittest.mock.Mock()
        servis.table.side_effect = lambda _: Sorgu()
        son = backend_health_check.son_calisan_kosu(servis, "epdk_bot.py")
        self.assertEqual(son, datetime(2026, 12, 21, 10, 46, 19, tzinfo=timezone.utc))

if __name__ == "__main__":
    unittest.main()
