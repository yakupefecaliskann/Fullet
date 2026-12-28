import os
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime
from urllib.parse import quote

from db_utils import clean_text, is_write_allowed, supabase
from http_utils import HTTP
from zam_beklentisi import basligi_coz, ilgili_mi

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass

RSS_URL = "https://news.google.com/rss/search?q={sorgu}&hl=tr&gl=TR&ceid=TR:tr"
GENEL_SORGU = "akaryakıt zammı OR benzin indirimi OR motorin"
# Genel aramanın ilk başlıkları olduğu gibi alınır. Öbür sonuçlardan yalnız zam ya da
# indirimden söz edenler yazılır (zam_beklentisi): tablo "kaç TL oldu"
# listeleriyle dolmaz.
GENEL_BASLIK = 12
EK_SORGULAR = (
    "(benzin OR motorin OR LPG OR otogaz) (zam OR indirim) "
    "(bekleniyor OR geliyor OR yolda OR kapıda OR gelecek) when:3d",
    "(akaryakıt OR benzin OR motorin OR LPG) (zam OR indirim) when:2d",
)


# Canlıda haberler.baslik varchar(255), kaynak varchar(100) (23 Ara 2026; ilk
# migration TEXT yazar): uzunu bütün satırı reddettirir.
BASLIK_SINIRI = 255
KAYNAK_SINIRI = 100


def _kisalt(metin, sinir):
    return metin if len(metin) <= sinir else metin[:sinir - 1].rstrip() + "…"


def _ara(sorgu):
    """Bir aramanın haberleri; okunamazsa None."""
    try:
        response = HTTP.get(RSS_URL.format(sorgu=quote(sorgu)), timeout=15)
        response.raise_for_status()
        channel = ET.fromstring(response.content).find("channel")
    except Exception as exc:
        print(f"[WARN] News scrape failed: {exc}")
        return None
    return [haber for item in (channel.findall("item") if channel is not None else ())
            if (haber := _haber(item))]


def _haber(item):
    title = clean_text(item.findtext("title"))
    link = clean_text(item.findtext("link"))
    if not title or not link:
        return None
    try:
        tarih = parsedate_to_datetime(clean_text(item.findtext("pubDate"))).isoformat()
    except (TypeError, ValueError):
        return None  # tarihsiz haber sıralanamaz ve beklentide kullanılamaz
    return {
        # İlk " - "den sonrası yayın adıdır. Sondan bölmek denendi (23 Ara 2026, 100
        # başlık): hiçbirini düzeltmedi, dördünde sitenin tanıtım metnini bıraktı.
        "baslik": _kisalt(title.split(" - ")[0].strip(), BASLIK_SINIRI),
        "link": link,
        "kaynak": _kisalt(clean_text(item.findtext("source")) or "Haber", KAYNAK_SINIRI),
        "tarih": tarih,
    }


def scrape_fuel_news():
    print(f"[{datetime.now().strftime('%H:%M:%S')}] News bot started.")
    genel = _ara(GENEL_SORGU)
    if not genel:
        return []
    haberler = {haber["link"]: haber for haber in genel[:GENEL_BASLIK]}
    for liste in (genel[GENEL_BASLIK:], *(_ara(sorgu) or [] for sorgu in EK_SORGULAR)):
        for haber in liste:
            if ilgili_mi(haber["baslik"]) or basligi_coz(haber["baslik"]):
                haberler.setdefault(haber["link"], haber)
    return list(haberler.values())


def save_news(news_items):
    if os.environ.get("FULLET_DRY_RUN", "0") == "1":
        print(f"[DRY] News items: {len(news_items)}")
        return 0

    if not news_items:
        print("[FAIL] News source returned no items.")
        return -1

    if not is_write_allowed():
        print("[SAFE] DB write blocked. Set FULLET_ALLOW_DB_WRITE=1 to write live news.")
        print(f"[SAFE] Pending news items: {len(news_items)}")
        return 0

    if not supabase:
        print("[FAIL] Supabase env values are missing. News not written.")
        return -1

    try:
        return len(supabase.table("haberler").upsert(news_items, on_conflict="link").execute().data)
    except Exception as exc:
        print(f"[FAIL] News write failed: {exc}")
        return -1


if __name__ == "__main__":
    items = scrape_fuel_news()
    count = save_news(items)
    # Diğer botlarla aynı makine-okur telemetri satırı (run_all_bots parse eder)
    print(f"[RECORDS] scraped={len(items)} stations=0 prices={max(count, 0)}")
    if count < 0:
        raise SystemExit(1)
    print(f"[OK] News bot finished. Processed: {count}.")
