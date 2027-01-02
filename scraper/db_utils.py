from __future__ import annotations

import statistics
from datetime import datetime, timezone
from typing import Any, Iterable

# Export telemetry & models — bu modül botlar için bilinçli bir CEPHE
# (facade). Aşağıdaki isimler db_utils içinde kullanılmasa bile başka
# modüller `from db_utils import ...` ile alıyor; statik linter'lar bunları
# "kullanılmıyor" sanır.
from telemetry import record_bot_run, create_system_alert, resolve_system_alerts
from models import EXPECTED_FUELS, SaveSummary
from known_outages import EXIT_SOURCE_GONE

# Export config & utilities
from config import supabase, is_dry_run, is_write_allowed, CANONICAL_FUELS, OFFICIAL_REGIONAL_SOURCES, OFFICIAL_STATION_SOURCES
from normalization import (
    clean_text,
    normalize_city,
    normalize_province,
    split_province_district,
    normalize_brand,
    normalize_fuel,
    parse_price,
    parse_coordinate,
    istanbul_region_from_city,
)

from matching import _station_targets
from sanity_gate import ReferansOkunamadi, apply_sanity_gate
from database_writes import (
    _bulk_upsert_prices,
    _bulk_write_station_inventory,
    _load_brand_stations,
    _regional_targets_from_loaded,
    _chunks,
)

def _apply_sanity_gate_for_brands(
    items: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], set[str]]:
    """Çapraz doğrulama kapısını marka bazında uygular.

    Bir koşuda birden fazla marka olabileceği için (nadiren) markalara ayrılıp
    her biri kendi referansına göre değerlendirilir.

    Döner: (filtrelenmiş öğeler, koşuda reddedilen yakıtların birleşimi).
    Birleşim kullanmak markalar arası kaba bir yaklaşımdır; pratikte her bot
    tek marka yazdığı için kayıp yoktur ve hata yönü GÜVENLİ taraftadır:
    fazladan muaf tutulan bir yakıt yalnızca "unknown'a düşürmeyi geciktirir",
    pg_cron zaten yaşa göre düşürür.
    """
    by_brand: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        by_brand.setdefault(item["marka"], []).append(item)

    result: list[dict[str, Any]] = []
    rejected_fuels: set[str] = set()
    for brand, brand_items in by_brand.items():
        kept, rejected = apply_sanity_gate(brand_items, brand)
        result.extend(kept)
        rejected_fuels |= rejected
    return result, rejected_fuels


# Hedef bazlı kazıma yapan botlarda bir koşunun "sağlıklı" sayılması için
# okunması gereken hedef oranı. Altına düşen koşu başarısız DEĞİL 'degraded'
# sayılır — gerekçe için bkz. finish_bot_run.
MIN_TARGET_COVERAGE = 0.70
# Hedefi il olan botlarda her ilden fiyat beklenir (Aralık 2026: EPDK 2 marka × 82 bölge,
# öbürleri 81/81 il; hedef sayısı sabittir, kaynağın listesinden okunmaz); tek
# eksik il, markanın o ildeki bütün istasyonlarının fiyatı tazelenmedi demektir
# (ör. İstanbul Avrupa'da 111 Shell istasyonu).
# %70'lik genel eşik bunu 25 il düşene kadar göstermezdi.
MIN_TARGET_COVERAGE_BY_BOT = {
    "epdk_bot.py": 1.0, "shell_bot.py": 1.0, "total_bot.py": 1.0, "tp_bot.py": 1.0, "po_bot.py": 1.0, "aytemiz_bot.py": 1.0,
}


def min_target_coverage(bot_name: str) -> float:
    return MIN_TARGET_COVERAGE_BY_BOT.get(bot_name, MIN_TARGET_COVERAGE)


