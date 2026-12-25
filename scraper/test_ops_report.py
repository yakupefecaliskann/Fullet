"""ops_report tazelik muhasebesi testleri.

Bu dosyanın var oluş sebebi somut bir üretim arızası: S0-4 refaktörü
`son_guncelleme` ("fiyat en son NE ZAMAN DEĞİŞTİ") ile `son_dogrulama`
("fiyatı en son NE ZAMAN DOĞRULADIK") ayrımını getirdi ve tazeliğin
`son_dogrulama`'ya bakması gerektiğini freshness.py'de yazdı. Refaktör
admin paneline ve SQL'e uygulandı ama ops_report.py atlandı.

Sonuç: zam gelmeyen her 48 saatte ops_report "stale price data" deyip 1
döndürdü, otopilot workflow'u kırmızıya döndü ve 18-31 Ağustos 2026 arası
onlarca sahte alarm üretti — botlar kusursuz çalışırken.

Testler bu yüzden ÜÇ şeyi birden kilitler:
  1) doğrulama izi tazeyse alarm YOK           (yanlış pozitif dönmesin)
  2) doğrulama izi de bayatsa alarm VAR        (alarm sessizce kapanmasın)
  3) sorgu son_dogrulama kolonunu gerçekten İSTER
Üçü olmadan aynı hata tekrar sızabilir: (1) ve (2) olmadan mantık,
(3) olmadan da kolon sessizce None gelip (1)'i fallback'e düşürürdü.
"""

from __future__ import annotations

import re
import unittest
import unittest.mock
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import known_outages
import models
import ops_report

MIGRATIONS = Path(__file__).resolve().parents[1] / "supabase" / "migrations"

VERIFIED_SOURCE = "api.opet.com.tr/api/fuelprices/allprices"
# MIN_ACTIVE_STATIONS ve EXPECTED_FUELS bu markayı tanımıyor: istasyon tabanı
# .get(brand, 1) ile 1'e düşer, yakıt kapsamı hiç denetlenmez. Böylece
# testler yalnızca denedikleri kurala bakar; kapsam testleri markayı
# EXPECTED_FUELS'e kendileri ekler.
TEST_BRAND = "TestBrand"


def _iso(*, hours_ago: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=hours_ago)).isoformat()


def _station(*, visibility: str = "visible", station_id: str = "st_1") -> dict:
    return {
        "id": station_id,
        "marka": TEST_BRAND,
        "il": "ISTANBUL",
        "aktif": True,
        "veri_kaynagi": VERIFIED_SOURCE,
        "guncellenme_tarihi": _iso(hours_ago=1),
        "visibility_status": visibility,
    }


def _price(*, changed_hours_ago: float, verified_hours_ago: float | None) -> dict:
    return {
        "istasyon_id": "st_1",
        "yakit_tipi": "Motorin",
        "fiyat": 52.5,
        "son_guncelleme": _iso(hours_ago=changed_hours_ago),
        "son_dogrulama": (
            None if verified_hours_ago is None else _iso(hours_ago=verified_hours_ago)
        ),
    }


