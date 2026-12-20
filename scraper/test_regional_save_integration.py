"""Bölgesel yazma yolunun uçtan uca davranışı (R6).

sanity_gate testleri kapının KARARINI sınar. Bu dosya, o kararın yazma yolunun
geri kalanında doğru taşındığını kilitler: eşleştirme, il yedeği ve unknown
süpürmesi. 15-20 Aralık 2026 olayında tek bozuk Total satırı (LPG 69,64, benzin
74,80) 90 istasyona kopyalanmıştı. Kapı düzeltildi; burada şu üç şey kilitlenir:

  1) Kapının satırdan attığı LPG hiçbir istasyona yazılmaz, il yedeği onu geri
     getirmez ve eşleşen istasyonların eski LPG'si unknown'a süpürülür.
     Banda sığan tek satır da il yedeğiyle yayılmaz (B11).
  2) Referansı olmayan tek kaynaklı LPG (PO) oran bandındaysa yazılır.
  3) Kapının bütünüyle REDDETTİĞİ yakıt süpürülmez: mevcut sağlam fiyatlar
     korunur (reddetmek "güvenmiyorum" demektir, "yakıt yok" değil).

Canlı veritabanına dokunmaz: supabase yerine işlemleri kaydeden bir sahte
istemci, istasyon yükleme ve fiyat yazma ise yama ile verilir.
"""

from __future__ import annotations

import contextlib
import io
import unittest
import unittest.mock
from types import SimpleNamespace

import db_utils
import sanity_gate

TOTAL_SOURCE = "apimobile.guzelenerji.com.tr/exapi/fuel_prices"
PO_SOURCE = "petrolofisi.com.tr/akaryakit-fiyatlari"


class _RecordingClient:
    """`supabase.table(...)...execute()` zincirlerini kaydeden sahte istemci."""

    def __init__(self) -> None:
        self.executed: list[tuple[str, list[tuple[str, tuple]]]] = []

    def table(self, name: str) -> "_RecordingQuery":
        return _RecordingQuery(self, name)


class _RecordingQuery:
    def __init__(self, client: _RecordingClient, table: str) -> None:
        self._client = client
        self._table = table
        self._calls: list[tuple[str, tuple]] = []

    def __getattr__(self, method: str):
        def call(*args, **_kwargs):
            if method == "execute":
                self._client.executed.append((self._table, self._calls))
                return SimpleNamespace(data=[])
            self._calls.append((method, args))
            return self

        return call


def _station(station_id: str, brand: str, city: str, district: str) -> dict:
    return {
        "id": station_id,
        "marka": brand,
        "isim": f"{brand} {station_id}",
        "il": city,
        "ilce": district,
        "_normalized_city": city,
        "_normalized_district": district,
    }


def _swept(client: _RecordingClient) -> dict[str, set[str]]:
    """Yakıt -> unknown'a süpürülen istasyon kimlikleri."""
    swept: dict[str, set[str]] = {}
    for table, calls in client.executed:
        methods = dict(calls)
        if table != "fiyatlar" or methods.get("update") != ({"price_status": "unknown"},):
            continue
        fuel = methods["eq"][1]
        swept.setdefault(fuel, set()).update(methods["in_"][1])
    return swept