def finish_bot_run(
    bot_name: str,
    *,
    scraped: int,
    summary: SaveSummary | None = None,
    targets_ok: int | None = None,
    targets_total: int | None = None,
    source_gone: bool = False,
) -> int:
    """Botun makine-okur kayıt satırını basar ve dürüst çıkış kodunu döner.

    run_all_bots.py stdout'taki [RECORDS] satırını parse edip bot_runs
    telemetrisine yazar. Scrape 0 kayıt döndürdüyse bot BAŞARISIZ sayılır
    (exit 1) — eski "boş liste + exit 0" kombinasyonu, kırık parser'ların
    aylarca 'success' görünmesine yol açıyordu (yol haritası S0-1). Yazılan
    kayıt sayısına (prices/stations) göre başarısızlık kararı VERİLMEZ:
    zero-cost diff nedeniyle değişmemiş fiyatlar meşru olarak 0 yazım üretir.
    Ama tek bir yazma bile DÜŞTÜYSE koşu başarısızdır ve yeniden denenir (yazma
    yolu tekrara dayanıklı): Opet envanteri 20 hafta "success" görünürken hiç
    yazılamamıştı.

    --- Hedef kapsaması: Faz 0'ın kapatmadığı boşluk ---------------------------

    Faz 0 yalnızca "bot HİÇ kayıt üretmedi mi?" sorusunu görünür kıldı.
    "Bot hedeflerinin çoğunu kaybetti mi?" sorusu sorulmuyordu. Shell fiyat
    botu (20 Ara 2026'da silindi) her koşuda 150 hedeften ~95'ini "Element is
    not visible" ile sessizce atlayıp yine de yüzlerce kayıt döndürüyordu,
    dolayısıyla `success` görünüyordu.
    Sonuç canlıda ölçüldü: Shell'in 1.152 fiyat satırının yalnızca %26'sı
    taze, %36'sı bayat, %38'i bilinmiyor — diğer altı markada bayat SIFIR.

    Kapsama düşükse çıkış kodu 0 KALIR ve koşu 'degraded' işaretlenir.
    Gerekçe: 30 kapsamayla bile yazılan veri doğrudur ve değerlidir; exit 1
    dönmek 9 dakikalık kazımayı yeniden denetip aynı sonucu üretir ve
    pipeline'ı kalıcı kırmızıya boyar. 'degraded', "veri yazıldı ama eksik"
    durumunun kendi adıdır — 'success' yalanı ile 'failed' abartısı arasında.

    --- `source_gone`: "kırık" ile "yok" arasındaki fark ----------------------

    `scraped == 0` iki çok farklı şeyin ortak belirtisidir: parser kırılmıştır
    (KOD sorunu, acil) ya da kaynak ortadan kalkmıştır (ÜRÜN sorunu, kodda
    yapılacak bir şey yok). Bot ikisini ayırt edebiliyorsa — silinen Shell
    fiyat botu `_verify_source` ile ayırt ediyordu — çıkış kodu da ayırt
    etmeli. Yalnızca çalışma anında DOĞRULANMIŞ ikinci durum `EXIT_SOURCE_GONE` döner ve ancak
    `known_outages.py`'de kaydı varsa hoş görülür.
    """
    stations = summary.stations_touched if summary else 0
    prices = summary.prices_touched if summary else 0
    records_line = f"[RECORDS] scraped={scraped} stations={stations} prices={prices}"
    if targets_total:
        records_line += f" targets_ok={targets_ok or 0} targets_total={targets_total}"
    print(records_line)

    if source_gone:
        # Kapsama satırı (0/280) BİLEREK basılır: "hiçbiri tazelenmedi"
        # bilgisi kaynağın ölü olmasından bağımsız olarak doğrudur ve
        # telemetride görünmeye devam etmeli.
        print(
            f"[KAYNAK-YOK] {bot_name}: kaynağa erişilemediği DOĞRULANDI — "
            "hedefler denenmedi. Bu bir parser hatası değil."
        )
        return EXIT_SOURCE_GONE

    if scraped == 0:
        print(
            f"[FAIL] {bot_name}: kaynak 0 kayıt döndürdü — "
            "parser kırık veya site erişilemez."
        )
        return 1

    if summary and summary.not_written_reason:
        print(f"[FAIL] {bot_name}: yazma denenmedi, {summary.not_written_reason}.")
        return 1
    if summary and summary.write_errors:
        print(
            f"[FAIL] {bot_name}: {summary.write_errors} veritabanı yazması düştü — "
            "veri eksik yazıldı."
        )
        return 1

    if summary and summary.missing_fuels:
        print(
            f"[FAIL] {bot_name}: kaynakta hiç {', '.join(summary.missing_fuels)} fiyatı yok — "
            "sütun başlığı değişmiş olabilir. Eldeki fiyatlar korundu."
        )
        return 1

    # Kaynak ayakta ama fiyatına güvenilmiyor: düşmüş sayılır ki yedek_fiyat EPDK bildirimini
    # yazabilsin. LPG'nin ve epdk_bot'un yedeği yok; onlarda kapının kritik alarmı yeter.
    reddedilen = [fuel for fuel in (summary.rejected_fuels if summary else ()) if fuel != "LPG"]
    if reddedilen and bot_name != "epdk_bot.py":
        print(f"[FAIL] {bot_name}: {', '.join(reddedilen)} çapraz doğrulamayı geçemedi, yazılmadı.")
        return 1

    if targets_total:
        coverage = (targets_ok or 0) / targets_total
        threshold = min_target_coverage(bot_name)
        print(f"[COVERAGE] {bot_name}: {coverage:.0%} ({targets_ok}/{targets_total})")
        if coverage < threshold:
            print(
                f"[DEGRADED] {bot_name}: hedef kapsaması %{coverage * 100:.0f} "
                f"< %{threshold * 100:.0f} — veri yazıldı ama eksik."
            )
    return 0