class OpsReportFreshnessTest(unittest.TestCase):
    def _run_main(self, prices: list[dict], stations: list[dict] | None = None):
        """main()'i tek markalı sahte veriyle koşturur, (kod, alarmlar) döner."""
        alerts: list[dict] = []
        with unittest.mock.patch.object(ops_report, "supabase", unittest.mock.MagicMock()), \
             unittest.mock.patch.object(ops_report, "BRANDS", [TEST_BRAND]), \
             unittest.mock.patch.object(
                 ops_report, "_select_brand_stations",
                 return_value=stations if stations is not None else [_station()]), \
             unittest.mock.patch.object(
                 ops_report, "_select_prices", return_value=prices), \
             unittest.mock.patch.object(ops_report, "resolve_system_alerts"), \
             unittest.mock.patch.object(
                 ops_report, "create_system_alert",
                 side_effect=lambda **kw: alerts.append(kw)):
            code = ops_report.main()
        return code, alerts

    def test_location_only_brand_skips_price_checks(self):
        """Fiyatı kasıtlı olarak olmayan marka tazelikten kırmızı üretmemeli."""
        with unittest.mock.patch.object(ops_report, "LOCATION_ONLY_BRANDS", {TEST_BRAND}):
            stale_code, stale_alerts = self._run_main(
                [_price(changed_hours_ago=2000, verified_hours_ago=2000)]
            )
            empty_code, empty_alerts = self._run_main([])

        self.assertEqual((stale_code, stale_alerts), (0, []))
        self.assertEqual((empty_code, empty_alerts), (0, []))

    def test_location_only_brand_still_reports_blackout(self):
        """İstisna yalnızca fiyatı kapsar; görünmeyen marka yine alarm üretir."""
        with unittest.mock.patch.object(ops_report, "LOCATION_ONLY_BRANDS", {TEST_BRAND}):
            code, alerts = self._run_main([], stations=[_station(visibility="hidden")])

        self.assertEqual(code, 1)
        self.assertEqual(len(alerts), 1)

    def test_recently_verified_price_is_not_stale(self):
        """Fiyat 5 gündür DEĞİŞMEDİ ama 1 saat önce DOĞRULANDI -> temiz.

        Üretimdeki asıl arıza buydu: Opet/PO/BP/TP bu durumdayken
        "stale price data" alarmı üretiliyordu.
        """
        code, alerts = self._run_main(
            [_price(changed_hours_ago=120, verified_hours_ago=1)]
        )

        self.assertEqual(code, 0, f"temiz rapor beklendi, alarmlar: {alerts}")
        self.assertEqual(alerts, [])

    def test_unverified_price_is_still_reported_stale(self):
        """Doğrulama izi de 5 günlükse alarm KORUNUR.

        Bu test olmadan 'düzeltme' alarmı tamamen kapatmak olurdu.
        """
        code, alerts = self._run_main(
            [_price(changed_hours_ago=120, verified_hours_ago=120)]
        )

        self.assertEqual(code, 1)
        self.assertTrue(
            any("stale price data" in a["message"] for a in alerts),
            f"bayatlık alarmı beklendi, gelen: {alerts}",
        )

    def test_missing_verification_falls_back_to_change_timestamp(self):
        """son_dogrulama boşsa (eski kayıt) son_guncelleme'ye düşülür."""
        code, alerts = self._run_main(
            [_price(changed_hours_ago=1, verified_hours_ago=None)]
        )

        self.assertEqual(code, 0, f"temiz rapor beklendi, alarmlar: {alerts}")
        self.assertEqual(alerts, [])

    def test_known_outage_brand_warns_without_blocking(self):
        """Kaynağı ölmüş markanın bayatlığı RAPORLANIR ama tek başına kırmızı
        yapmaz — rapor her 6 saatte bir kırmızı dönerse kırmızı anlamını
        yitirir ve bir sonraki GERÇEK arıza görünmez olur."""
        outage = known_outages.KnownOutage(
            bot="dummy_bot.py", brand=TEST_BRAND,
            url="https://example.invalid/prices", reason="kaynak emekliye ayrıldı",
            since=date(2026, 9, 9), review_by=date(2026, 10, 31),
        )
        with unittest.mock.patch.object(
            ops_report, "active_outage_for_brand",
            side_effect=lambda brand, today=None: outage if brand == TEST_BRAND else None,
        ):
            code, alerts = self._run_main(
                [_price(changed_hours_ago=120, verified_hours_ago=120)]
            )

        self.assertEqual(code, 0, f"bloklamaması beklendi, alarmlar: {alerts}")
        # Susturulmadı: alarm hâlâ açılıyor, sadece çıkış kodunu belirlemiyor.
        self.assertTrue(any("stale price data" in a["message"] for a in alerts))
        self.assertTrue(any(a["metadata"].get("known_outage") for a in alerts))

    def test_expired_outage_blocks_again(self):
        """Gözden geçirme tarihi geçmiş kayıt ayrıcalığını KAYBEDER."""
        with unittest.mock.patch.object(
            ops_report, "active_outage_for_brand", return_value=None
        ):
            code, alerts = self._run_main(
                [_price(changed_hours_ago=120, verified_hours_ago=120)]
            )
        self.assertEqual(code, 1)

    def test_unrelated_brand_failure_still_blocks_alongside_an_outage(self):
        """Bilinen arıza, BAŞKA bir markanın gerçek arızasını yutmamalı —
        mekanizmanın tek gerçek riski budur."""
        outage = known_outages.KnownOutage(
            bot="dummy_bot.py", brand="DeadBrand",
            url="https://example.invalid/prices", reason="kaynak emekliye ayrıldı",
            since=date(2026, 9, 9), review_by=date(2026, 10, 31),
        )
        alerts: list[dict] = []
        with unittest.mock.patch.object(ops_report, "supabase", unittest.mock.MagicMock()), \
             unittest.mock.patch.object(ops_report, "BRANDS", ["DeadBrand", TEST_BRAND]), \
             unittest.mock.patch.object(
                 ops_report, "_select_brand_stations", return_value=[_station()]), \
             unittest.mock.patch.object(
                 ops_report, "_select_prices",
                 return_value=[_price(changed_hours_ago=120, verified_hours_ago=120)]), \
             unittest.mock.patch.object(ops_report, "resolve_system_alerts"), \
             unittest.mock.patch.object(
                 ops_report, "active_outage_for_brand",
                 side_effect=lambda brand, today=None: outage if brand == "DeadBrand" else None), \
             unittest.mock.patch.object(
                 ops_report, "create_system_alert",
                 side_effect=lambda **kw: alerts.append(kw)):
            code = ops_report.main()

        self.assertEqual(code, 1, "sağlıklı markanın bayatlığı hâlâ bloklamalı")

    def test_price_query_requests_verification_column(self):
        """_select_prices son_dogrulama kolonunu gerçekten istemeli.

        Kolon sorgudan düşerse her satırda None gelir, mantık sessizce
        son_guncelleme fallback'ine düşer ve arıza aynen geri gelir.
        """
        fake = unittest.mock.MagicMock()
        fake.table.return_value.select.return_value.in_.return_value \
            .execute.return_value.data = []

        with unittest.mock.patch.object(ops_report, "supabase", fake):
            ops_report._select_prices(["st_1"])

        selected = fake.table.return_value.select.call_args[0][0]
        self.assertIn("son_dogrulama", selected)


