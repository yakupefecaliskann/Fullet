from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Iterable

from config import supabase, ISTANBUL_REGION_DISTRICTS
from normalization import (
    _station_district_in_istanbul_region,
    clean_text,
    normalize_city,
    parse_coordinate,
)
from sayfalama import tum_satirlar


def _haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    R = 6371.0 # Earth radius in km
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


def _station_targets(item: dict[str, Any]) -> list[dict[str, Any]]:
    """İl (ya da ilçe) fiyatının yazılacağı istasyonlar; hepsini görünür yapar."""
    assert supabase is not None
    brand = item["marka"]
    city = item["il"]
    district = item["ilce"]
    istanbul_region = city == "ISTANBUL" and district in ISTANBUL_REGION_DISTRICTS

    query = (
        supabase.table("istasyonlar")
        .select("id,isim,ilce")
        .eq("marka", brand)
        .eq("il", city)
        .not_.ilike("isim", "%Fullet Verisi%")
    )
    if district and not istanbul_region:
        query = query.ilike("ilce", f"%{district}%")
    targets = query.execute().data or []
    if istanbul_region:
        targets = [
            target
            for target in targets
            if _station_district_in_istanbul_region(target.get("ilce"), district)
        ]
    if targets:
        station_ids = [target["id"] for target in targets]
        from database_writes import _chunks
        for batch in _chunks(station_ids):
            # Görünürlük yazılmaz: sahibi JOB 5'tir. Burada `visible` yazılsaydı kapanmış
            # istasyon her fiyat koşusunda bir saatliğine geri açılırdı.
            supabase.table("istasyonlar").update({
                "veri_kaynagi": item["veri_kaynagi"],
                "aktif": True, # Keep for backward compatibility
                "guncellenme_tarihi": datetime.now(timezone.utc).isoformat(),
            }).in_("id", batch).execute()
    return targets


# --- İstasyon kimliği: yakınlık eşleştirmesi ---------------------------------
#
# Eski `_station_inventory_coord_key` bir KOVA idi: (marka, il, ilce,
# round(lat,4), round(lon,4)). `round(...,4)` ≈ 11 m, dolayısıyla aynı fiziksel
# istasyonun 12 m farkla kaydedilmiş iki sürümü FARKLI kovalara düşüp "ayrı
# istasyon" sayılıyordu. Canlı ölçüm (3 Ağu 2026): 100 aktif kopya çifti,
# aralarındaki mesafeler 0–12 m; 98'inde ikisinde de fiyat vardı (bölünmüş
# veri), 6'sı aynı yakıtta FARKLI fiyat gösteriyordu. Kaynak dağılımı suçu
# gösterdi: 66 çift Shell'in fiyat botunun KENDİSİYLE çakışmasıydı.
#
# İkinci kusur: anahtarda `il`/`ilce` vardı. Aynı istasyon bir koşuda
# ilce='' , diğerinde ilce='ÇEKMEKÖY' ile gelince yine kopya üretiliyordu.
# İdari alanlar bu veri setinde güvenilir değil (bkz. Faz 3 taban ölçümü);
# kimlik yalnızca MARKA + KONUM olmalı.
STATION_MATCH_RADIUS_METERS = 75.0

# Konumu tutmayan kayıt adıyla ancak bu kadar yakında aranır. Ad tek başına kimlik
# değildir: aynı şirket aynı ilçede birden çok istasyon işletir (Aralık 2026: canlıda
# 24 Opet çifti, en uzağı 31,7 km arayla). Ad konumdan önce geldiği için böyle iki
# istasyon tek kayda düşüyor, `unique_isim_ilce_adres` kısıtı da bütün partiyi
# reddediyordu: Opet envanteri Ağustos-Aralık 2026 arasında hiç yazılamadı.
NAME_MATCH_RADIUS_METERS = 1000.0

# Hücre kenarı yarıçaptan büyük seçilir ve 3x3 komşuluk taranır; böylece kova
# SINIRINDA duran çiftler de bulunur (kova-eşitliğinin asıl kırıldığı yer).
_PROXIMITY_CELL_DEGREES = 0.01  # kuzey-güney ~1,1 km, doğu-batı ~0,85 km


