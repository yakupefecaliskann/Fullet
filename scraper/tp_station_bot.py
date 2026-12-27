import sys
from datetime import datetime

from http_utils import HTTP

from station_inventory_common import envanteri_isle

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass

BASE_URL = "https://www.tppd.com.tr"
SOURCE = "www.tppd.com.tr/tr/stationmaplist"
BRAND = "Türkiye Petrolleri"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Fullet official station inventory)",
    "Referer": "https://www.tppd.com.tr/istasyonlar",
}


def scrape_data():
    print(f"[{datetime.now().strftime('%H:%M:%S')}] Turkiye Petrolleri station bot started.")
    scraped_data = []

    try:
        response = HTTP.get(
            f"{BASE_URL}/tr/stationmaplist",
            params={"cityID": 0},
            headers=HEADERS,
            timeout=(5, 30),
        )
        response.raise_for_status()
        rows = response.json()

        for row in rows:
            scraped_data.append({
                "marka": BRAND,
                "istasyon_adi": row.get("StationName"),
                "il": row.get("CityName"),
                "ilce": row.get("County"),
                "adres": row.get("Address"),
                "enlem": row.get("Lat"),
                "boylam": row.get("Lng"),
                "veri_kaynagi": SOURCE,
            })
    except Exception as exc:
        print(f"[WARN] Turkiye Petrolleri station scrape failed: {exc}")

    return scraped_data


if __name__ == "__main__":
    raise SystemExit(envanteri_isle(scrape_data(), BRAND, "tp_station_bot.py"))
