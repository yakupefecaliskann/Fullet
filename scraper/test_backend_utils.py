import os
import unittest
from unittest import mock

import db_utils


class BackendUtilsTest(unittest.TestCase):
    def test_parse_price_accepts_turkish_and_dot_decimal(self):
        self.assertEqual(db_utils.parse_price("65,68 TL"), 65.68)
        self.assertEqual(db_utils.parse_price("65.68"), 65.68)
        self.assertEqual(db_utils.parse_price("1.265,80"), None)
        self.assertIsNone(db_utils.parse_price("-"))

    def test_parse_coordinate_preserves_precision(self):
        self.assertEqual(db_utils.parse_coordinate("41.028617", latitude=True), 41.028617)
        self.assertEqual(db_utils.parse_coordinate("28,936964", latitude=False), 28.936964)
        self.assertIsNone(db_utils.parse_coordinate("370434200", latitude=True))

    def test_normalize_scraped_data_keeps_only_valid_items(self):
        data, skipped = db_utils.normalize_scraped_data([
            {
                "marka": "Opet",
                "istasyon_adi": "Opet Test Istasyonu",
                "il": "Istanbul / Anadolu",
                "ilce": "",
                "enlem": "41.01",
                "boylam": "29.01",
                "fiyatlar": {"Benzin": "63,50", "Motorin": "70.10", "LPG": "-"},
            },
            {"marka": "Opet", "il": "", "fiyatlar": {"Benzin": "63,50"}},
        ])

        self.assertEqual(skipped, 1)
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["il"], "ISTANBUL")
        self.assertEqual(data[0]["fiyatlar"]["Kursunsuz 95"], 63.50)
        self.assertEqual(data[0]["fiyatlar"]["Motorin"], 70.10)
        self.assertNotIn("LPG", data[0]["fiyatlar"])

    def test_normalize_scraped_data_accepts_official_regional_data(self):
        data, skipped = db_utils.normalize_scraped_data([
            {
                "marka": "Opet",
                "il": "Istanbul",
                "fiyatlar": {"Benzin": "63,50"},
                "veri_kaynagi": "api.opet.com.tr/api/fuelprices/allprices",
            },
        ])

        self.assertEqual(skipped, 0)
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["isim"], "")
        self.assertEqual(data[0]["veri_kapsami"], "regional_official")

    def test_normalize_scraped_data_keeps_istanbul_region(self):
        data, skipped = db_utils.normalize_scraped_data([
            {
                "marka": "Opet",
                "il": "İSTANBUL ANADOLU",
                "fiyatlar": {"Benzin": "64,32"},
                "veri_kaynagi": "api.opet.com.tr/api/fuelprices/allprices",
            },
            {
                "marka": "Petrol Ofisi",
                "il": "ISTANBUL (AVRUPA)",
                "fiyatlar": {"Motorin": "71,77"},
                "veri_kaynagi": "petrolofisi.com.tr/akaryakit-fiyatlari",
            },
        ])

        self.assertEqual(skipped, 0)
        self.assertEqual(data[0]["il"], "ISTANBUL")
        self.assertEqual(data[0]["ilce"], "ANADOLU")
        self.assertEqual(data[1]["il"], "ISTANBUL")
        self.assertEqual(data[1]["ilce"], "AVRUPA")
        self.assertTrue(db_utils._station_district_in_istanbul_region("Kadıköy", "ANADOLU"))
        self.assertTrue(db_utils._station_district_in_istanbul_region("Beşiktaş", "AVRUPA"))

    def test_normalize_scraped_data_accepts_total_and_tp_official_sources(self):
        data, skipped = db_utils.normalize_scraped_data([
            {
                "marka": "TotalEnergies",
                "il": "İÇEL",
                "ilce": "Silifke",
                "fiyatlar": {"Benzin": "64,20"},
                "veri_kaynagi": "apimobile.guzelenerji.com.tr/exapi/fuel_prices",
            },
            {
                "marka": "TP",
                "il": "K.MARAS",
                "ilce": "Merkez",
                "fiyatlar": {"Motorin": "73,10"},
                "veri_kaynagi": "www.tppd.com.tr/akaryakit-fiyatlari",
            },
        ])

        self.assertEqual(skipped, 0)
        self.assertEqual(data[0]["marka"], "TotalEnergies")
        self.assertEqual(data[0]["il"], "MERSIN")
        self.assertEqual(data[1]["marka"], "Türkiye Petrolleri")
        self.assertEqual(data[1]["il"], "KAHRAMANMARAS")

    def test_normalize_scraped_data_rejects_generated_station_names(self):
        data, skipped = db_utils.normalize_scraped_data([
            {
                "marka": "Shell",
                "istasyon_adi": "Shell Kadikoy (Fullet Verisi)",
                "il": "Istanbul",
                "enlem": "41.01",
                "boylam": "29.01",
                "fiyatlar": {"Benzin": "63,50"},
            },
        ])

        self.assertEqual(skipped, 1)
        self.assertEqual(data, [])

    def test_station_inventory_accepts_official_rows_without_prices(self):
        data, skipped = db_utils.normalize_station_inventory_data([
            {
                "marka": "Total",
                "istasyon_adi": "Total Test Istasyonu",
                "il": "Gaziantep",
                "ilce": "Sehitkamil",
                "enlem": "37.1423",
                "boylam": "37.39111",
                "veri_kaynagi": "apimobile.guzelenerji.com.tr/exapi/stations",
            },
            {
                "marka": "Shell",
                "istasyon_adi": "Shell Test",
                "il": "Istanbul",
                "enlem": "41.01",
                "boylam": "",
                "veri_kaynagi": "find.shell.com/tr/fuel",
            },
        ])

        self.assertEqual(skipped, 1)
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["marka"], "TotalEnergies")
        self.assertEqual(data[0]["il"], "GAZIANTEP")
        self.assertEqual(data[0]["ilce"], "SEHITKAMIL")

    def test_station_inventory_live_write_requires_explicit_allow_flag(self):
        old_dry = os.environ.get("FULLET_DRY_RUN")
        old_allow = os.environ.get("FULLET_ALLOW_DB_WRITE")
        os.environ["FULLET_DRY_RUN"] = "0"
        os.environ["FULLET_ALLOW_DB_WRITE"] = "0"
        try:
            summary = db_utils.save_station_inventory_to_supabase(
                [{
                    "marka": "Total",
                    "istasyon_adi": "Total Test Istasyonu",
                    "il": "Gaziantep",
                    "ilce": "Sehitkamil",
                    "enlem": "37.1423",
                    "boylam": "37.39111",
                    "veri_kaynagi": "apimobile.guzelenerji.com.tr/exapi/stations",
                }],
                default_brand="TotalEnergies",
            )
            self.assertEqual(summary.stations_touched, 0)
            self.assertEqual(summary.prices_touched, 0)
            self.assertEqual(summary.skipped_items, 1)
        finally:
            if old_dry is None:
                os.environ.pop("FULLET_DRY_RUN", None)
            else:
                os.environ["FULLET_DRY_RUN"] = old_dry
            if old_allow is None:
                os.environ.pop("FULLET_ALLOW_DB_WRITE", None)
            else:
                os.environ["FULLET_ALLOW_DB_WRITE"] = old_allow

    def test_live_write_requires_explicit_allow_flag(self):
        old_dry = os.environ.get("FULLET_DRY_RUN")
        old_allow = os.environ.get("FULLET_ALLOW_DB_WRITE")
        os.environ["FULLET_DRY_RUN"] = "0"
        os.environ["FULLET_ALLOW_DB_WRITE"] = "0"
        try:
            summary = db_utils.save_to_supabase(
                [{
                    "marka": "Opet",
                    "istasyon_adi": "Opet Test Istasyonu",
                    "il": "Istanbul",
                    "enlem": "41.01",
                    "boylam": "29.01",
                    "fiyatlar": {"Benzin": "63,50"},
                }],
                default_brand="Opet",
            )
            self.assertEqual(summary.stations_touched, 0)
            self.assertEqual(summary.prices_touched, 0)
            self.assertEqual(summary.skipped_items, 1)
        finally:
            if old_dry is None:
                os.environ.pop("FULLET_DRY_RUN", None)
            else:
                os.environ["FULLET_DRY_RUN"] = old_dry
            if old_allow is None:
                os.environ.pop("FULLET_ALLOW_DB_WRITE", None)
            else:
                os.environ["FULLET_ALLOW_DB_WRITE"] = old_allow


    def test_fuzzy_match_rural_station_sivas_kangal(self):
        from matching import _fuzzy_match_name
        self.assertTrue(_fuzzy_match_name("Kangal Petrol", "Kangal Akaryakit"))
        self.assertTrue(_fuzzy_match_name("Kangal A.Ş.", "Kangal"))
        self.assertTrue(_fuzzy_match_name("Ahmet Akaryakıt", "Ahmet Petrol"))

    def test_fuzzy_match_low_confidence_should_fail(self):
        from matching import _fuzzy_match_name
        self.assertFalse(_fuzzy_match_name("Ahmet Petrol", "Mehmet Petrol"))
        self.assertFalse(_fuzzy_match_name("Sivas Akaryakıt", "Kangal Akaryakıt"))

    def test_haversine_distance(self):
        from matching import _haversine
        # ~111 km per degree of latitude
        dist = _haversine(41.0, 29.0, 42.0, 29.0)
        self.assertTrue(110 < dist < 112)

    @unittest.mock.patch('database_writes.supabase')
    def test_zero_cost_unchanged_prices_skipped(self, mock_supabase):
        from database_writes import _bulk_upsert_prices
        from datetime import datetime, timezone
        
        # Mock the existing prices DB response
        mock_response = unittest.mock.MagicMock()
        mock_response.data = [{
            "istasyon_id": "st_1",
            "yakit_tipi": "Motorin",
            "fiyat": 40.0,
            "price_status": "fresh",
            "son_guncelleme": datetime.now(timezone.utc).isoformat()
        }]
        
        # Setup the mock chain: supabase.table().select().in_().execute() -> mock_response
        mock_table = unittest.mock.MagicMock()
        mock_supabase.table.return_value = mock_table
        mock_table.select.return_value.in_.return_value.execute.return_value = mock_response

        # Test zero-cost unchanged
        touched = _bulk_upsert_prices([{"istasyon_id": "st_1", "yakit_tipi": "Motorin", "fiyat": 40.0}])
        self.assertEqual(touched, 0)
        mock_table.upsert.assert_not_called()
        
        # Test changed price -> should upsert
        touched_changed = _bulk_upsert_prices([{"istasyon_id": "st_1", "yakit_tipi": "Motorin", "fiyat": 41.0}])
        self.assertEqual(touched_changed, 1)
        mock_table.upsert.assert_called_once()

    @unittest.mock.patch('matching.supabase')
    @unittest.mock.patch('database_writes.supabase')
    def test_official_station_without_price_starts_hidden(self, mock_dbw, mock_match):
        """Fiyatı olmayan yeni istasyon GİZLİ başlar.

        Eskiden `low_priority` yazılıyordu ve uygulama onu normal gösterdiği
        için kullanıcı "Yok" yazan bir pin görüyordu. İlk fiyat geldiğinde
        pg_cron JOB 5 istasyonu `visible`'a çıkarır — gizleme kalıcı değildir.
        """
        from database_writes import _bulk_write_station_inventory
        
        # Mock empty existing db
        mock_table = unittest.mock.MagicMock()
        mock_dbw.table.return_value = mock_table
        mock_match.table.return_value.select.return_value.eq.return_value.range.return_value.execute.return_value.data = []

        _bulk_write_station_inventory([{
            "marka": "Opet",
            "isim": "Test",
            "il": "ISTANBUL",
            "ilce": "KADIKOY",
            "enlem": 41.0,
            "boylam": 29.0,
            "veri_kaynagi": "test"
        }])
        
        mock_table.insert.assert_called_once()
        inserted_row = mock_table.insert.call_args[0][0][0]
        self.assertEqual(inserted_row["visibility_status"], "hidden")
        self.assertTrue(inserted_row["aktif"])

    @unittest.mock.patch('matching.supabase')
    @unittest.mock.patch('database_writes.supabase')
    def test_inventory_update_does_not_touch_visibility(self, mock_dbw, mock_match):
        """Envanter botu MEVCUT istasyonun görünürlüğünü değiştirmez.

        Regresyon kilidi (A4): burada koşulsuz `low_priority` yazılıyordu ve
        envanter botu her koştuğunda dokunduğu her istasyonu — fiyatı taze
        olsa bile — düşürüyordu. Canlıda 1.052 satır bu yüzden low_priority'ydi.
        """
        from database_writes import _bulk_write_station_inventory

        mock_table = unittest.mock.MagicMock()
        mock_dbw.table.return_value = mock_table
        mock_match.table.return_value.select.return_value.eq.return_value \
            .order.return_value.range.return_value.execute.return_value.data = [{
                "id": "mevcut-id", "marka": "Opet", "isim": "Test",
                "il": "ISTANBUL", "ilce": "KADIKOY", "enlem": 41.0, "boylam": 29.0,
            }]

        _bulk_write_station_inventory([{
            "marka": "Opet", "isim": "Test", "il": "ISTANBUL", "ilce": "KADIKOY",
            "enlem": 41.0, "boylam": 29.0, "veri_kaynagi": "test",
        }])

        mock_table.upsert.assert_called_once()
        updated_row = mock_table.upsert.call_args[0][0][0]
        self.assertNotIn("visibility_status", updated_row)
        self.assertTrue(updated_row["aktif"])

    @unittest.mock.patch('matching.supabase')
    @unittest.mock.patch('database_writes.supabase')
    def test_bos_ilce_bilinen_ilceyi_silmez(self, mock_dbw, mock_match):
        """Envanter beslemesi ilçeyi çözemezse bilinen ilçe KORUNUR.

        Shell'in merkez ilçe adresleri yalnızca il adını taşıyor
        ("..., 02000, ADIYAMAN, TR"). Bu satırı koşulsuz yazmak, fiyat botunun
        doğru yazdığı ilçeyi siler ve istasyon ilçe bazlı fiyat eşleşmesinden
        düşer. Canlıda 4 kayıt bu durumdaydı (25.08.2026).

        Yazma yolu ekler ve günceller — ALAN SİLMEZ.
        """
        from database_writes import _bulk_write_station_inventory

        mock_table = unittest.mock.MagicMock()
        mock_dbw.table.return_value = mock_table
        mock_match.table.return_value.select.return_value.eq.return_value \
            .order.return_value.range.return_value.execute.return_value.data = [{
                "id": "mevcut-id", "marka": "Shell", "isim": "Test",
                "il": "MALATYA", "ilce": "YESILYURT", "enlem": 38.35, "boylam": 38.30,
            }]

        _bulk_write_station_inventory([{
            "marka": "Shell", "isim": "Test", "il": "MALATYA", "ilce": "",
            "enlem": 38.35, "boylam": 38.30, "veri_kaynagi": "test",
        }])

        mock_table.upsert.assert_called_once()
        updated_row = mock_table.upsert.call_args[0][0][0]
        self.assertEqual(updated_row["ilce"], "YESILYURT")
        self.assertEqual(updated_row["il"], "MALATYA")

    @unittest.mock.patch('matching.supabase')
    @unittest.mock.patch('database_writes.supabase')
    def test_dolu_ilce_yanlis_ilceyi_DUZELTIR(self, mock_dbw, mock_match):
        """Koruma yalnızca BOŞ değere karşıdır; düzeltmeyi engellemez.

        Canlıda 42 Shell istasyonu yanlış ildeydi; bu yazma yolu onları
        düzeltebilmeli, yoksa hata kalıcı olurdu.
        """
        from database_writes import _bulk_write_station_inventory

        mock_table = unittest.mock.MagicMock()
        mock_dbw.table.return_value = mock_table
        mock_match.table.return_value.select.return_value.eq.return_value \
            .order.return_value.range.return_value.execute.return_value.data = [{
                "id": "mevcut-id", "marka": "Shell", "isim": "Test",
                "il": "ANKARA", "ilce": "", "enlem": 40.9, "boylam": 29.2,
            }]

        _bulk_write_station_inventory([{
            "marka": "Shell", "isim": "Test", "il": "ISTANBUL", "ilce": "KARTAL",
            "enlem": 40.9, "boylam": 29.2, "veri_kaynagi": "test",
        }])

        mock_table.upsert.assert_called_once()
        updated_row = mock_table.upsert.call_args[0][0][0]
        self.assertEqual(updated_row["il"], "ISTANBUL")
        self.assertEqual(updated_row["ilce"], "KARTAL")


