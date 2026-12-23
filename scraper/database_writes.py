from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Iterable

from config import (
    supabase,
    OFFICIAL_STATION_SOURCES,
)
from freshness import needs_verification_write, now_utc
from matching import (
    StationProximityIndex,
    _regional_targets_from_loaded,  # db_utils buradan alıyor — kullanılıyor
    match_station_inventory,
)
from normalization import (
    clean_text,
    normalize_city,
    normalize_province,
    split_province_district,
)
from sayfalama import tum_satirlar

def _chunks(items: list[Any], size: int = 100) -> Iterable[list[Any]]:
    for index in range(0, len(items), size):
        yield items[index:index + size]

def _bulk_upsert_prices(rows: list[dict[str, Any]]) -> int:
    """Fiyatları yazar ve doğrulama izini (`son_dogrulama`) günceller.

    İki ayrı yazma yolu vardır — bu ayrım `son_guncelleme` semantiğini korur:

      * **Değişen/yeni fiyat** -> tam upsert. `son_guncelleme` ilerler
        (trigger `log_fiyat_degisimi` fiyat_gecmisi'ne kayıt düşer; önceki
        durum `unknown` ise düşmez, bkz. migration 20261221120000).
      * **Değişmemiş fiyat** -> yalnızca `son_dogrulama` + `price_status`
        güncellenir. `fiyat` alanına dokunulmadığı için trigger tetiklenmez ve
        "son değişim zamanı" bozulmaz.

    Eski kod değişmemiş fiyatları TAMAMEN atlıyordu (veya 24 saati aşınca
    `son_guncelleme`'yi sahte biçimde ilerletiyordu). Atlanan satır "bu fiyatı
    bugün doğruladık" bilgisini kaybettiriyor, 12 saatlik pg_cron eşiği de
    doğru fiyatı bayat işaretliyordu (bkz. freshness.py).
    """
    assert supabase is not None
    if not rows:
        return 0

    deduped_rows = {
        (row["istasyon_id"], row["yakit_tipi"]): row
        for row in rows
    }
    unique_rows = list(deduped_rows.values())

    # Fiyatın KAPSAMINI kaynağından türet (4 Ağustos 2026 şeffaflık kararı).
    # Tek noktada yapılır: price_rows üç ayrı yerde kuruluyor ve hepsinin
    # `veri_kaynagi`'si var, ama hiçbiri kapsamı bilmiyor.
    #
    # Bugün canlıdaki 6.718 satırın tamamı `regional` — ölçüldü: Ankara'daki
    # 86 Shell istasyonu tek fiyat gösteriyor. Uygulama bu alanı okuyup
    # kullanıcıya "il geneli ilan fiyatı" diye bildirir; sahte istasyon-bazlı
    # kesinlik iddia etmemek için var.
    for row in unique_rows:
        row["fiyat_kapsami"] = (
            "station" if row.get("veri_kaynagi") in OFFICIAL_STATION_SOURCES
            else "regional"
        )

    station_ids = list(set(row["istasyon_id"] for row in unique_rows))
    existing_prices = {}

    # Fetch existing prices for zero-cost diffing
    for batch in _chunks(station_ids, 200):
        # Okunamazsa hata yukarı çıkar: "mevcut fiyat yok" sayılsaydı her satır yeni
        # sanılır ve değişmemiş fiyatların `son_guncelleme`'si ilerlerdi.
        res = (
            supabase.table("fiyatlar")
            .select(
                "istasyon_id, yakit_tipi, fiyat, price_status, "
                "son_guncelleme, son_dogrulama"
            )
            .in_("istasyon_id", batch)
            .execute()
        )
        for r in (res.data or []):
            existing_prices[(r["istasyon_id"], r["yakit_tipi"])] = r

    reference = now_utc()
    verified_at = reference.isoformat()
    rows_to_upsert: list[dict[str, Any]] = []
    # (yakit_tipi -> istasyon_id listesi): fiyatı değişmemiş, yalnızca
    # doğrulama izi güncellenecek satırlar.
    confirm_by_fuel: dict[str, list[str]] = {}

    for row in unique_rows:
        key = (row["istasyon_id"], row["yakit_tipi"])
        existing = existing_prices.get(key)
        row["son_dogrulama"] = verified_at

        if not existing:
            row["price_status"] = "fresh"
            rows_to_upsert.append(row)
            continue

        price_changed = float(existing.get("fiyat", 0)) != float(row.get("fiyat", 0))
        if price_changed:
            row["price_status"] = "fresh"
            rows_to_upsert.append(row)
            continue

        # Fiyat aynı: tam satır yazmaya gerek yok, doğrulama izi yeterli.
        if needs_verification_write(
            existing.get("son_dogrulama") or existing.get("son_guncelleme"),
            existing.get("price_status"),
            reference=reference,
        ):
            confirm_by_fuel.setdefault(row["yakit_tipi"], []).append(row["istasyon_id"])

    written = _write_price_rows(rows_to_upsert)
    written += _confirm_unchanged_prices(confirm_by_fuel, verified_at)
    return written


def _write_price_rows(rows_to_upsert: list[dict[str, Any]]) -> int:
    for batch in _chunks(rows_to_upsert, 500):
        supabase.table("fiyatlar").upsert(batch, on_conflict="istasyon_id,yakit_tipi").execute()
    return len(rows_to_upsert)