class StationProximityIndex:
    """Marka + konuma göre "bu istasyonu zaten tanıyor muyuz?" indeksi."""

    def __init__(self, radius_meters: float = STATION_MATCH_RADIUS_METERS) -> None:
        self._radius_km = radius_meters / 1000.0
        # Türkiye'nin en kuzeyinde bir boylam derecesi ~82 km'dir.
        self._cell_degrees = max(_PROXIMITY_CELL_DEGREES, self._radius_km / 80)
        self._cells: dict[tuple[str, int, int], list[tuple[float, float, str]]] = {}

    def _cell(self, latitude: float, longitude: float) -> tuple[int, int]:
        return (
            int(math.floor(latitude / self._cell_degrees)),
            int(math.floor(longitude / self._cell_degrees)),
        )

    def add(self, brand: Any, latitude: float, longitude: float, station_id: str) -> None:
        row, col = self._cell(latitude, longitude)
        self._cells.setdefault((clean_text(brand), row, col), []).append(
            (latitude, longitude, station_id)
        )

    def find(self, brand: Any, latitude: float, longitude: float) -> str | None:
        """Yarıçap içindeki EN YAKIN istasyonun id'si (yoksa None)."""
        brand_key = clean_text(brand)
        row, col = self._cell(latitude, longitude)
        best_id: str | None = None
        best_distance = self._radius_km
        for drow in (-1, 0, 1):
            for dcol in (-1, 0, 1):
                for other_lat, other_lon, station_id in self._cells.get(
                    (brand_key, row + drow, col + dcol), ()
                ):
                    distance = _haversine(latitude, longitude, other_lat, other_lon)
                    if distance <= best_distance:
                        best_distance = distance
                        best_id = station_id
        return best_id


def station_coordinates(item: dict[str, Any]) -> tuple[float, float] | None:
    latitude = parse_coordinate(item.get("enlem"), latitude=True)
    longitude = parse_coordinate(item.get("boylam"), latitude=False)
    if latitude is None or longitude is None:
        return None
    return latitude, longitude


def _name_keys(row: dict[str, Any], names: Iterable[Any]) -> set[tuple[str, str, str, str]]:
    return {
        (clean_text(row.get("marka")), clean_text(name),
         normalize_city(row.get("il")), normalize_city(row.get("ilce")))
        for name in names
    }


def match_station_inventory(
    items: list[dict[str, Any]],
) -> list[tuple[dict[str, Any], dict[str, Any] | None]]:
    """Kaynaktaki her istasyonu veritabanındaki kaydıyla eşler; yeni istasyonda kayıt None.

    Önce bütün istasyonlar konumla eşlenir (aynı marka + <=75 m), sonra kalanlar
    adla. Adla eşleşen kayıt başka bir istasyona konumla eşlenmemiş ve ya
    konumsuz ya da NAME_MATCH_RADIUS_METERS içinde olmalıdır. Adresi de aynıysa
    uzaklığa bakılmaz: kaynak konumu düzeltmiştir. Yeni istasyon sayılsaydı
    `unique_isim_ilce_adres` markanın bütün yeni istasyonlarını reddederdi. Adres boşsa
    aynı istasyon olduğu bilinemez; kısıt boş adresleri eşit saydığı için o parti
    reddedilir, bot düşer ve alarm açılır (yanlış istasyon taşınmaz).
    """
    assert supabase is not None
    existing_by_id: dict[str, dict[str, Any]] = {}
    existing_by_name: dict[tuple[str, str, str, str], list[dict[str, Any]]] = {}
    proximity = StationProximityIndex()
    for brand in sorted({item["marka"] for item in items}):
        for row in tum_satirlar(
            lambda: supabase.table("istasyonlar")
            .select("id,marka,isim,il,ilce,adres,enlem,boylam")
            .eq("marka", brand)
        ):
            existing_by_id[row["id"]] = row
            for key in _name_keys(row, [row.get("isim")]):
                existing_by_name.setdefault(key, []).append(row)
            coordinates = station_coordinates(row)
            if coordinates is not None:
                proximity.add(brand, *coordinates, row["id"])

    matched_ids = [proximity.find(item["marka"], item["enlem"], item["boylam"]) for item in items]
    taken = {station_id for station_id in matched_ids if station_id is not None}
    result = []
    for item, station_id in zip(items, matched_ids):
        if station_id is None:
            candidates: list[tuple[float, str]] = []
            for key in _name_keys(item, [item["isim"], *item.get("eslesme_isimleri", ())]):
                for row in existing_by_name.get(key, ()):
                    coordinates = station_coordinates(row)
                    distance = (
                        _haversine(item["enlem"], item["boylam"], *coordinates) * 1000
                        if coordinates is not None
                        else NAME_MATCH_RADIUS_METERS
                    )
                    address = clean_text(item.get("adres"))
                    if address and address == clean_text(row.get("adres")):
                        distance = 0.0
                    if row["id"] not in taken and distance <= NAME_MATCH_RADIUS_METERS:
                        candidates.append((distance, row["id"]))
            if candidates:
                station_id = min(candidates)[1]
                taken.add(station_id)
        result.append((item, existing_by_id.get(station_id)))
    return result


def _regional_targets_from_loaded(
    item: dict[str, Any],
    stations_by_brand_city: dict[tuple[str, str], list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    targets = stations_by_brand_city.get((item["marka"], item["il"]), [])
    district = item.get("ilce")
    if item["il"] == "ISTANBUL" and district in ISTANBUL_REGION_DISTRICTS:
        return [
            target
            for target in targets
            if _station_district_in_istanbul_region(target.get("ilce"), district)
        ]
    if district:
        return [
            target
            for target in targets
            if district in clean_text(target.get("_normalized_district"))
        ]
    return targets