class OpsReportVisibilityTest(unittest.TestCase):
    """§D-7: rapor KULLANICI gerçeğini mi söylüyor, veritabanı gerçeğini mi.

    Üretimdeki arıza: rapor yalnızca `aktif=true` sayıyordu. Shell kaynağı
    9 Eylül'de ölünce cron 1309 istasyonu `hidden` yaptı, ama rapor 33 gün
    boyunca "Total active stations: 6992" yazdı. Ürünün beşte biri
    karanlıktayken tek özet sayı sakin görünüyordu — kör noktanın bedeli
    bu sessizlikti.
    """

    _run_main = OpsReportFreshnessTest._run_main

    def _fresh_price(self) -> dict:
        return _price(changed_hours_ago=1, verified_hours_ago=1)

    def test_tam_karartma_uyari_uretir(self):
        """Marka aktif ama TEK bir istasyonu görünmüyorsa alarm şart."""
        code, alerts = self._run_main(
            [self._fresh_price()],
            stations=[_station(visibility="hidden")],
        )

        self.assertEqual(code, 1, "tam karartma bloklamalı")
        self.assertTrue(
            any("no user-visible stations" in a["message"] for a in alerts),
            f"karartma alarmı beklendi, gelen: {alerts}",
        )

    def test_kismi_karartma_uyari_URETMEZ(self):
        """Tek tek istasyonların gizlenmesi olağan dalgalanma.

        Her koşuda uyarı basmak S0-4'teki sahte "stale" gürültüsünü yeniden
        kurardı: sinyal anlamını yitirir ve sıradaki GERÇEK arıza görünmez olur.
        Kısmi fark "Shown" sütununda ve toplam satırında zaten görünüyor.
        """
        code, alerts = self._run_main(
            [self._fresh_price()],
            stations=[
                _station(visibility="visible", station_id="st_1"),
                _station(visibility="hidden", station_id="st_2"),
            ],
        )

        self.assertEqual(code, 0, f"kısmi karartma bloklamamalı, alarmlar: {alerts}")
        self.assertEqual(alerts, [])

    def test_low_priority_kullaniciya_GORUNUR_sayilir(self):
        """RLS `low_priority`'yi anon'a açıyor; rapor da öyle saymalı.

        Allowlist'in RLS'ten sapması, kör noktayı ters yönden geri getirirdi.
        """
        code, alerts = self._run_main(
            [self._fresh_price()],
            stations=[_station(visibility="low_priority")],
        )

        self.assertEqual(code, 0, f"low_priority görünür sayılmalı, alarmlar: {alerts}")
        self.assertEqual(alerts, [])

    def test_karartma_bilinen_arizayla_bloklamaz(self):
        """Shell'in bugünkü hâli: karartma RAPORLANIR ama kırmızı yapmaz.

        Kayıt 31 Ekim'de dolduğunda ayrıcalık kendiliğinden biter ve marka
        yeniden bloklayıcı olur — aşağıdaki test onu kilitliyor.
        """
        outage = known_outages.KnownOutage(
            bot="dummy_bot.py", brand=TEST_BRAND,
            url="https://example.invalid/prices", reason="kaynak emekliye ayrıldı",
            since=date(2026, 9, 9), review_by=date(2026, 10, 31),
        )
        with unittest.mock.patch.object(
            ops_report, "active_outage_for_brand",
            side_effect=lambda brand, today=None: outage if brand == TEST_BRAND else None,
        ):
            code, alerts = self._run_main(
                [self._fresh_price()],
                stations=[_station(visibility="hidden")],
            )

        self.assertEqual(code, 0, f"bloklamaması beklendi, alarmlar: {alerts}")
        # Susturulmadı: alarm açılıyor, sadece çıkış kodunu belirlemiyor.
        self.assertTrue(any("no user-visible stations" in a["message"] for a in alerts))
        self.assertTrue(any(a["metadata"].get("known_outage") for a in alerts))

    def test_suresi_dolmus_kayit_karartmayi_yeniden_bloklar(self):
        with unittest.mock.patch.object(
            ops_report, "active_outage_for_brand", return_value=None
        ):
            code, _ = self._run_main(
                [self._fresh_price()],
                stations=[_station(visibility="hidden")],
            )
        self.assertEqual(code, 1)

    def test_istasyon_sorgusu_visibility_status_kolonunu_ISTER(self):
        """Kolon sorgudan düşerse her satır None gelir, allowlist hiçbir
        satırı tutmaz ve rapor TÜM markaları karanlık sanır. Sorgunun kolonu
        gerçekten istediğini kilitlemek, mantığı kilitlemek kadar önemli."""
        fake = unittest.mock.MagicMock()
        fake.table.return_value.select.return_value.eq.return_value \
            .order.return_value.range.return_value.execute.return_value.data = []

        with unittest.mock.patch.object(ops_report, "supabase", fake):
            ops_report._select_brand_stations(TEST_BRAND)

        selected = fake.table.return_value.select.call_args[0][0]
        self.assertIn("visibility_status", selected)

    def test_gorunur_durumlar_harita_sorgusuyla_ayni(self):
        """Haritayı besleyen RPC'ler migration'da hangi durumları gösteriyorsa rapor onları sayar."""
        listeler = [
            set(re.findall(r"'(\w+)'", liste))
            for sql in (dosya.read_text(encoding="utf-8") for dosya in MIGRATIONS.glob("*.sql"))
            if re.search(r"FUNCTION\s+(public\.)?get_nearby_stations", sql)
            for liste in re.findall(r"visibility_status IN \(([^)]*)\)", sql)
        ]
        self.assertGreaterEqual(len(listeler), 2)  # get_nearby_stations ve _v2
        for liste in listeler:
            self.assertEqual(liste, models.USER_VISIBLE_STATUSES)