def normalize_scraped_item(item: dict[str, Any], default_brand: str | None = None) -> dict[str, Any] | None:
    brand = normalize_brand(item.get("marka") or item.get("brand") or item.get("istasyon_adi"), default_brand)
    raw_city = item.get("il")
    city = normalize_province(raw_city)
    district = normalize_city(item.get("ilce"))
    # "İLÇE/İL" birleşik geldiyse ilçe tarafını da kurtar (ilce boşsa).
    if not district:
        _, embedded_district = split_province_district(raw_city)
        district = embedded_district
    istanbul_region = istanbul_region_from_city(raw_city)
    if city == "ISTANBUL" and not district and istanbul_region:
        district = istanbul_region
    raw_prices = item.get("fiyatlar") or {}

    prices: dict[str, float] = {}
    if isinstance(raw_prices, dict):
        for fuel_name, raw_price in raw_prices.items():
            fuel = normalize_fuel(fuel_name)
            price = parse_price(raw_price)
            if fuel and price is not None:
                prices[fuel] = price

    if not brand or not city or not prices:
        return None

    # Bütün fiyat kaynakları il ya da ilçe düzeyindedir; istasyon bazlı satır
    # yazılsaydı `_station_targets` onu bütün ile yayardı.
    source = clean_text(item.get("veri_kaynagi"))
    if source not in OFFICIAL_REGIONAL_SOURCES:
        return None

    return {
        "marka": brand,
        "il": city,
        "ilce": district,
        "fiyatlar": prices,
        "veri_kaynagi": source,
    }


def normalize_scraped_data(data: Iterable[dict[str, Any]], default_brand: str | None = None) -> tuple[list[dict[str, Any]], int]:
    valid: list[dict[str, Any]] = []
    skipped = 0
    for item in data:
        normalized = normalize_scraped_item(item, default_brand=default_brand)
        if normalized is None:
            skipped += 1
        else:
            valid.append(normalized)
    return valid, skipped


def normalize_station_inventory_item(item: dict[str, Any], default_brand: str | None = None) -> dict[str, Any] | None:
    brand = normalize_brand(item.get("marka") or item.get("brand") or item.get("istasyon_adi"), default_brand)
    station_name = clean_text(item.get("istasyon_adi") or item.get("isim") or item.get("name"))
    raw_city = item.get("il") or item.get("city")
    city = normalize_province(raw_city)
    district = normalize_city(item.get("ilce") or item.get("district") or item.get("county"))
    if not district:
        _, district = split_province_district(raw_city)
    latitude = parse_coordinate(item.get("enlem") or item.get("lat") or item.get("latitude"), latitude=True)
    longitude = parse_coordinate(item.get("boylam") or item.get("lng") or item.get("longitude"), latitude=False)
    source = clean_text(item.get("veri_kaynagi")) or clean_text(item.get("source"))

    if not brand or not station_name or not city:
        return None
    if latitude is None or longitude is None:
        return None
    if "Fullet Verisi" in station_name:
        return None
    if source not in OFFICIAL_STATION_SOURCES:
        return None

    return {
        "marka": brand,
        "isim": station_name,
        "il": city,
        "ilce": district,
        "adres": clean_text(item.get("adres") or item.get("address")) or None,
        "enlem": latitude,
        "boylam": longitude,
        "veri_kaynagi": source,
        "eslesme_isimleri": [
            name for name in {
                station_name,
                clean_text(item.get("resmi_unvan") or item.get("official_name")),
            } if name
        ],
    }