class RegionalSaveIntegrationTest(unittest.TestCase):
    def _save(self, items: list[dict], stations: list[dict], reference: dict[str, float]):
        client = _RecordingClient()
        stations_by_city: dict[tuple[str, str], list[dict]] = {}
        for station in stations:
            stations_by_city.setdefault((station["marka"], station["il"]), []).append(station)
        written: list[dict] = []

        def bulk_upsert(rows):
            written.extend(rows)
            return len(rows)

        patch = unittest.mock.patch.object
        with patch(db_utils, "supabase", client), \
             patch(db_utils, "is_dry_run", return_value=False), \
             patch(db_utils, "is_write_allowed", return_value=True), \
             patch(db_utils, "_load_brand_stations", return_value=stations_by_city), \
             patch(db_utils, "_reset_split_region_targets"), \
             patch(db_utils, "_bulk_upsert_prices", side_effect=bulk_upsert), \
             patch(sanity_gate, "_reference_medians", return_value=reference), \
             patch(sanity_gate, "create_system_alert"), \
             patch(sanity_gate, "resolve_system_alerts"), \
             contextlib.redirect_stdout(io.StringIO()):
            db_utils.save_regional_prices_to_supabase(items)

        written_fuels: dict[str, set[str]] = {}
        prices: dict[tuple[str, str], float] = {}
        for row in written:
            written_fuels.setdefault(row["yakit_tipi"], set()).add(row["istasyon_id"])
            prices[(row["istasyon_id"], row["yakit_tipi"])] = row["fiyat"]
        return written_fuels, _swept(client), prices

    def test_atilan_lpg_yazilmaz_il_yedegiyle_donmez_ve_supurulur(self):
        """Total vakası: bozuk satırın LPG'si atılır, benzini yazılır.

        ETIMESGUT beslemede yok; il yedeği ona yalnızca ANKARA'da gerçekten
        gelen yakıtların medyanını yazar. Atılan LPG o medyana giremez."""
        items = [
            {"marka": "TotalEnergies", "il": "ANKARA", "ilce": "CANKAYA",
             "fiyatlar": {"Kursunsuz 95": 74.8, "Motorin": 76.0, "LPG": 69.64},
             "veri_kaynagi": TOTAL_SOURCE},
            {"marka": "TotalEnergies", "il": "ANKARA", "ilce": "KECIOREN",
             "fiyatlar": {"Kursunsuz 95": 74.9, "Motorin": 76.1},
             "veri_kaynagi": TOTAL_SOURCE},
        ]
        stations = [
            _station("st_c", "TotalEnergies", "ANKARA", "CANKAYA"),
            _station("st_k", "TotalEnergies", "ANKARA", "KECIOREN"),
            _station("st_e", "TotalEnergies", "ANKARA", "ETIMESGUT"),
        ]

        written, swept, prices = self._save(
            items, stations, reference={"Kursunsuz 95": 74.8, "Motorin": 76.0}
        )

        self.assertNotIn("LPG", written, "atılan LPG hiçbir istasyona yazılmamalı")
        self.assertEqual(written["Kursunsuz 95"], {"st_c", "st_k", "st_e"})
        # Yedek, ANKARA'daki iki ilçe satırının medyanını yazar: (74,8 + 74,9) / 2.
        self.assertAlmostEqual(prices[("st_e", "Kursunsuz 95")], 74.85, places=2)
        self.assertEqual(swept.get("LPG"), {"st_c", "st_k", "st_e"})

    def test_il_yedegi_tek_satiri_yaymaz(self):
        """B11: banda sığan ama tek olan LPG satırı yalnızca kendi ilçesine gider.

        Kapı satırı geçirir (oran ~0,63). Yedek ise ilde tek LPG satırı olduğu
        için LPG yazmaz: KECIOREN ve ETIMESGUT LPG almaz, eski LPG'leri
        süpürülür. Benzinde iki satır var, yedek ETIMESGUT'a medyanı yazar."""
        items = [
            {"marka": "TotalEnergies", "il": "ANKARA", "ilce": "CANKAYA",
             "fiyatlar": {"Kursunsuz 95": 74.8, "Motorin": 76.0, "LPG": 46.8},
             "veri_kaynagi": TOTAL_SOURCE},
            {"marka": "TotalEnergies", "il": "ANKARA", "ilce": "KECIOREN",
             "fiyatlar": {"Kursunsuz 95": 74.9, "Motorin": 76.1},
             "veri_kaynagi": TOTAL_SOURCE},
        ]
        stations = [
            _station("st_c", "TotalEnergies", "ANKARA", "CANKAYA"),
            _station("st_k", "TotalEnergies", "ANKARA", "KECIOREN"),
            _station("st_e", "TotalEnergies", "ANKARA", "ETIMESGUT"),
        ]

        written, swept, prices = self._save(
            items, stations, reference={"Kursunsuz 95": 74.8, "Motorin": 76.0}
        )

        self.assertEqual(written.get("LPG"), {"st_c"})
        self.assertEqual(swept.get("LPG"), {"st_k", "st_e"})
        self.assertAlmostEqual(prices[("st_e", "Kursunsuz 95")], 74.85, places=2)

    def test_referanssiz_tek_kaynakli_lpg_bant_icindeyse_yazilir(self):
        """PO vakası: başka markada LPG yok, oran 0,63 bandın içinde."""
        items = [
            {"marka": "Petrol Ofisi", "il": "ANKARA",
             "fiyatlar": {"Kursunsuz 95": 74.5, "Motorin": 75.9, "LPG": 46.8},
             "veri_kaynagi": PO_SOURCE},
        ]
        stations = [
            _station("po_1", "Petrol Ofisi", "ANKARA", ""),
            _station("po_2", "Petrol Ofisi", "ANKARA", ""),
        ]

        written, swept, _ = self._save(
            items, stations, reference={"Kursunsuz 95": 74.5, "Motorin": 75.9}
        )

        self.assertEqual(written.get("LPG"), {"po_1", "po_2"})
        self.assertNotIn("LPG", swept)

    def test_kapinin_reddettigi_yakit_supurulmez(self):
        """Sistematik bozukluk (5+ satır bant dışı): LPG bütünüyle reddedilir.

        Ne yazılır ne süpürülür; istasyonlardaki mevcut LPG korunur ve kritik
        alarm açılır. Süpürülseydi kapı, korumakla görevli olduğu veriyi
        silmiş olurdu."""
        cities = ["ANKARA", "IZMIR", "BURSA", "KONYA", "ADANA"]
        items = [
            {"marka": "Petrol Ofisi", "il": city,
             "fiyatlar": {"Kursunsuz 95": 74.8, "Motorin": 76.0, "LPG": 69.64},
             "veri_kaynagi": PO_SOURCE}
            for city in cities
        ]
        stations = [_station(f"po_{city}", "Petrol Ofisi", city, "") for city in cities]

        written, swept, _ = self._save(
            items, stations, reference={"Kursunsuz 95": 74.8, "Motorin": 76.0}
        )

        self.assertNotIn("LPG", written)
        self.assertNotIn("LPG", swept, "reddedilen yakıt süpürülmemeli")
        self.assertEqual(written["Kursunsuz 95"], {f"po_{city}" for city in cities})


if __name__ == "__main__":
    unittest.main()