def _shown_price(station_id: str, fuel: str, status: str | None = "fresh") -> dict:
    return {
        "istasyon_id": station_id,
        "yakit_tipi": fuel,
        "fiyat": 50.0,
        "son_guncelleme": _iso(hours_ago=1),
        "son_dogrulama": _iso(hours_ago=1),
        "price_status": status,
    }


class OpsReportFuelCoverageTest(unittest.TestCase):
    """B3: rapor, beklenen yakıtın kullanıcıya GÖSTERİLİP gösterilmediğine bakar.

    Üretimdeki arıza: 12-20 Aralık 2026'da PO'nun 2.586 LPG fiyatının tamamı
    `unknown`daydı, yani uygulamada hiçbir PO istasyonunda LPG fiyatı yoktu.
    Rapor satırları durumuna bakmadan saydığı için her koşuda "temiz" dedi.
    """

    _run_main = OpsReportFreshnessTest._run_main

    def _stations(self, count: int) -> list[dict]:
        return [_station(station_id=f"st_{i}") for i in range(count)]

    def _run(self, prices: list[dict], station_count: int = 10):
        with unittest.mock.patch.dict(
            ops_report.EXPECTED_FUELS, {TEST_BRAND: ("Motorin", "LPG")}
        ):
            return self._run_main(prices, stations=self._stations(station_count))

    def _prices(self, fuel: str, count: int, status: str | None = "fresh") -> list[dict]:
        return [_shown_price(f"st_{i}", fuel, status) for i in range(count)]

    def test_tamami_unknown_olan_yakit_alarm_uretir(self):
        """PO LPG vakası: satırlar duruyor ama hiçbiri gösterilmiyor."""
        code, alerts = self._run(
            self._prices("Motorin", 10) + self._prices("LPG", 10, status="unknown")
        )

        self.assertEqual(code, 1)
        self.assertEqual(len(alerts), 1)
        self.assertIn("LPG price shown on too few stations (0/10", alerts[0]["message"])

    def test_tam_kapsam_temizdir(self):
        code, alerts = self._run(self._prices("Motorin", 10) + self._prices("LPG", 10))

        self.assertEqual((code, alerts), (0, []))

    def test_stale_gosterilir_sayilir(self):
        """Uygulama bayat fiyatı uyarıyla gösteriyor; kapsamdan düşmemeli."""
        code, alerts = self._run(
            self._prices("Motorin", 10, status="stale") + self._prices("LPG", 10)
        )

        self.assertEqual((code, alerts), (0, []))

    def test_esik_siniri(self):
        """%90 tam sınırda geçer, bir istasyon eksik kalırsa uyarır."""
        motorin = self._prices("Motorin", 100)
        at_threshold, _ = self._run(motorin + self._prices("LPG", 90), station_count=100)
        below, alerts = self._run(motorin + self._prices("LPG", 89), station_count=100)

        self.assertEqual(at_threshold, 0)
        self.assertEqual(below, 1)
        self.assertIn("(89/100, 89.0% < 90%)", alerts[0]["message"])

    def test_ayni_istasyonun_tekrar_satiri_kapsami_sisirmez(self):
        """Kapsam satır değil istasyon sayar: tek istasyonun 10 kopyası %10'dur."""
        duplicates = [_shown_price("st_0", "LPG") for _ in range(10)]
        code, alerts = self._run(self._prices("Motorin", 10) + duplicates)

        self.assertEqual(code, 1)
        self.assertIn("(1/10", alerts[0]["message"])

    def test_beklenmeyen_yakitin_yoklugu_ariza_degildir(self):
        """Kaynağı LPG vermeyen markanın LPG'sizliği uyarı üretmemeli."""
        with unittest.mock.patch.dict(ops_report.EXPECTED_FUELS, {TEST_BRAND: ("Motorin",)}):
            code, alerts = self._run_main(
                self._prices("Motorin", 10), stations=self._stations(10)
            )

        self.assertEqual((code, alerts), (0, []))

    def test_fiyat_sorgusu_price_status_kolonunu_ISTER(self):
        """Kolon sorgudan düşerse her satır gösterilmiyor sayılır ve rapor
        bütün markalar için sahte kapsam alarmı üretir."""
        fake = unittest.mock.MagicMock()
        fake.table.return_value.select.return_value.in_.return_value \
            .execute.return_value.data = []

        with unittest.mock.patch.object(ops_report, "supabase", fake):
            ops_report._select_prices(["st_1"])

        selected = fake.table.return_value.select.call_args[0][0]
        self.assertIn("price_status", selected)

    def test_fiyatli_her_marka_beklenen_yakit_tanimlar(self):
        """Yeni bir fiyat markası eklenip burası unutulursa kapsamı hiç
        denetlenmez; bu test o sessiz boşluğu kapatır."""
        priced = set(ops_report.BRANDS) - set(ops_report.LOCATION_ONLY_BRANDS)
        self.assertEqual(set(ops_report.EXPECTED_FUELS), priced)

    def test_beklenen_yakit_adlari_kanonik(self):
        """Yazım hatası ("Kurşunsuz 95") kapsamı her koşuda %0 gösterirdi."""
        import config

        for brand, fuels in ops_report.EXPECTED_FUELS.items():
            with self.subTest(brand=brand):
                self.assertTrue(set(fuels) <= set(config.CANONICAL_FUELS), fuels)

    def test_gosterilen_durumlar_uygulamayla_ayni(self):
        """Uygulama yalnızca `unknown`u gizler (FuelPrice.isUnknown)."""
        self.assertEqual(models.SHOWN_PRICE_STATUSES, frozenset({"fresh", "stale"}))

    def test_durumu_bos_satir_uygulama_gibi_gosterilir_sayilir(self):
        """Uygulama boş durumu `fresh` okur; rapor onu kayıp saymamalı."""
        code, alerts = self._run(
            self._prices("Motorin", 10, status=None) + self._prices("LPG", 10)
        )

        self.assertEqual((code, alerts), (0, []))