def normalize_station_inventory_data(
    data: Iterable[dict[str, Any]],
    default_brand: str | None = None,
) -> tuple[list[dict[str, Any]], int]:
    valid: list[dict[str, Any]] = []
    skipped = 0
    for item in data:
        normalized = normalize_station_inventory_item(item, default_brand=default_brand)
        if normalized is None:
            skipped += 1
        else:
            valid.append(normalized)
    return valid, skipped


# İl yedeğinin bir yakıtı yazması için o ilde gereken en az kaynak satırı.
# Gerekçe ve ölçüm: _apply_province_fallback_prices docstring'i (B11).
PROVINCE_FALLBACK_MIN_ROWS = 2


def _apply_province_fallback_prices(
    *,
    normalized: list[dict[str, Any]],
    stations_by_brand_city: dict[tuple[str, str], list[dict[str, Any]]],
    station_updates_by_source: dict[str, set[str]],
    station_fuels: dict[str, set[str]],
    price_rows: list[dict[str, Any]],
    refreshed_at: str,
) -> None:
    """İlçesi beslemede olmayan istasyonlara il medyanı fiyatını yazar.

    --- Sorun (Faz 3 / F3-2) ---------------------------------------------
    Markalar iki farklı granülerlikte fiyat yayınlıyor:

      * Opet/PO/BP/Aytemiz -> İL düzeyinde (`ilce` boş). `_station_targets`'ın
        ilçe filtresi hiç devreye girmiyor, dolayısıyla o ildeki TÜM
        istasyonlar fiyat alıyor.
      * TotalEnergies/TP   -> İLÇE düzeyinde (`county_name`). Bu durumda
        `ilike("ilce", "%X%")` filtresi yalnızca beslemede ADI GEÇEN ilçeleri
        seçiyor; beslemenin kapsamadığı ilçelerdeki istasyonlar HİÇ fiyat
        almıyor.

    Canlı ölçüm: 140 aktif istasyon (TotalEnergies 132, TP 8) uygulamada
    görünür ama kalıcı olarak fiyatsızdı. 137'sinin `il` değeri markanın
    fiyatlı illeri arasındaydı — yani ili tutuyordu, onları kesen ilçe
    filtresiydi.

    --- Neden il medyanı güvenli? ----------------------------------------
    Ölçüldü (TotalEnergies canlı beslemesi, 944 satır): aynı il içinde
    ilçeler arası Motorin farkı **medyan 0,02 TL**, illerin 7'sinde tam
    sıfır. Tek anlamlı sapma K.MARAŞ (1,50 TL). Yani il düzeyinde tek fiyat
    kullanmak bu markalarda gerçeği neredeyse birebir yansıtıyor — üstelik
    diğer dört marka için sistem zaten TAM OLARAK bunu yapıyor.

    Bu bir tahmin üretmek değil, granülerlik farkını eşitlemektir: aksi hâlde
    aynı veri modelinde ilçe yayınlayan marka daha AZ istasyona ulaşıyor.

    --- Tek satır yayılmaz (20 Ara 2026, B11) ----------------------------
    Medyan ancak birden fazla satır varsa "il fiyatı"dır; tek satırın medyanı o
    satırın kendisidir. 15-20 Aralık'ta TotalEnergies'in İstanbul'daki TEK LPG
    satırı (69,64 TL, bozuk) bu yoldan 90 istasyona yayıldı. Oran kontrolü artık
    o satırı atıyor, ama banda sığan ve yine de yanlış bir tek satır aynı
    yoldan yayılabilirdi. Bu yüzden yedek, bir yakıt için ilde en az
    `PROVINCE_FALLBACK_MIN_ROWS` satır yoksa o yakıtı yazmaz; tek satır yalnızca
    kendi ilçesindeki istasyonlara (doğrudan eşleşmeyle) gider.
    Ölçüm (20 Ara, kuru simülasyon): benzin ve motorinde yedeğin yazdığı her
    istasyon (Total 137, TP 56) en az 3 satırın medyanından besleniyordu; kural
    bugün yalnızca Total'ın tek İstanbul LPG satırının yayılmasını kesiyor.
    """
    by_brand_city: dict[tuple[str, str], dict[str, list[float]]] = {}
    source_by_brand: dict[str, str] = {}
    for item in normalized:
        key = (item["marka"], item["il"])
        fuels = by_brand_city.setdefault(key, {})
        for fuel, price in item["fiyatlar"].items():
            fuels.setdefault(fuel, []).append(price)
        source_by_brand[item["marka"]] = item["veri_kaynagi"]

    filled_stations = 0
    filled_rows = 0
    for (brand, city), fuels in by_brand_city.items():
        stations = stations_by_brand_city.get((brand, city), [])
        if not stations:
            continue
        medians = {
            fuel: statistics.median(values)
            for fuel, values in fuels.items()
            if len(values) >= PROVINCE_FALLBACK_MIN_ROWS
        }
        source = source_by_brand.get(brand, "")
        for station in stations:
            station_id = station["id"]
            already = station_fuels.get(station_id, set())
            missing = {f: p for f, p in medians.items() if f not in already}
            if not missing:
                continue
            filled_stations += 1
            station_updates_by_source.setdefault(source, set()).add(station_id)
            station_fuels.setdefault(station_id, set()).update(missing)
            for fuel, price in missing.items():
                filled_rows += 1
                price_rows.append({
                    "istasyon_id": station_id,
                    "yakit_tipi": fuel,
                    "fiyat": price,
                    "son_guncelleme": refreshed_at,
                    "veri_kaynagi": source,
                })

    if filled_stations:
        print(
            f"[IL-MEDYAN] {filled_stations} istasyona {filled_rows} fiyat il "
            "medyanından yazıldı (ilçesi beslemede yok)."
        )