def _confirm_unchanged_prices(
    confirm_by_fuel: dict[str, list[str]],
    verified_at: str,
) -> int:
    """Fiyatı değişmemiş satırlarda yalnızca doğrulama izini günceller.

    `fiyat` yazılmadığı için `log_fiyat_degisimi` trigger'ı tetiklenmez —
    fiyat_gecmisi'ne sahte değişim kaydı düşmez ve `son_guncelleme` korunur.
    """
    confirmed = 0
    for fuel, station_ids in confirm_by_fuel.items():
        for batch in _chunks(sorted(set(station_ids)), 500):
            supabase.table("fiyatlar").update({
                "son_dogrulama": verified_at,
                "price_status": "fresh",
            }).in_("istasyon_id", batch).eq("yakit_tipi", fuel).execute()
            confirmed += len(batch)
    return confirmed


def _bulk_write_station_inventory(items: list[dict[str, Any]]) -> int:
    assert supabase is not None
    if not items:
        return 0

    # Girdideki BİREBİR aynı kayıtları teke indirir. Yakın-ama-aynı-değil
    # koordinatlar burada KASTEN elenmez; onları yakınlık eşleştirmesi (mevcut
    # kayıtlara karşı) ve `batch_proximity` (parti içi) çözer. Burada
    # yuvarlanmış kova kullanmak, 11 m'lik kova sınırına düşen gerçek
    # istasyonları sessizce yutardı.
    unique_items = list({
        (clean_text(item["marka"]), item["enlem"], item["boylam"]): item
        for item in items
    }.values())

    now = datetime.now(timezone.utc).isoformat()
    updates_by_id: dict[str, dict[str, Any]] = {}
    inserts: list[dict[str, Any]] = []
    # Partinin KENDİ içindeki yakın kopyalar da aynı yakınlık kuralıyla elenir.
    batch_proximity = StationProximityIndex()

    for item, existing in match_station_inventory(unique_items):
        payload = {
            "marka": item["marka"],
            "isim": item["isim"],
            "il": item["il"],
            "ilce": item["ilce"],
            "adres": item.get("adres"),
            "enlem": item["enlem"],
            "boylam": item["boylam"],
            "veri_kaynagi": item["veri_kaynagi"],
            "aktif": True,
            "guncellenme_tarihi": now,
        }
        if existing is not None:
            # BOŞ DEĞER BİLİNENİ SİLMEZ. Envanter beslemesi il/ilçeyi her
            # istasyon için çözemiyor: Shell'in merkez ilçe adresleri yalnızca
            # il adını taşıyor ("..., 02000, ADIYAMAN, TR"). Bu satırları
            # koşulsuz yazmak, fiyat botunun doğru yazdığı ilçeyi siler ve
            # istasyon ilçe bazlı fiyat eşleşmesinden düşer (canlıda 4 kayıt,
            # 25.08.2026). Yazma yolu ekleme/güncelleme yapar, ALAN SİLMEZ.
            for field in ("il", "ilce", "adres"):
                payload[field] = clean_text(payload[field]) or existing.get(field)

            # `visibility_status` KASTEN yazılmıyor. Eskiden burada koşulsuz
            # "low_priority" vardı ve envanter botu her koştuğunda dokunduğu
            # her istasyonu — fiyatı taze olsa bile — `visible`'dan düşürüyordu
            # (canlıda 1.052 satır). Görünürlüğün tek sahibi artık fiyat
            # durumundan türeten pg_cron kuralı (JOB 5).
            updates_by_id[existing["id"]] = {"id": existing["id"], **payload}
        elif not batch_proximity.find(item["marka"], item["enlem"], item["boylam"]):
            batch_proximity.add(item["marka"], item["enlem"], item["boylam"], "yeni")
            inserts.append({
                **payload,
                # Yeni keşfedilen istasyonun HENÜZ fiyatı yok; "Yok" yazan bir
                # pin göstermektense gizli başlar. İlk fiyat geldiğinde JOB 5
                # onu bir saat içinde `visible`'a çıkarır.
                "visibility_status": "hidden",
                "olusturulma_tarihi": now,
            })

    for batch in _chunks(list(updates_by_id.values()), 500):
        supabase.table("istasyonlar").upsert(batch, on_conflict="id").execute()
    for batch in _chunks(inserts, 500):
        supabase.table("istasyonlar").insert(batch).execute()

    return len(updates_by_id) + len(inserts)


def _load_brand_stations(brands: Iterable[str]) -> dict[tuple[str, str], list[dict[str, Any]]]:
    assert supabase is not None
    stations_by_brand_city: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for brand in sorted(set(brands)):
        for row in tum_satirlar(
            lambda: supabase.table("istasyonlar")
            .select("id,marka,isim,il,ilce,enlem,boylam")
            .eq("marka", brand)
            .not_.ilike("isim", "%Fullet Verisi%")
        ):
            # DB'de "İLÇE/İL" birleşik yazılmış satırlar var; il tarafını
            # ayıklamazsak bu istasyonlar hiçbir bölgesel eşleşmeye
            # girmez (canlı: 20 satır, 0 taze fiyat).
            normalized_city = normalize_province(row.get("il"))
            normalized_district = normalize_city(row.get("ilce"))
            if not normalized_district:
                _, normalized_district = split_province_district(row.get("il"))
            row["_normalized_city"] = normalized_city
            row["_normalized_district"] = normalized_district
            stations_by_brand_city.setdefault((brand, normalized_city), []).append(row)
    return stations_by_brand_city