class ProvinceSplitTest(unittest.TestCase):
    """`il` kolonu "İLÇE/İL" birleşik yazılmış 20 istasyon vardı ve
    `_station_targets` `.eq("il", "KONYA")` sorguladığı için hiçbiri
    eşleşmiyordu — canlı ölçümde 20'sinin de 0 taze fiyatı vardı."""

    def test_district_slash_province_is_resolved(self):
        from normalization import split_province_district

        self.assertEqual(split_province_district("MERAM/KONYA"), ("KONYA", "MERAM"))
        self.assertEqual(
            split_province_district("KECIOREN/ANKARA"), ("ANKARA", "KECIOREN")
        )

    def test_either_order_is_accepted(self):
        # Kaynaklar iki sırayı da kullanıyor; karar konuma değil 81 il
        # listesine göre verilir.
        from normalization import split_province_district

        self.assertEqual(split_province_district("MUGLA/MARMARIS"), ("MUGLA", "MARMARIS"))

    def test_spaces_around_slash_are_tolerated(self):
        from normalization import split_province_district

        self.assertEqual(split_province_district("MERAM / KONYA"), ("KONYA", "MERAM"))

    def test_plain_province_is_untouched(self):
        from normalization import normalize_province, split_province_district

        self.assertEqual(split_province_district("KONYA"), ("", ""))
        self.assertEqual(normalize_province("KONYA"), "KONYA")
        self.assertEqual(normalize_province("İstanbul"), "ISTANBUL")

    def test_ambiguous_pair_is_left_alone(self):
        # İki taraf da il ise hangisinin il olduğu bilinemez; uydurma yapma.
        from normalization import split_province_district

        self.assertEqual(split_province_district("KONYA/ANKARA"), ("", ""))

    def test_scraped_item_recovers_province_and_district(self):
        item = db_utils.normalize_scraped_item(
            {"marka": "Opet", "il": "MERAM/KONYA", "fiyatlar": {"Motorin": 82.1},
             "veri_kaynagi": "api.opet.com.tr/api/fuelprices/allprices"},
            default_brand="Opet",
        )
        self.assertIsNotNone(item)
        self.assertEqual(item["il"], "KONYA")
        self.assertEqual(item["ilce"], "MERAM")

    def test_explicit_district_wins_over_embedded_one(self):
        item = db_utils.normalize_scraped_item(
            {"marka": "Opet", "il": "MERAM/KONYA", "ilce": "SELCUKLU",
             "fiyatlar": {"Motorin": 82.1},
             "veri_kaynagi": "api.opet.com.tr/api/fuelprices/allprices"},
            default_brand="Opet",
        )
        self.assertEqual(item["il"], "KONYA")
        self.assertEqual(item["ilce"], "SELCUKLU")