def _prepare_prices(
    data: Iterable[dict[str, Any]],
    default_brand: str | None,
    dry_run: bool | None,
) -> tuple[list[dict[str, Any]], set[str], SaveSummary]:
    """Kazınan fiyatları doğrular ve çapraz doğrulama kapısından geçirir.

    Döner: (yazılacak satırlar, süpürülmeyecek yakıtlar, özet). Yazılacak satır
    yoksa (dry-run, yazma izni yok, kapı her şeyi reddetti) özet koşunun sonucudur.
    """
    normalized, skipped = normalize_scraped_data(data, default_brand=default_brand)
    dry = is_dry_run() if dry_run is None else dry_run
    brands = tuple(sorted({item["marka"] for item in normalized}))
    price_count = sum(len(item["fiyatlar"]) for item in normalized)
    counts = f"{len(normalized)}, prices: {price_count}, skipped: {skipped}, brands: {', '.join(brands) or '-'}"

    if dry:
        print(f"[DRY] Valid items: {counts}")
        return [], set(), SaveSummary(len(normalized), price_count, skipped, brands)

    if not is_write_allowed():
        print("[SAFE] DB write blocked. Set FULLET_ALLOW_DB_WRITE=1 to write live data.")
        print(f"[SAFE] Pending items: {counts}")
        return [], set(), SaveSummary(0, 0, skipped + len(normalized), brands)

    if not supabase:
        print("[WARN] Supabase env values are missing. Nothing was written.")
        return [], set(), SaveSummary(skipped_items=skipped)

    # Çapraz doğrulama kapısı (yol haritası S1-4) — bkz. sanity_gate.py
    try:
        kept, rejected_fuels = _apply_sanity_gate_for_brands(normalized)
    except ReferansOkunamadi:
        return [], set(), SaveSummary(
            skipped_items=skipped + len(normalized),
            not_written_reason="çapraz doğrulama için diğer markaların fiyatları okunamadı",
        )
    skipped += len(normalized) - len(kept)
    if not kept:
        print("[WARN] Çapraz doğrulama sonrası yazılacak veri kalmadı.")
    eksik = _kaynakta_olmayan_yakitlar(normalized)
    return kept, rejected_fuels | eksik, SaveSummary(
        skipped_items=skipped, missing_fuels=tuple(sorted(eksik)), rejected_fuels=tuple(sorted(rejected_fuels)))


