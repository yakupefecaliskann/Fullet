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

import database_writes
import db_utils
import matching
import sanity_gate
from normalization import _station_district_in_istanbul_region

TOTAL_SOURCE = "apimobile.guzelenerji.com.tr/exapi/fuel_prices"
PO_SOURCE = "petrolofisi.com.tr/akaryakit-fiyatlari"


def setUpModule():
    # Reddedilen yakıt teyit için veritabanına bakar ve bekler (test_sanity_gate sınar).
    yama = unittest.mock.patch.object(sanity_gate, "_piyasa_teyidi", return_value={})
    bekleme = unittest.mock.patch.object(sanity_gate, "TEYIT_BEKLEMESI_SN", 0)
    for y in (yama, bekleme):
        y.start()
        unittest.addModuleCleanup(y.stop)


def _istemci_yamalari(client) -> list:
    """Sahte istemciyi yazma yolunun veritabanına yazan üç modülüne verir.

    Yerelde config.supabase canlı istemcidir (scraper/.env): yalnızca db_utils'e
    verilseydi, database_writes ya da matching'e giden bir yazma canlı veritabanına
    giderdi ve test yine geçerdi.
    """
    patch = unittest.mock.patch.object
    return [patch(db_utils, "supabase", client), patch(database_writes, "supabase", client),
            patch(matching, "supabase", client)]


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

    @property
    def not_(self) -> "_RecordingQuery":
        # supabase-py'de `not_` çağrı değil özniteliktir: `.not_.ilike(...)`.
        self._calls.append(("not_", ()))
        return self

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
        with contextlib.ExitStack() as stack:
            for yama in _istemci_yamalari(client) + [
                patch(db_utils, "is_dry_run", return_value=False),
                patch(db_utils, "is_write_allowed", return_value=True),
                patch(db_utils, "_load_brand_stations", return_value=stations_by_city),
                patch(db_utils, "_bulk_upsert_prices", side_effect=bulk_upsert),
                patch(sanity_gate, "_reference_medians", return_value=reference),
                patch(sanity_gate, "create_system_alert"),
                patch(sanity_gate, "resolve_system_alerts"),
                contextlib.redirect_stdout(io.StringIO()),
            ]:
                stack.enter_context(yama)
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


def _deactivations(client: _RecordingClient) -> list[list[tuple[str, tuple]]]:
    """istasyonlar tablosunu `aktif: False` yapan bütün yazmalar."""
    return [
        calls
        for table, calls in client.executed
        if table == "istasyonlar"
        and any(
            method == "update" and args and args[0].get("aktif") is False
            for method, args in calls
        )
    ]


ISTANBUL_ITEMS = [
    {"marka": "Shell", "il": "ISTANBUL", "ilce": region,
     "fiyatlar": {"Kursunsuz 95": price, "Motorin": price + 11.0},
     "veri_kaynagi": "epdk.gov.tr/bildirim/shell"}
    for region, price in (("ANADOLU", 74.8), ("AVRUPA", 75.0))
]


class FiyatYoluGorunurlukYazmazTest(unittest.TestCase):
    def test_eslesen_istasyon_gorunur_yapilmaz(self):
        """Gorunurlugun sahibi JOB 5'tir; yazilsaydi kapanmis istasyon her fiyat kosusunda geri acilirdi."""
        istemci = unittest.mock.MagicMock()
        istemci.table.return_value.select.return_value.eq.return_value.eq.return_value.not_.ilike.return_value \
            .execute.return_value.data = [{"id": "a", "isim": "A", "ilce": ""}]
        with unittest.mock.patch.object(matching, "supabase", istemci):
            hedefler = matching._station_targets(
                {"marka": "Aytemiz", "il": "BOLU", "ilce": "", "veri_kaynagi": "x"})
        self.assertEqual([hedef["id"] for hedef in hedefler], ["a"])
        yazilan, = istemci.table.return_value.update.call_args.args
        self.assertNotIn("visibility_status", yazilan)


