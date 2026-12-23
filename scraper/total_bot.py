import sys
from datetime import datetime

from http_utils import HTTP, scrape_targets

from db_utils import finish_bot_run, parse_price, save_regional_prices_to_supabase

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass

API_BASE = "https://apimobile.guzelenerji.com.tr"
SOURCE = "apimobile.guzelenerji.com.tr/exapi/fuel_prices"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Fullet fuel price monitor)",
    "Origin": "https://akaryakitfiyatlari.totalenergiesistasyonlari.com.tr",
    "Referer": "https://akaryakitfiyatlari.totalenergiesistasyonlari.com.tr/",
}


def _get_json(path):
    response = HTTP.get(f"{API_BASE}{path}", headers=HEADERS, timeout=(5, 30))
    response.raise_for_status()
    return response.json()


def _scrape_city(city):
    parsed = []
    for row in _get_json(f"/exapi/fuel_prices/{city['city_id']}"):
        prices = {
            "Kursunsuz 95": parse_price(row.get("kursunsuz_95_excellium_95")),
            "Motorin": parse_price(row.get("motorin")),
            "LPG": parse_price(row.get("otogaz")),
        }
        prices = {fuel: price for fuel, price in prices.items() if price is not None}
        if not prices:
            continue

        parsed.append({
            "marka": "TotalEnergies",
            "il": city["city_name"],
            "ilce": row.get("county_name") or "",
            "fiyatlar": prices,
            "veri_kaynagi": SOURCE,
        })
    return parsed


def scrape_data():
    """(satırlar, fiyat veren il, toplam il) döner."""
    print(f"[{datetime.now().strftime('%H:%M:%S')}] TotalEnergies bot started.")
    try:
        cities = [city for city in _get_json("/exapi/fuel_price_cities") if city.get("active") is True]
    except Exception as exc:
        print(f"[WARN] TotalEnergies il listesi okunamadı: {exc}")
        return [], 0, 0
    rows, targets_ok = scrape_targets("TotalEnergies", cities, _scrape_city)
    return rows, targets_ok, len(cities)


if __name__ == "__main__":
    start_time = datetime.now()
    data, targets_ok, targets_total = scrape_data()
    summary = save_regional_prices_to_supabase(data, default_brand="TotalEnergies")
    print(f"[OK] TotalEnergies finished in {(datetime.now() - start_time).total_seconds():.1f}s.")
    raise SystemExit(finish_bot_run(
        "total_bot.py", scraped=len(data), summary=summary,
        targets_ok=targets_ok, targets_total=targets_total,
    ))