def _kaynakta_olmayan_yakitlar(items: list[dict[str, Any]]) -> set[str]:
    """Markanın bu koşuda hiçbir satırda bulunmayan, beklenen yakıtları.

    Bir ilde eksik yakıt olağandır; hiçbir ilde olmaması kaynaktaki sütunun
    okunamadığını gösterir. Süpürge bu yakıta dokunmaz: dokunsaydı başlığı değişen
    tek sütun, markanın bütün istasyonlarında sağlam fiyatları gizlerdi.
    """
    gelen: dict[str, set[str]] = {}
    for item in items:
        gelen.setdefault(item["marka"], set()).update(item["fiyatlar"])
    return {yakit for marka, yakitlar in gelen.items()
            for yakit in EXPECTED_FUELS.get(marka, ()) if yakit not in yakitlar}


def _sweep_unreported_fuels(
    station_fuels: dict[str, set[str]],
    rejected_fuels: set[str],
) -> tuple[int, int]:
    """Bu koşuda fiyatı gelmeyen yakıtları unknown yapar; (değişen satır, düşen yazma) döner.

    `rejected_fuels` süpürülmez: kapının reddettikleri ve markanın kaynağında hiç
    bulunmayanlar. Kapının reddettiği yakıt "raporlanmadı" sayılmaz: reddetmek "bu değere
    güvenmiyorum" demektir, "bu istasyonda bu yakıt yok" demek değildir. Muaf
    tutulmazsa kapı, koruması gereken sağlam fiyatları unknown'a çevirirdi.
    """
    swept = write_errors = 0
    for fuel in CANONICAL_FUELS:
        if fuel in rejected_fuels:
            continue
        unreported = [station_id for station_id, fuels in station_fuels.items() if fuel not in fuels]
        for batch in _chunks(unreported, 500):
            try:
                response = (
                    supabase.table("fiyatlar")
                    .update({"price_status": "unknown"})
                    .in_("istasyon_id", batch)
                    .eq("yakit_tipi", fuel)
                    .neq("price_status", "unknown")
                    .execute()
                )
                swept += len(response.data or [])
            except Exception as exc:
                write_errors += 1
                print(f"[WARN] unknown price status update failed for {fuel}: {exc}")
    return swept, write_errors


def save_regional_prices_to_supabase(
    data: Iterable[dict[str, Any]],
    *,
    default_brand: str | None = None,
    dry_run: bool | None = None,
) -> SaveSummary:
    normalized, rejected_fuels, summary = _prepare_prices(data, default_brand, dry_run)
    if not normalized:
        return summary

    refreshed_at = datetime.now(timezone.utc).isoformat()
    stations_by_brand_city = _load_brand_stations(item["marka"] for item in normalized)
    station_updates_by_source: dict[str, set[str]] = {}
    station_fuels: dict[str, set[str]] = {}
    price_rows: list[dict[str, Any]] = []
    brands_touched: set[str] = set()

    for item in normalized:
        targets = _regional_targets_from_loaded(item, stations_by_brand_city)
        if not targets:
            continue
        source = item["veri_kaynagi"]
        fuels = set(item["fiyatlar"])
        for target in targets:
            station_id = target["id"]
            station_updates_by_source.setdefault(source, set()).add(station_id)
            station_fuels.setdefault(station_id, set()).update(fuels)
            brands_touched.add(item["marka"])
            for fuel, price in item["fiyatlar"].items():
                price_rows.append({
                    "istasyon_id": station_id,
                    "yakit_tipi": fuel,
                    "fiyat": price,
                    "son_guncelleme": refreshed_at,
                    "veri_kaynagi": source,
                })

    _apply_province_fallback_prices(
        normalized=normalized,
        stations_by_brand_city=stations_by_brand_city,
        station_updates_by_source=station_updates_by_source,
        station_fuels=station_fuels,
        price_rows=price_rows,
        refreshed_at=refreshed_at,
    )

    for source, station_ids in station_updates_by_source.items():
        for batch in _chunks(sorted(station_ids), 500):
            supabase.table("istasyonlar").update({
                "veri_kaynagi": source,
                "aktif": True,
                "guncellenme_tarihi": refreshed_at,
            }).in_("id", batch).execute()

    prices_touched = _bulk_upsert_prices(price_rows)
    swept, write_errors = _sweep_unreported_fuels(station_fuels, rejected_fuels)
    prices_touched += swept

    stations_touched = len(station_fuels)
    print(f"[OK] {stations_touched} stations and {prices_touched} prices processed. Skipped: {summary.skipped_items}.")
    return SaveSummary(
        stations_touched=stations_touched,
        prices_touched=prices_touched,
        skipped_items=summary.skipped_items,
        brands=tuple(sorted(brands_touched)),
        write_errors=write_errors,
        missing_fuels=summary.missing_fuels,
        rejected_fuels=summary.rejected_fuels,
    )


