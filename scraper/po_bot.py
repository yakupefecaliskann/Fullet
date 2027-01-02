import sys
from datetime import datetime

from bs4 import BeautifulSoup

from column_mapping import describe_column_map, prices_from_row, resolve_fuel_columns, tablo_satirlari
from http_utils import HTTP
from db_utils import finish_bot_run, save_to_supabase
from normalization import PROVINCES, covered_provinces

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass


def scrape_data():
    print(f"[{datetime.now().strftime('%H:%M:%S')}] Petrol Ofisi bot started.")
    scraped_data = []

    try:
        response = HTTP.get(
            "https://www.petrolofisi.com.tr/akaryakit-fiyatlari",
            headers={"User-Agent": "Mozilla/5.0 (Fullet fuel price monitor)"},
            timeout=(5, 20),
        )
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")

        table = soup.select_one("table")
        if table is None:
            print("[WARN] Petrol Ofisi: fiyat tablosu bulunamadı.")
            return scraped_data

        # Sabit kolon indeksi yerine başlık metninden çözüm (yol haritası S1-2):
        # kaynak tabloya kolon eklendiğinde sessizce yanlış ürün okunmasın.
        headers, rows = tablo_satirlari(table)
        column_map = resolve_fuel_columns(headers)
        print(f"[INFO] Petrol Ofisi kolon eşlemesi: {describe_column_map(column_map)}")
        if not column_map:
            print("[WARN] Petrol Ofisi: yakıt kolonu eşleşmedi, kazıma durduruldu.")
            return scraped_data

        for cols in rows:
            city = cols[0]
            prices = prices_from_row(cols, column_map)
            if not prices:
                continue

            scraped_data.append({
                "marka": "Petrol Ofisi",
                "il": city,
                "ilce": "",
                "fiyatlar": prices,
                "veri_kaynagi": "petrolofisi.com.tr/akaryakit-fiyatlari",
            })
    except Exception as exc:
        print(f"[WARN] Petrol Ofisi scrape failed: {exc}")

    return scraped_data


if __name__ == "__main__":
    start_time = datetime.now()
    data = scrape_data()
    summary = save_to_supabase(data, default_brand="Petrol Ofisi")
    print(f"[OK] Petrol Ofisi finished in {(datetime.now() - start_time).total_seconds():.1f}s.")
    raise SystemExit(finish_bot_run(
        "po_bot.py", scraped=len(data), summary=summary,
        targets_ok=covered_provinces(data), targets_total=len(PROVINCES),
    ))
