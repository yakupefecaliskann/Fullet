"""Shell'in benzin ve motorin fiyatı, kendi resmî fiyat sitesinden (pompafiyat.turkiyeshell.com).

Site, shell.com.tr'deki "Akaryakıt Pompa Satış Fiyatları" sayfasının içinde açılır; veriyi
giriş istemeyen iki adresten alır. Tek istek bütün illeri ilçe ilçe verir. 2 Ocak 2027
ölçümü: EPDK'dan yazılmış 81 ilin 81'inde benzin ve motorin kuruşu kuruşuna aynı, beş ayrı
GitHub sunucusundan açılıyor. 23 Aralık 2026 - 2 Ocak 2027 arasında fiyat EPDK'dan okundu;
site o sırada bulunamamıştı.

Yakıt, ürün kodundan değil sayfada görünen adından tanınır. Liste Shell'in kendi "geçerli
olduğu gün"ünü taşır: MAX_LISTE_YASI'ndan eskiyse site bırakılmıştır, bot başarısız olur ve
fiyat EPDK'dan sürer (yedek_fiyat.py). LPG burada yalnızca okunur, istasyona yazılmaz:
hangi istasyonun LPG sattığı bilinmiyor. İl LPG'si için bkz. lpg_siteleri.py.
"""
from __future__ import annotations

import html
import re
import sys
from datetime import datetime, timedelta, timezone
from typing import Any

from column_mapping import describe_column_map, price_from_columns, resolve_fuel_columns
from db_utils import finish_bot_run, parse_price, save_regional_prices_to_supabase
from http_utils import HTTP, yaniti_denetle
from normalization import PROVINCES, covered_provinces

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass

API = "https://pompafiyat.turkiyeshell.com/api/Public/"
KAYNAK = "pompafiyat.turkiyeshell.com/prices"
TSI = timezone(timedelta(hours=3))
# Fiyat değişmeden geçen en uzun süre 5 gündü (Aralık 2026); epdk_bot.MAX_BILDIRIM_YASI ile aynı pay.
MAX_LISTE_YASI = timedelta(days=21)


def _json(yol: str) -> Any:
    yanit = HTTP.get(API + yol, timeout=(5, 30))
    yaniti_denetle(yanit)
    return yanit.json()


def _gorunen_ad(urun: dict[str, Any]) -> str:
    return " ".join(re.sub(r"<[^>]*>", " ", html.unescape(urun.get("webProductName") or "")).split())


def listeyi_coz(liste: dict[str, Any]) -> list[dict[str, Any]]:
    """İlçe satırları: {"il", "ilce", "fiyatlar": {Fullet yakıt adı: TL}}; tanınmayan ürün alınmaz."""
    urunler = liste["products"]
    sutunlar = resolve_fuel_columns([_gorunen_ad(urun) for urun in urunler])
    print(f"[INFO] Shell ürün eşlemesi: {describe_column_map(sutunlar)}")
    satirlar = []
    for il in liste["groups"]:
        for ilce in il["counties"]:
            hucreler = [ilce["prices"].get(urun["fepProductCode"]) for urun in urunler]
            fiyatlar = {yakit: price_from_columns(hucreler, sira, parse=parse_price) for yakit, sira in sutunlar.items()}
            fiyatlar = {yakit: fiyat for yakit, fiyat in fiyatlar.items() if fiyat is not None}
            if fiyatlar:
                satirlar.append({"il": il["cityName"], "ilce": ilce["countyName"], "fiyatlar": fiyatlar})
    return satirlar


def listeyi_oku() -> list[dict[str, Any]]:
    """Sitenin güncel listesi; liste eskiyse ValueError."""
    gun = datetime.strptime(_json("sources")["EFFECTIVE_DATE"]["content"].strip(), "%d.%m.%Y").date()
    if datetime.now(TSI).date() - gun > MAX_LISTE_YASI:
        raise ValueError(f"Shell fiyat listesi {gun:%d.%m.%Y} tarihli, güncel sayılmadı")
    return listeyi_coz(_json("prices"))


def scrape_data() -> list[dict[str, Any]]:
    print(f"[{datetime.now():%H:%M:%S}] Shell bot started.")
    try:
        satirlar = listeyi_oku()
    except Exception as exc:  # ağ, ret, değişen biçim: bot 0 kayıtla düşer, EPDK yedeği çalışır
        print(f"[WARN] Shell fiyat listesi okunamadı: {exc}")
        return []
    return [{
        "marka": "Shell", "il": satir["il"], "ilce": satir["ilce"], "veri_kaynagi": KAYNAK,
        "fiyatlar": {yakit: fiyat for yakit, fiyat in satir["fiyatlar"].items() if yakit != "LPG"},
    } for satir in satirlar if satir["fiyatlar"].keys() - {"LPG"}]


if __name__ == "__main__":
    start_time = datetime.now()
    data = scrape_data()
    summary = save_regional_prices_to_supabase(data, default_brand="Shell")
    print(f"[OK] Shell finished in {(datetime.now() - start_time).total_seconds():.1f}s.")
    raise SystemExit(finish_bot_run(
        "shell_bot.py", scraped=len(data), summary=summary,
        targets_ok=covered_provinces(data), targets_total=len(PROVINCES),
    ))