def save_to_supabase(
    data: Iterable[dict[str, Any]],
    *,
    default_brand: str | None = None,
    dry_run: bool | None = None,
) -> SaveSummary:
    normalized, rejected_fuels, summary = _prepare_prices(data, default_brand, dry_run)
    if not normalized:
        return summary

    skipped = summary.skipped_items
    write_errors = 0
    stations_touched = 0
    prices_touched = 0
    brands_touched: set[str] = set()
    station_fuels: dict[str, set[str]] = {}

    for item in normalized:
        try:
            targets = _station_targets(item)
            station_ids = [target["id"] for target in targets]
            refreshed_at = datetime.now(timezone.utc).isoformat()

            fuels = set(item["fiyatlar"])
            for station_id in station_ids:
                station_fuels.setdefault(station_id, set()).update(fuels)

            price_rows = [
                {
                    "istasyon_id": station_id,
                    "yakit_tipi": fuel,
                    "fiyat": price,
                    "son_guncelleme": refreshed_at,
                    "veri_kaynagi": item["veri_kaynagi"],
                }
                for station_id in station_ids
                for fuel, price in item["fiyatlar"].items()
            ]
            prices_touched += _bulk_upsert_prices(price_rows)
            stations_touched += len(station_ids)
            if station_ids:
                brands_touched.add(item["marka"])
        except Exception as exc:
            skipped += 1
            write_errors += 1
            print(f"[WARN] DB write skipped for {item['marka']} {item['il']} {item['ilce']}: {exc}")

    swept, sweep_errors = _sweep_unreported_fuels(station_fuels, rejected_fuels)
    prices_touched += swept

    print(f"[OK] {stations_touched} stations and {prices_touched} prices processed. Skipped: {skipped}.")
    return SaveSummary(
        stations_touched=stations_touched,
        prices_touched=prices_touched,
        skipped_items=skipped,
        brands=tuple(sorted(brands_touched)),
        write_errors=write_errors + sweep_errors,
        missing_fuels=summary.missing_fuels,
        rejected_fuels=summary.rejected_fuels,
    )


def save_station_inventory_to_supabase(
    data: Iterable[dict[str, Any]],
    *,
    default_brand: str | None = None,
    dry_run: bool | None = None,
) -> SaveSummary:
    normalized, skipped = normalize_station_inventory_data(data, default_brand=default_brand)
    dry = is_dry_run() if dry_run is None else dry_run
    brands = sorted({item["marka"] for item in normalized})

    if dry:
        print(f"[DRY] Valid official station rows: {len(normalized)}, skipped: {skipped}, brands: {', '.join(brands) or '-'}")
        return SaveSummary(len(normalized), 0, skipped, tuple(brands))

    if not is_write_allowed():
        print("[SAFE] DB write blocked. Set FULLET_ALLOW_DB_WRITE=1 to write live station inventory.")
        print(f"[SAFE] Pending official station rows: {len(normalized)}, skipped: {skipped}, brands: {', '.join(brands) or '-'}")
        return SaveSummary(0, 0, skipped + len(normalized), tuple(brands))

    if not supabase:
        print("[WARN] Supabase env values are missing. Nothing was written.")
        return SaveSummary(0, 0, skipped, ())

    try:
        stations_touched = _bulk_write_station_inventory(normalized)
    except Exception as exc:
        print(f"[WARN] Station inventory bulk write failed: {exc}")
        return SaveSummary(skipped_items=skipped + len(normalized), write_errors=1)

    print(f"[OK] {stations_touched} official station inventory rows processed. Skipped: {skipped}.")
    return SaveSummary(stations_touched, 0, skipped, tuple(brands))