class OpsReportPriceLevelTest(unittest.TestCase):
    """Kaynak yanıt verip eski fiyatı döndürürse satırlar "fresh" kalır; seviye bunu yakalar."""

    PIYASA = {"Aytemiz": 77.3, "Opet": 77.3, "PO": 77.4, "Shell": 77.4, "Total": 77.3}

    def _kopuk(self, **degisen):
        return [(w.brand, w.blocks) for w in
                ops_report._seviye_uyarilari({"Kursunsuz 95": {**self.PIYASA, **degisen}})]

    def test_ayni_seviyede_uyari_yok(self):
        self.assertEqual(self._kopuk(), [])

    def test_zammi_almayan_marka_uyarilir_ama_raporu_durdurmaz(self):
        self.assertEqual(self._kopuk(Shell=75.1), [("Shell", False)])

    def test_ayni_kaynaktan_iki_marka_birlikte_donarsa_ikisi_de_uyarilir(self):
        self.assertEqual(self._kopuk(Shell=75.1, Opet=75.0), [("Opet", False), ("Shell", False)])

    def test_zammi_markalarin_yarisi_aldiysa_uyari_yok(self):
        self.assertEqual(self._kopuk(TP=75.0, Shell=75.1, Opet=75.0), [])

    def test_az_markali_yakit_kiyaslanmaz(self):
        self.assertEqual(ops_report._seviye_uyarilari({"LPG": {"PO": 46.5, "Total": 69.6}}), [])

    def test_kopuk_fiyat_alarm_acar_rapor_yesil_biter(self):
        seviye = ops_report.ReportWarning(TEST_BRAND, "Motorin piyasadan kopuk", "x", blocks=False)
        with unittest.mock.patch.object(ops_report, "_seviye_uyarilari", return_value=[seviye]):
            code, alerts = OpsReportFreshnessTest._run_main(self, [_shown_price("st_1", "Motorin")])
        self.assertEqual((code, [a["title"] for a in alerts]), (0, [seviye.title]))