class FiyatYoluIstasyonKapatmazTest(unittest.TestCase):
    """Fiyat yazma yolu hiçbir istasyonu pasife çekmez (21 Aralık 2026).

    Eskiden iki yazma yolu da İstanbul'u iki yaka hâlinde veren markanın bütün
    İstanbul istasyonlarını önce `aktif=False` yapıyor, sonra yakası tanınanları
    yeniden açıyordu. Net etkisi yalnızca ilçesi tanınmayan istasyonları
    (boş ilçe, "MASLAK" gibi mahalle adı) uygulamadan kalıcı olarak silmekti:
    RLS ve RPC `aktif = TRUE` ister ve purge_inactive_stations 30 gün sonra
    kaydı siler. Shell'in 4 gerçek istasyonu bu yüzden EPDK'nın ilk koşusunda
    kaybolacaktı. Ayrıca koşu sürerken markanın İstanbul'u bir süre karanlık
    kalıyordu. Tanınmayan istasyon artık yalnızca fiyat almaz, görünür kalır.
    """

    STATIONS = [
        _station("anadolu", "Shell", "ISTANBUL", "KADIKOY"),
        _station("avrupa", "Shell", "ISTANBUL", "SISLI"),
        _station("mahalle", "Shell", "ISTANBUL", "MASLAK"),
        _station("bos", "Shell", "ISTANBUL", ""),
    ]

    def _patches(self, client: _RecordingClient):
        patch = unittest.mock.patch.object
        return _istemci_yamalari(client) + [
            patch(db_utils, "is_dry_run", return_value=False),
            patch(db_utils, "is_write_allowed", return_value=True),
            patch(sanity_gate, "_reference_medians",
                  return_value={"Kursunsuz 95": 74.9, "Motorin": 86.0}),
            patch(sanity_gate, "create_system_alert"),
            patch(sanity_gate, "resolve_system_alerts"),
        ]

    def _run(self, save, extra_patches, client):
        with contextlib.ExitStack() as stack:
            for active_patch in self._patches(client) + extra_patches:
                stack.enter_context(active_patch)
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            save([dict(item) for item in ISTANBUL_ITEMS])

    def test_bolgesel_yol(self):
        client = _RecordingClient()
        written: list[dict] = []

        def bulk_upsert(rows):
            written.extend(rows)
            return len(rows)

        stations_by_city = {("Shell", "ISTANBUL"): [dict(s) for s in self.STATIONS]}
        self._run(
            db_utils.save_regional_prices_to_supabase,
            [
                unittest.mock.patch.object(db_utils, "_load_brand_stations",
                                           return_value=stations_by_city),
                unittest.mock.patch.object(db_utils, "_bulk_upsert_prices",
                                           side_effect=bulk_upsert),
            ],
            client,
        )

        self.assertEqual(_deactivations(client), [])
        prices = {(row["istasyon_id"], row["yakit_tipi"]): row["fiyat"] for row in written}
        self.assertEqual(prices[("anadolu", "Kursunsuz 95")], 74.8)
        self.assertEqual(prices[("avrupa", "Kursunsuz 95")], 75.0)
        # Bu yolda yakası tanınmayan istasyon il yedeğinden iki yakanın
        # medyanını alır (B11 kuralı: ilde en az iki satır var).
        self.assertAlmostEqual(prices[("mahalle", "Kursunsuz 95")], 74.9, places=2)

    def test_il_yolu(self):
        """epdk_bot, PO ve Aytemiz bu yolu (save_to_supabase) kullanır."""
        client = _RecordingClient()

        def targets(item):
            return [s for s in self.STATIONS
                    if _station_district_in_istanbul_region(s["ilce"], item["ilce"])]

        self._run(
            lambda items: db_utils.save_to_supabase(items, default_brand="Shell"),
            [
                unittest.mock.patch.object(db_utils, "_station_targets", side_effect=targets),
                unittest.mock.patch.object(db_utils, "_bulk_upsert_prices", return_value=0),
            ],
            client,
        )

        self.assertEqual(_deactivations(client), [])