class ProvinceFallbackPricesTest(unittest.TestCase):
    """Faz 3 / F3-2: ilcesi beslemede olmayan istasyon fiyatsiz kalmamali.

    Canli: 140 aktif istasyon (TotalEnergies 132, TP 8) kalici olarak
    fiyatsizdi. 137'sinin ili tutuyordu; onlari kesen ilce filtresiydi.
    Il ici ilceler arasi fark olculdu: medyan 0,02 TL.
    """

    def _run(self, normalized, stations_by_brand_city, station_fuels=None):
        price_rows = []
        updates = {}
        db_utils._apply_province_fallback_prices(
            normalized=normalized,
            stations_by_brand_city=stations_by_brand_city,
            station_updates_by_source=updates,
            station_fuels=station_fuels if station_fuels is not None else {},
            price_rows=price_rows,
            refreshed_at="2026-08-03T12:00:00+00:00",
        )
        return price_rows, updates

    def test_station_in_unreported_district_gets_province_median(self):
        normalized = [
            {"marka": "TotalEnergies", "il": "KOCAELI", "ilce": "GEBZE",
             "fiyatlar": {"Motorin": 82.00}, "veri_kaynagi": "src"},
            {"marka": "TotalEnergies", "il": "KOCAELI", "ilce": "DERINCE",
             "fiyatlar": {"Motorin": 82.10}, "veri_kaynagi": "src"},
        ]
        stations = {("TotalEnergies", "KOCAELI"): [{"id": "izmit-1"}]}
        rows, _ = self._run(normalized, stations)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["istasyon_id"], "izmit-1")
        self.assertAlmostEqual(rows[0]["fiyat"], 82.05)  # medyan

    def test_station_with_real_district_price_is_not_overwritten(self):
        # EN KRITIK GARANTI: gercek ilce fiyati alan istasyona il medyani
        # YAZILMAZ. Aksi halde dogru veriyi tahminle ezerdik.
        # Iki satir: yedek bu ilde gercekten devrede (B11 tek satiri yaymaz),
        # yani test ezmeme garantisini sinar, yedegin kapali olmasini degil.
        normalized = [
            {"marka": "TotalEnergies", "il": "KOCAELI", "ilce": "GEBZE",
             "fiyatlar": {"Motorin": 82.00}, "veri_kaynagi": "src"},
            {"marka": "TotalEnergies", "il": "KOCAELI", "ilce": "DERINCE",
             "fiyatlar": {"Motorin": 82.10}, "veri_kaynagi": "src"},
        ]
        stations = {("TotalEnergies", "KOCAELI"): [{"id": "gebze-1"}]}
        rows, _ = self._run(normalized, stations, station_fuels={"gebze-1": {"Motorin"}})
        self.assertEqual(rows, [])

    def test_only_missing_fuels_are_filled(self):
        normalized = [
            {"marka": "TotalEnergies", "il": "BURSA", "ilce": "NILUFER",
             "fiyatlar": {"Motorin": 82.0, "LPG": 31.0}, "veri_kaynagi": "src"},
            {"marka": "TotalEnergies", "il": "BURSA", "ilce": "OSMANGAZI",
             "fiyatlar": {"Motorin": 82.1, "LPG": 31.1}, "veri_kaynagi": "src"},
        ]
        stations = {("TotalEnergies", "BURSA"): [{"id": "s1"}]}
        rows, _ = self._run(normalized, stations, station_fuels={"s1": {"Motorin"}})
        self.assertEqual([r["yakit_tipi"] for r in rows], ["LPG"])

    def test_other_brands_in_same_province_are_untouched(self):
        normalized = [
            {"marka": "TotalEnergies", "il": "ANKARA", "ilce": "CANKAYA",
             "fiyatlar": {"Motorin": 82.0}, "veri_kaynagi": "src"},
            {"marka": "TotalEnergies", "il": "ANKARA", "ilce": "KECIOREN",
             "fiyatlar": {"Motorin": 82.1}, "veri_kaynagi": "src"},
        ]
        stations = {
            ("TotalEnergies", "ANKARA"): [{"id": "total-1"}],
            ("Shell", "ANKARA"): [{"id": "shell-1"}],
        }
        rows, _ = self._run(normalized, stations)
        self.assertEqual([r["istasyon_id"] for r in rows], ["total-1"])

    def test_single_row_is_not_spread(self):
        # B11: tek satirin "medyani" satirin kendisidir; il fiyati sayilmaz.
        # 15-20 Ara 2026'da Total'in tek Istanbul LPG satiri bu yoldan 90
        # istasyona yayildi. Iki satirli yakit (Motorin) yine yazilir.
        normalized = [
            {"marka": "TotalEnergies", "il": "ISTANBUL", "ilce": "KADIKOY",
             "fiyatlar": {"Motorin": 82.0, "LPG": 46.8}, "veri_kaynagi": "src"},
            {"marka": "TotalEnergies", "il": "ISTANBUL", "ilce": "USKUDAR",
             "fiyatlar": {"Motorin": 82.2}, "veri_kaynagi": "src"},
        ]
        stations = {("TotalEnergies", "ISTANBUL"): [{"id": "s1"}]}
        rows, _ = self._run(normalized, stations)
        self.assertEqual([r["yakit_tipi"] for r in rows], ["Motorin"])

    def test_province_without_stations_is_noop(self):
        normalized = [
            {"marka": "TotalEnergies", "il": "RIZE", "ilce": "MERKEZ",
             "fiyatlar": {"Motorin": 82.0}, "veri_kaynagi": "src"},
        ]
        rows, _ = self._run(normalized, {})
        self.assertEqual(rows, [])