class LocationOnlyBrandsSyncTest(unittest.TestCase):
    """Durum uygulaması `ops_report` ile aynı "yalnızca konum" listesini taşımalı.

    24 Kasım 2026 denetimi: istisna 10 Kasım'da yalnızca ops_report'a
    eklenmişti; panel Shell'in 74 günlük fiyatı yüzünden kalıcı "Kontrol
    gerekli" gösteriyordu. İki liste ayrışırsa ilk CI koşusunda kırılır.
    Panel tarafında aynı kontrolü admin_panel/test/uyum.test.js de yapar; bu
    test Python tarafında değişiklik yapan kişiyi aynı koşuda uyarır.
    """

    def test_admin_panel_listesi_ops_report_ile_ayni(self):
        import re
        from pathlib import Path

        ozet = (Path(__file__).resolve().parents[1] / "admin_panel" / "src" / "ozet.js")
        text = ozet.read_text(encoding="utf-8")
        match = re.search(r"KONUM_MARKALARI = new Set\(\[([^\]]*)\]\)", text)
        self.assertIsNotNone(match, "ozet.js içinde KONUM_MARKALARI bulunamadı")
        panel = set(re.findall(r"'([^']+)'", match.group(1)))
        self.assertEqual(panel, set(ops_report.LOCATION_ONLY_BRANDS))