class YazmaHatasiTest(unittest.TestCase):
    """Düşen yazma özetin `write_errors`'una sayılır; koşu "success" görünmez."""

    ITEMS = [{"marka": "Petrol Ofisi", "il": il, "veri_kaynagi": PO_SOURCE,
              "fiyatlar": {"Kursunsuz 95": 74.5, "Motorin": 75.9}} for il in ("ANKARA", "BOLU")]

    def _kaydet(self, client, **yamalar):
        patch = unittest.mock.patch.object
        with contextlib.ExitStack() as stack:
            for yama in _istemci_yamalari(client) + [
                patch(db_utils, "is_dry_run", return_value=False),
                patch(db_utils, "is_write_allowed", return_value=True),
                patch(sanity_gate, "_reference_medians", return_value={}),
                patch(sanity_gate, "create_system_alert"),
                patch(sanity_gate, "resolve_system_alerts"),
                contextlib.redirect_stdout(io.StringIO()),
                *(patch(db_utils, ad, side_effect=islev) for ad, islev in yamalar.items()),
            ]:
                stack.enter_context(yama)
            return db_utils.save_to_supabase(self.ITEMS, default_brand="Petrol Ofisi")

    def test_dusen_il_sayilir_obur_il_yazilir(self):
        ozet = self._kaydet(_RecordingClient(), _station_targets=[[{"id": "a"}], RuntimeError("57014")],
                            _bulk_upsert_prices=[2])
        self.assertEqual((ozet.stations_touched, ozet.prices_touched, ozet.write_errors), (1, 2, 1))

    def test_dusen_supurge_sayilir(self):
        client = unittest.mock.MagicMock()
        client.table.side_effect = RuntimeError("bağlantı koptu")
        ozet = self._kaydet(client, _station_targets=lambda item: [{"id": item["il"]}],
                            _bulk_upsert_prices=len)
        self.assertEqual(ozet.write_errors, 1)  # yalnız Elektrik süpürgesi: LPG kaynakta hiç yok, süpürülmez

    def test_kaynakta_hic_olmayan_yakit_gizlenmez_ve_bot_dusmus_sayilir(self):
        """Sütun başlığı değişen LPG, 2.589 istasyonda sağlam fiyatı unknown'a çekerdi."""
        client = _RecordingClient()
        ozet = self._kaydet(client, _station_targets=lambda item: [{"id": item["il"]}], _bulk_upsert_prices=len)
        supurulen = [arg[1] for _, islemler in client.executed for ad, arg in islemler
                     if ad == "eq" and arg[0] == "yakit_tipi"]
        self.assertNotIn("LPG", supurulen)
        self.assertIn("Elektrik", supurulen)
        self.assertEqual(ozet.missing_fuels, ("LPG",))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(db_utils.finish_bot_run("po_bot.py", scraped=2, summary=ozet), 1)

    def test_tek_ilde_eksik_yakit_kaynagin_eksigi_sayilmaz(self):
        satirlar = [{"marka": "Petrol Ofisi", "fiyatlar": dict.fromkeys(yakitlar, 1.0)} for yakitlar in (
            ("Kursunsuz 95", "Motorin", "LPG"), ("Kursunsuz 95",))]
        self.assertEqual(db_utils._kaynakta_olmayan_yakitlar(satirlar), set())

    def test_mevcut_fiyat_okunamazsa_hicbir_satir_yazilmaz(self):
        """Okuma hatası "hepsi yeni" sayılsaydı değişmemiş fiyatlar değişmiş görünürdü."""
        client = unittest.mock.MagicMock()
        client.table.return_value.select.return_value.in_.return_value.execute.side_effect = RuntimeError("57014")
        with unittest.mock.patch.object(database_writes, "supabase", client):
            with self.assertRaises(RuntimeError):
                database_writes._bulk_upsert_prices([{"istasyon_id": "a", "yakit_tipi": "LPG", "fiyat": 46.5}])
        client.table.return_value.upsert.assert_not_called()

if __name__ == "__main__":
    unittest.main()