class StationProximityIndexTest(unittest.TestCase):
    """Faz 3 / F3-1: istasyon kimligi KOVA degil YAKINLIK olmali.

    Eski anahtar (marka, il, ilce, round(lat,4), round(lon,4)) 11 m'lik bir
    kovaydi. Canli olcum: 100 aktif kopya cifti, mesafeler 0-12 m, 98'inde
    ikisinde de fiyat vardi, 6'si ayni yakitta FARKLI fiyat gosteriyordu.
    """

    # Canli kopya ciftlerinden olculen gercek mesafeler (metre)
    ISTANBUL_CEKMEKOY = (41.0396, 29.1795)

    def _offset(self, point, meters_north):
        # 1 derece enlem ~ 111.320 m
        return (point[0] + meters_north / 111320.0, point[1])

    def test_near_duplicate_matches_same_station(self):
        from matching import StationProximityIndex

        index = StationProximityIndex()
        index.add("Shell", *self.ISTANBUL_CEKMEKOY, "station-1")
        # Canlida 8 m arayla iki kayit vardi ('Shell' + 'CEKMEKOY AKCESME.')
        near = self._offset(self.ISTANBUL_CEKMEKOY, 8)
        self.assertEqual(index.find("Shell", *near), "station-1")

    def test_twelve_meters_still_matches(self):
        # Eski round(...,4) kovasinin KIRILDIGI mesafe: 12 m ayri iki nokta
        # farkli kovalara dusup 'ayri istasyon' sayilabiliyordu.
        from matching import StationProximityIndex

        index = StationProximityIndex()
        index.add("Shell", *self.ISTANBUL_CEKMEKOY, "station-1")
        self.assertEqual(
            index.find("Shell", *self._offset(self.ISTANBUL_CEKMEKOY, 12)),
            "station-1",
        )

    def test_cell_boundary_does_not_hide_neighbour(self):
        # Kova-esitliginin asil kirildigi yer: sinirin iki yaninda duran cift.
        from matching import StationProximityIndex

        index = StationProximityIndex()
        on_boundary = (41.00999, 29.1795)  # 0.01'lik hucre sinirinin hemen altinda
        index.add("Shell", *on_boundary, "station-1")
        just_over = (41.01001, 29.1795)    # ~2 m kuzeyi, DIGER hucre
        self.assertEqual(index.find("Shell", *just_over), "station-1")

    def test_genuinely_separate_stations_stay_separate(self):
        # Regresyon korumasi: yaricap disi ayri istasyonlar birlestirilmemeli.
        # D4 notu: 2,4 km ve 3,5 km uzaktaki kayitlar KOPYA DEGIL.
        from matching import StationProximityIndex

        index = StationProximityIndex()
        index.add("Petrol Ofisi", *self.ISTANBUL_CEKMEKOY, "station-1")
        far = self._offset(self.ISTANBUL_CEKMEKOY, 2400)
        self.assertIsNone(index.find("Petrol Ofisi", *far))

    def test_different_brands_never_match(self):
        from matching import StationProximityIndex

        index = StationProximityIndex()
        index.add("Shell", *self.ISTANBUL_CEKMEKOY, "shell-1")
        near = self._offset(self.ISTANBUL_CEKMEKOY, 5)
        self.assertIsNone(index.find("Opet", *near))

    def test_identity_ignores_administrative_fields(self):
        # ilce='' vs ilce='CEKMEKOY' tek basina kopya uretiyordu; kimlik artik
        # yalnizca marka + konum.
        from matching import StationProximityIndex, station_coordinates

        index = StationProximityIndex()
        row = {"marka": "Shell", "enlem": self.ISTANBUL_CEKMEKOY[0],
               "boylam": self.ISTANBUL_CEKMEKOY[1], "il": "ISTANBUL", "ilce": ""}
        coordinates = station_coordinates(row)
        self.assertIsNotNone(coordinates)
        index.add(row["marka"], *coordinates, "station-1")

        same_place_with_district = {"marka": "Shell", "enlem": self.ISTANBUL_CEKMEKOY[0],
                                    "boylam": self.ISTANBUL_CEKMEKOY[1],
                                    "il": "ISTANBUL", "ilce": "CEKMEKOY"}
        other = station_coordinates(same_place_with_district)
        self.assertEqual(index.find("Shell", *other), "station-1")


if __name__ == "__main__":
    unittest.main()