class AlarmKimligiTest(unittest.TestCase):
    """Alarm marka VE türle tanınır; Discord yalnızca yeni açılan alarmı bildirir."""

    def _kos(self, prices, stations):
        acilan, kapatma = [], []
        yama = unittest.mock.patch.object
        with yama(ops_report, "supabase", unittest.mock.MagicMock()), \
             yama(ops_report, "BRANDS", [TEST_BRAND]), \
             yama(ops_report, "_select_brand_stations", return_value=stations), \
             yama(ops_report, "_select_prices", return_value=prices), \
             yama(ops_report, "resolve_system_alerts", side_effect=lambda **kw: kapatma.append(kw)), \
             yama(ops_report, "create_system_alert", side_effect=lambda **kw: acilan.append(kw["title"])):
            ops_report.main()
        return acilan, kapatma

    def test_ikinci_sorun_kendi_alarmini_acar(self):
        """Bayat fiyat alarmı açıkken bütün istasyonlar gizlenirse bu da bildirilmeli."""
        bayat = [_price(changed_hours_ago=120, verified_hours_ago=120)]
        self.assertEqual(self._kos(bayat, [_station()])[0], [f"{TEST_BRAND}: fiyatlar bayat"])
        self.assertEqual(
            self._kos(bayat, [_station(visibility="hidden")])[0],
            [f"{TEST_BRAND}: hiçbir istasyon görünmüyor", f"{TEST_BRAND}: fiyatlar bayat"],
        )

    def test_suren_sorunun_alarmi_kapatilmaz(self):
        acilan, kapatma = self._kos([_price(changed_hours_ago=120, verified_hours_ago=120)], [_station()])
        self.assertEqual(kapatma, [{"source": "ops_report", "except_titles": acilan}])

    def test_temiz_rapor_hepsini_kapatir(self):
        _, kapatma = self._kos([_price(changed_hours_ago=1, verified_hours_ago=1)], [_station()])
        self.assertEqual(kapatma, [{"source": "ops_report", "except_titles": []}])

if __name__ == "__main__":
    unittest.main()
