import os
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime
from urllib.parse import quote

from db_utils import clean_text, is_write_allowed, supabase
from http_utils import HTTP
from zam_beklentisi import basligi_coz

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass

RSS_URL = "https://news.google.com/rss/search?q={sorgu}&hl=tr&gl=TR&ceid=TR:tr"
GENEL_SORGU = "akaryakıt zammı OR benzin indirimi OR motorin"
# Genel aramanın ilk başlıkları olduğu gibi alınır. Öbür sonuçlardan yalnız açık bir
# beklenti bildirenler yazılır (zam_beklentisi.basligi_coz): kaynak sayısı onlardan
# çıkar, tablo da "kaç TL oldu" listeleriyle dolmaz.
GENEL_BASLIK = 12
BEKLENTI_SORGULARI = (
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
        tarih = None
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
    for liste in (genel[GENEL_BASLIK:], *(_ara(sorgu) or [] for sorgu in BEKLENTI_SORGULARI)):
        for haber in liste:
            if basligi_coz(haber["baslik"]):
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

    inserted = 0
    write_errors = 0
    for news in news_items:
        try:
            payload = {
                "baslik": news["baslik"],
                "link": news["link"],
                "kaynak": news["kaynak"],
            }
            if news.get("tarih"):
                payload["tarih"] = news["tarih"]
            existing = (
                supabase.table("haberler")
                .select("id")
                .eq("link", news["link"])
                .limit(1)
                .execute()
                .data
            )
            if existing:
                response = (
                    supabase.table("haberler")
                    .update(payload)
                    .eq("id", existing[0]["id"])
                    .execute()
                )
            else:
                response = supabase.table("haberler").insert(payload).execute()
            if response.data:
                inserted += len(response.data)
        except Exception as exc:
            write_errors += 1
            print(f"[WARN] News write skipped: {exc}")

    if write_errors:
        print(f"[FAIL] {write_errors}/{len(news_items)} news writes failed.")
        return -1

    return inserted


if __name__ == "__main__":
    items = scrape_fuel_news()
    count = save_news(items)
    # Diğer botlarla aynı makine-okur telemetri satırı (run_all_bots parse eder)
    print(f"[RECORDS] scraped={len(items)} stations=0 prices={max(count, 0)}")
    if count < 0:
        raise SystemExit(1)
    print(f"[OK] News bot finished. Processed: {count}.")
