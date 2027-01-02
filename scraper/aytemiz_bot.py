import sys
from datetime import datetime

from bs4 import BeautifulSoup

import aytemiz_arsiv
from column_mapping import describe_column_map, prices_from_row, resolve_fuel_columns, tablo_satirlari
from http_utils import HTTP, ErisimReddi, yaniti_denetle
from db_utils import finish_bot_run, save_to_supabase
from normalization import PROVINCES, covered_provinces, normalize_city

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass


KAYNAK = "aytemiz.com.tr/akaryakit-fiyatlari"
SAYFA = "https://www.aytemiz.com.tr/akaryakit-fiyatlari/benzin-fiyatlari"
# Sayfa, arşivin Ankara fiyatından bu orandan çok saparsa bayat sayılır. Dar tutulmaz: fiyat
# gecesi sayfa arşivden önce yenilenebilir; 2 Ocak 2027'deki bayat sayfa %18 aşağıdaydı.
MAX_ARSIV_SAPMASI = 0.08


def _kayit(il, fiyatlar):
    return {"marka": "Aytemiz", "il": il, "ilce": "", "fiyatlar": fiyatlar, "veri_kaynagi": KAYNAK}


def sayfadan_oku():
    response = HTTP.get(SAYFA, headers={"User-Agent": "Mozilla/5.0 (Fullet fuel price monitor)"}, timeout=(5, 20))
    yaniti_denetle(response)
    table = BeautifulSoup(response.text, "html.parser").select_one("table")
    if table is None:
        raise ValueError("fiyat tablosu bulunamadı")
    headers, rows = tablo_satirlari(table)
    column_map = resolve_fuel_columns(headers)
    print(f"[INFO] Aytemiz kolon eşlemesi: {describe_column_map(column_map)}")
    return [_kayit(cols[0], prices) for cols in rows if (prices := prices_from_row(cols, column_map))]


def arsivden_oku(iller=()):
    """Sayfadaki gibi il başına bir kayıt: arşivde ilin kendi adını taşıyan satır (İstanbul'da iki yaka)."""
    kayitlar = []
    for satir in aytemiz_arsiv.oku(iller):
        il, ilce = normalize_city(satir["City"]), satir["County"].partition("/")
        if normalize_city(ilce[0]) != il:
            continue
        fiyatlar = {yakit: float(satir[alan]) for yakit, alan in
                    (("Kursunsuz 95", aytemiz_arsiv.BENZIN), ("Motorin", aytemiz_arsiv.MOTORIN)) if satir.get(alan)}
        if fiyatlar:
            kayitlar.append(_kayit(f"{il} / {ilce[2].strip()}" if ilce[2] else il, fiyatlar))
    return kayitlar


def _bayat_mi(kayitlar):
    """Sayfanın Ankara fiyatı arşivinkinden çok mu uzak? Arşiv okunamazsa karar çapraz doğrulamaya kalır."""
    sayfa = next((k["fiyatlar"] for k in kayitlar if normalize_city(k["il"]) == "ANKARA"), {})
    try:
        arsiv = next((k["fiyatlar"] for k in arsivden_oku([aytemiz_arsiv.ANKARA])), {})
    except Exception as exc:
        print(f"[WARN] Aytemiz arşivi okunamadı, sayfa onunla denetlenemedi: {exc}")
        return False
    sapmalar = {yakit: abs(sayfa[yakit] - fiyat) / fiyat for yakit, fiyat in arsiv.items() if yakit in sayfa}
    return any(sapma > MAX_ARSIV_SAPMASI for sapma in sapmalar.values())


def scrape_data():
    """İl fiyatları fiyat sayfasından; sayfa okunamaz ya da bayatsa aynı sitenin arşivinden."""
    print(f"[{datetime.now().strftime('%H:%M:%S')}] Aytemiz bot started.")
    try:
        kayitlar = sayfadan_oku()
    except Exception as exc:
        print(f"[WARN] Aytemiz fiyat sayfası okunamadı: {exc}")
        if isinstance(exc, ErisimReddi):  # site kapıyı kapattıysa arşivi de sorulmaz
            return []
        kayitlar = []
    if kayitlar and not _bayat_mi(kayitlar):
        return kayitlar
    try:
        arsiv = arsivden_oku()
    except Exception as exc:
        print(f"[WARN] Aytemiz arşivi okunamadı: {exc}")
        return kayitlar
    print(f"[YEDEK] Aytemiz fiyat sayfası bayat ya da boş; {len(arsiv)} kayıt sitenin arşivinden alındı.")
    return arsiv


if __name__ == "__main__":
    start_time = datetime.now()
    data = scrape_data()
    summary = save_to_supabase(data, default_brand="Aytemiz")
    print(f"[OK] Aytemiz finished in {(datetime.now() - start_time).total_seconds():.1f}s.")
    raise SystemExit(finish_bot_run(
        "aytemiz_bot.py", scraped=len(data), summary=summary,
        targets_ok=covered_provinces(data), targets_total=len(PROVINCES),
    ))
