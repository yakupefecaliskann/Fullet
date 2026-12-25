"""Opet resmi istasyon envanteri botu (F4-1).

Kaynak: Opet'in kendi istasyon bulucu API'si.
  POST https://api.opet.com.tr/api/stations/v2   -> 1.246 istasyon
  (GET 401 doner; endpoint FindStation.js web component'inden cikarildi)

Donen kayit tam donanimli: ticari unvan, tam adres, il, ilce, koordinat.
Olculdu (4 Agustos 2026): koordinatsiz 0, isimsiz 0, adressiz 0, ilsiz 0.

--- KARANTINA KURALI — bu botun en onemli kismi -----------------------------

Envanter yazma yolu (`_bulk_write_station_inventory`) 75 m yaricapli
`StationProximityIndex` kullanir: 75 m icinde eslesen kaydi GUNCELLER,
eslesmeyeni EKLER. Bu ikili karar bizim icin yeterli degil.

F4-0 olcumu (canli, 4 Agustos 2026) sunu gosterdi:

    <75 m      387 kayit  -> mevcut kayitla ayni, guncellenecek
    75-250 m    13 kayit  -> SUPHELI
    250m-1km    61 kayit  -> SUPHELI
    >1 km      785 kayit  -> kesinlikle yeni istasyon

Ortadaki 74 kayit belirsiz. Ornekler acikca ayni istasyonu gosteriyor:

    82 m   API 'PURLU OTOMOTIV...'   <-> canli 'Opet Isparta Merkez'
    107 m  API 'MOBIPA MOBILYA...'   <-> canli 'Opet Inegol'

Eski kayitlarin koordinati kaba (ilce merkezine yuvarlanmis); API'ninki kesin.
Bunlari korlemesine eklemek 74 kopya uretirdi. 75 m yaricapini buyutmek ise
`ProximityIdentityTest`'in korudugu ayrimi bozardi: "75-150 m bandi KASTEN
birlestirilmez — 'YAGLI BATI'/'YAGLI DOGU' gibi yol ayriminin iki yanindaki
AYRI istasyonlar oradadir."

Cozum: supheli bandi HIC GONDERME. Bot yalnizca iki uc grubu yazar:
kesin ayni (<75 m, guncellenir) ve kesin farkli (>1 km, eklenir). Aradaki
belirsizlik karantinada raporlanir ve F4-2'de elle karara baglanir.
Belirsizlikte kopya uretmektense istasyon eklememek yeglenir.

--- ERISIM (25 Aralik 2026) ---------------------------------------------------

API, GitHub sunucularindan gelen istegi 403 ile reddediyor. Red dolanilmaz:
bot 403'te EXIT_SOURCE_GONE doner ve known_outages.py kaydi sayesinde kosu
kirmizi olmaz. Kayitli istasyonlar ve fiyatlari etkilenmez (fiyat EPDK'dan);
yalnizca yeni acilan istasyonlar eklenmez. Bot her pazar yeniden yoklar.
"""
from __future__ import annotations

import sys
from datetime import datetime

import requests

from http_utils import HTTP

from db_utils import finish_bot_run, save_station_inventory_to_supabase
from station_inventory_common import suzgecten_gecir

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass

API_URL = "https://api.opet.com.tr/api/stations/v2"
SOURCE = "api.opet.com.tr/api/stations/v2"
BRAND = "Opet"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Fullet official station inventory)",
    "Accept": "application/json",
    "Origin": "https://www.opet.com.tr",
    "Referer": "https://www.opet.com.tr/benzin-istasyonu-arama",
}


class ErisimReddedildi(Exception):
    """API istegi 403 ile reddetti: kaynak ayakta ama bu sunucuya kapali."""


def _fetch_stations():
    response = HTTP.post(API_URL, headers=HEADERS, json={}, timeout=(5, 60))
    if response.status_code == requests.codes.forbidden:
        raise ErisimReddedildi(f"{API_URL}: HTTP 403")
    response.raise_for_status()
    rows = response.json()
    if not isinstance(rows, list):
        raise ValueError(f"Beklenmeyen govde tipi: {type(rows).__name__}")
    return rows


def scrape_data():
    print(f"[{datetime.now().strftime('%H:%M:%S')}] Opet station bot started.")
    try:
        rows = _fetch_stations()
    except ErisimReddedildi:
        raise
    except Exception as exc:
        print(f"[WARN] Opet station scrape failed: {exc}")
        return [], 0

    return suzgecten_gecir(({
        "marka": BRAND,
        "istasyon_adi": row.get("name"),
        "resmi_unvan": row.get("name"),
        "il": row.get("province"),
        "ilce": row.get("district"),
        "adres": row.get("address"),
        "enlem": row.get("latitude"),
        "boylam": row.get("longitude"),
        "veri_kaynagi": SOURCE,
    } for row in rows), BRAND)


def main() -> int:
    start_time = datetime.now()
    try:
        data, quarantined = scrape_data()
    except ErisimReddedildi as exc:
        print(f"[WARN] Opet station API erisimi reddetti: {exc}")
        return finish_bot_run("opet_station_bot.py", scraped=0, source_gone=True)
    print(f"[INFO] Opet official station rows fetched: {len(data)} "
          f"(karantina: {quarantined})")
    summary = save_station_inventory_to_supabase(data, default_brand=BRAND)
    print(f"[OK] Opet station bot finished in "
          f"{(datetime.now() - start_time).total_seconds():.1f}s.")
    return finish_bot_run("opet_station_bot.py", scraped=len(data), summary=summary)


if __name__ == "__main__":
    raise SystemExit(main())
