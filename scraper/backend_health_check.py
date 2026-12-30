from __future__ import annotations

import base64
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

from dotenv import load_dotenv
from supabase import create_client

from config import get_env
from freshness import age_hours, parse_timestamp
from known_outages import outage_for_bot
from run_all_bots import PRICE_BOTS, STATION_BOTS, YEREL_BOTLAR
from sayfalama import tum_satirlar
from telemetry import NON_FAILURE_STATUSES, create_system_alert, resolve_system_alerts

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass

ROOT = Path(__file__).resolve().parents[1]
# Şemanın doğruluk kaynağı migration'lar; canlı okuma sorgusu ayrı. Eski ipucu
# operatöre database/ altındaki betikleri sırayla çalıştırmasını söylüyordu.
# O betikler 20 Ara 2026'da arşivlendi: kaldırılmış push_tokens'ı geri kuruyor
# ve harita RPC'lerini search_path'siz yeniden tanımlıyorlardı.
MIGRATIONS_DIR = ROOT / "supabase" / "migrations"
LIVE_SCHEMA_QUERY = ROOT / "database" / "canli_sema_okuma.sql"
NEWS_STALE_WARN_HOURS = 24
NEWS_STALE_FAIL_HOURS = 48

# --- Bot sessizlik eşikleri (saat) -----------------------------------------
#
# `shell_station_bot.py` 09.08.2026'da kırıldı ve 25.08'e kadar KİMSE fark
# etmedi. Telemetri görevini yaptı: koşu `failed` yazıldı, `system_alerts`'e
# iki kayıt düştü. Eksik olan, bu sağlık kontrolünün her fiyat koşusunda
# (günde 4 kez) sorması gereken soruydu: "hangi bot ne zamandır BAŞARILI
# olmadı?" Kontrol istasyon sayısına, koordinat kalitesine ve fiyat
# dağılımına bakıyordu — üçü de kırık bot altında SAĞLIKLI görünür, çünkü
# eski veri olduğu yerde durur.
#
# Eşikler kadansın iki katına yakın: bir koşuyu kaçırmak uyarır, ikincisi
# kırar. Haftalık bir botun 10 gündür başarısız olması tek bir kaçırılmış
# pazardır ve o gün görülmelidir.
BOT_SILENCE_HOURS = {
    "price": (12, 24),      # kadans 6 saat
    "station": (8 * 24, 10 * 24),  # kadans 7 gün
    # Kadans 7 gün, ama bilgisayar o gün kapalıysa koşu açılışa kalır.
    "yerel": (14 * 24, 21 * 24),
    "news": (NEWS_STALE_WARN_HOURS, NEWS_STALE_FAIL_HOURS),  # kadans 12 saat
}

# system_alerts'te alarmın kimliği: değişirse canlıdaki açık alarm hiç kapanmaz.
ALARM_KAYNAGI = "backend_health"
ALARM_ON_EKI = "Sağlık kontrolü: "

load_dotenv(ROOT / "fullet_flutter" / ".env")  # yerelde anon anahtar burada


def _ok(label: str, detail: str = "") -> None:
    print(f"[OK] {label}{': ' + detail if detail else ''}")


def evaluate_bot_silence(
    bot_name: str,
    *,
    yas: float,
    son_kosu,
    warn_hours: float,
    fail_hours: float,
    outage=None,
) -> list[tuple[str, str, str]]:
    """Tek bir botun sessizliğini değerlendirir. (seviye, etiket, ayrıntı) döner.

    Saf fonksiyon — Supabase'e dokunmaz, yalnızca karar verir. Ayrı durmasının
    sebebi bu kararın üç ince dalı olması ve üçünün de yanlış tarafa düşmesinin
    pahalı olması:

    * Kabul edilmiş ölü kaynak KIRMIZI olmamalı. Olursa her koşu kırmızı olur,
      kırmızı anlamını yitirir ve BAŞKA bir botun arızası görünmez hâle gelir —
      `shell_station_bot`'un 16 gün fark edilmemesiyle aynı sınıf hata.
    * Süresi dolmuş kayıt yeniden KIRMIZI olmalı; yoksa kayıt kalıcı göz bağı.
    * Bot iyileştiyse kayıt artık bayattır ve SİLİNMESİ istenmeli; yoksa
      kaynağın gelecekteki gerçek arızası sessizce yutulur.
    """
    detay = f"veri yazan son koşu {yas:.0f} saat önce ({son_kosu.date()})"
    etiket = f"bot silence {bot_name}"

    # Arızadan önceki yakın başarı iyileşme değildir: haftalık botun son başarısı,
    # kaynak kapandıktan sonra da günlerce warn_hours içinde kalır.
    if outage is not None and yas <= warn_hours and son_kosu.date() > outage.since:
        return [
            (
                "fail",
                f"bilinen arıza kaydı bayat: {bot_name}",
                f"bot yeniden sağlıklı ({detay}) ama known_outages.py'de hâlâ "
                "kaydı var — kaydı SİL.",
            ),
            ("ok", etiket, detay),
        ]

    if yas > fail_hours:
        if outage is not None and not outage.is_expired():
            return [("warn", etiket, f"{detay}; {outage.describe()}")]
        ek = f"; {outage.describe()}" if outage is not None else ""
        return [("fail", etiket, f"{detay}; eşik {fail_hours} saat{ek}")]

    if yas > warn_hours:
        return [("warn", etiket, f"{detay}; eşik {warn_hours} saat")]

    return [("ok", etiket, detay)]


def son_calisan_kosu(service, bot_name: str) -> datetime | None:
    """Botun veri yazan son koşusunun başlangıcı; yoksa None.

    'degraded' da sayılır (telemetry.NON_FAILURE_STATUSES): veri yazıldı, yalnızca
    hedeflerin bir kısmı okunamadı ve bunun kendi uyarı alarmı var. Sayılmasaydı
    epdk_bot'un tek bir eksik bölgesi (eşik %100) 24 saat sonra bu taramayı
    "bot sessiz" diye kırmızıya çevirirdi; bot oysa 164 hedefin 163'ünü yazıyor.
    """
    rows = (
        service.table("bot_runs")
        .select("started_at,status")
        .eq("bot_name", bot_name)
        .in_("status", list(NON_FAILURE_STATUSES))
        .order("started_at", desc=True)
        .limit(1)
        .execute()
        .data
        or []
    )
    return parse_timestamp(rows[0]["started_at"]) if rows else None


def _warn(label: str, detail: str = "") -> None:
    print(f"[WARN] {label}{': ' + detail if detail else ''}")


# Düşen denetim → ayrıntı. Her denetimin kendi alarmı var: tek alarm olsaydı eski
# haber alarmı açıkken RLS açığı Discord'a düşmezdi.
_basarisiz: dict[str, str] = {}


def _fail(label: str, detail: str = "") -> None:
    _basarisiz[label] = detail
    print(f"[FAIL] {label}{': ' + detail if detail else ''}")


def _migration_hint() -> str:
    return (
        f"read the live schema with {LIVE_SCHEMA_QUERY} and compare it with {MIGRATIONS_DIR}; "
        f"never run the scripts under database/arsiv/"
    )


def _jwt_role(token: str | None) -> str | None:
    # Supabase'in yeni anahtarları JWT değildir, rolü önekten okunur. Eski
    # `anon`/`service_role` anahtarları kaldırılınca bu kontrol yeni biçimi
    # "unknown" sayıp her koşuyu düşürmesin (bkz. KOD_DENETIM_ARSIVI §G).
    if token and token.startswith("sb_secret_"):
        return "service_role"
    if token and token.startswith("sb_publishable_"):
        return "anon"
    if not token or token.count(".") < 2:
        return None
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        decoded = base64.urlsafe_b64decode(payload.encode("ascii"))
        claims = json.loads(decoded.decode("utf-8"))
    except Exception:
        return None
    return claims.get("role")


def _count(client, table: str) -> int:
    response = client.table(table).select("id", count="exact").limit(1).execute()
    return int(response.count or 0)


def _anon_yazma_denetimi(anon, service) -> None:
    """Anon anahtarla istasyon eklemeyi dener; RLS reddetmeli.

    Yalnızca yetki hatası (42501) "engellendi" demektir. Ağ hatası ya da başka bir
    kısıt da eklemeyi düşürür ama RLS'in çalıştığını kanıtlamaz.
    """
    etiket = "anon station write blocked"
    isim = f"RLS_TEST_{uuid4()}"
    try:
        anon.table("istasyonlar").insert(
            {"marka": "RLS_TEST", "isim": isim, "il": "ISTANBUL", "ilce": "TEST"}
        ).execute()
    except Exception as exc:
        if getattr(exc, "code", None) == "42501":
            _ok(etiket)
            return
        _fail(etiket, f"denetlenemedi: {exc}")
    else:
        _fail(etiket, "anon insert unexpectedly succeeded")
    # Yanıt yolda kaybolmuş olabilir; satır eklendiyse canlıda kalmasın.
    try:
        silinen = service.table("istasyonlar").delete().eq("isim", isim).execute().data
        if silinen:
            _warn("anon write cleanup", f"{len(silinen)} row(s) deleted")
    except Exception as exc:
        _fail("anon write cleanup", f"{isim}: {exc}")


def _tablo(client, table: str, select: str) -> list[dict]:
    return tum_satirlar(lambda: client.table(table).select(select))


def _denetle() -> bool:
    """Denetimleri çalıştırır; hepsine sıra geldiyse True döner."""
    url = get_env("SUPABASE_URL")
    service_key = get_env("SUPABASE_SERVICE_ROLE_KEY", "SUPABASE_SERVICE_KEY", "SUPABASE_KEY")
    anon_key = get_env("SUPABASE_ANON_KEY")

    if not url or not service_key:
        _fail("service env", "SUPABASE_URL or service key missing")
        return False
    if not anon_key:
        _fail("anon env", "SUPABASE_ANON_KEY missing")
        return False

    parsed = urlparse(url)
    _ok("supabase project", parsed.netloc or url)

    service_role = _jwt_role(service_key)
    anon_role = _jwt_role(anon_key)
    if service_role != "service_role":
        _fail("service key role", f"expected service_role, got {service_role or 'unknown'}")
        return False
    _ok("service key role", "service_role")
    if anon_role != "anon":
        _fail("anon key role", f"expected anon, got {anon_role or 'unknown'}")
        return False
    _ok("anon key role", "anon")

    service = create_client(url, service_key)
    anon = create_client(url, anon_key)

    okunamayan = {}
    tablolar = ("istasyonlar", "fiyatlar", "fiyat_gecmisi", "haberler")
    for table in tablolar:
        try:
            _ok(f"{table} service read", f"{_count(service, table)} rows")
        except Exception as exc:
            okunamayan[table] = str(exc)
    if len(okunamayan) == len(tablolar):
        # Kalan denetimlerin hepsi aynı nedenle düşer ve tek arıza ~20 alarm açardı.
        _fail("database unreachable", okunamayan[tablolar[0]])
        return False
    for table, hata in okunamayan.items():
        _fail(f"{table} service read", hata)

    try:
        latest_news = (
            service.table("haberler")
            .select("baslik,kaynak,tarih")
            .order("tarih", desc=True)
            .limit(1)
            .execute()
            .data
            or []
        )
        latest = latest_news[0] if latest_news else None
        yas = age_hours(latest.get("tarih") if latest else None)
        if yas is None:
            _fail("news freshness", "latest haberler.tarih is missing or invalid")
        else:
            detail = f"{yas:.1f}h old; {latest.get('kaynak')}: {latest.get('baslik')}"
            if yas > NEWS_STALE_FAIL_HOURS:
                _fail("news freshness", detail)
            elif yas > NEWS_STALE_WARN_HOURS:
                _warn("news freshness", detail)
            else:
                _ok("news freshness", detail)
    except Exception as exc:
        _fail("news freshness", str(exc))

    schema_checks = {
        "istasyonlar": "id,aktif,veri_kaynagi,guncellenme_tarihi,visibility_status",
        "fiyatlar": "id,veri_kaynagi,price_status",
    }
    for table, select in schema_checks.items():
        try:
            service.table(table).select(select).limit(1).execute()
            _ok(f"{table} release columns", select)
        except Exception as exc:
            _fail(f"{table} release columns", f"{exc}; {_migration_hint()}")

    try:
        stations = _tablo(service, "istasyonlar", "id,marka,isim,enlem,boylam,aktif,visibility_status,kapanma_tarihi")
        invalid_coords = [
            row for row in stations
            if (row.get("enlem") is None) != (row.get("boylam") is None)
            or (
                row.get("enlem") is not None
                and not (35 <= float(row["enlem"]) <= 43 and 25 <= float(row["boylam"]) <= 46)
            )
        ]
        empty_core = [row for row in stations if not row.get("marka") or not row.get("isim")]
        if invalid_coords:
            _fail("station coordinate quality", f"{len(invalid_coords)} invalid rows in sample")
        else:
            _ok("station coordinate quality", "sample clean")
        if empty_core:
            _fail("station required fields", f"{len(empty_core)} empty brand/name rows in sample")
        else:
            _ok("station required fields", "all checked rows clean")
        inactive_visible_risk = [row for row in stations if row.get("aktif") is False]
        if inactive_visible_risk:
            _warn("inactive stations", f"{len(inactive_visible_risk)} inactive rows exist; RLS should hide them")
        hidden_risk = [row for row in stations if row.get("visibility_status") == "hidden" and row.get("aktif") is True
                       and not row.get("kapanma_tarihi")]
        if hidden_risk:
            _warn("hidden but active stations", f"{len(hidden_risk)} rows are active but visibility_status is hidden")
    except Exception as exc:
        _fail("station quality check", str(exc))

    try:
        prices = _tablo(service, "fiyatlar", "id,istasyon_id,yakit_tipi,fiyat,price_status")
        invalid_prices = [
            row for row in prices
            if row.get("fiyat") is None
            or float(row["fiyat"]) < 5       # Yeni alt sınır: 5 TL (eski: 0)
            or float(row["fiyat"]) >= 200    # Yeni üst sınır: 200 TL (eski: 300)
            or row.get("yakit_tipi") not in ("Kursunsuz 95", "Motorin", "LPG")
        ]
        duplicate_keys = set()
        seen_keys = set()
        for row in prices:
            key = (row.get("istasyon_id"), row.get("yakit_tipi"))
            if key in seen_keys:
                duplicate_keys.add(key)
            seen_keys.add(key)
        if invalid_prices:
            _fail("fuel price quality", f"{len(invalid_prices)} invalid rows (fiyat<5 or >=200 or unknown fuel)")
        else:
            _ok("fuel price quality", "all checked rows clean (5 <= fiyat < 200)")
        if duplicate_keys:
            _fail("fuel price duplicates", f"{len(duplicate_keys)} duplicate keys")
        else:
            _ok("fuel price duplicates", "all checked rows clean")

        # price_status dağılımı
        status_counts: dict[str, int] = {}
        for row in prices:
            s = row.get("price_status") or "unknown"
            status_counts[s] = status_counts.get(s, 0) + 1
        status_summary = ", ".join(f"{k}:{v}" for k, v in sorted(status_counts.items()))
        stale_ratio = (status_counts.get("stale", 0) + status_counts.get("unknown", 0)) / max(len(prices), 1)
        if stale_ratio > 0.5:
            _warn("price freshness ratio", f">{int(stale_ratio*100)}% stale/unknown — {status_summary}")
        else:
            _ok("price freshness ratio", status_summary)
    except Exception as exc:
        _fail("price quality check", str(exc))

    try:
        rpc = service.rpc("get_nearby_stations", {
            "lat": 41.0082,
            "lng": 28.9784,
            "max_dist_meters": 20000,
            "max_results": 50,
        }).execute()
        _ok("RPC get_nearby_stations v1", f"{len(rpc.data or [])} rows")
    except Exception as exc:
        _fail("RPC get_nearby_stations", f"{exc}; {_migration_hint()}")

    # v2 RPC kontrolü (istasyon + fiyat birleşik sorgu)
    try:
        rpc_v2 = service.rpc("get_nearby_stations_v2", {
            "lat": 41.0082,
            "lng": 28.9784,
            "max_dist_meters": 20000,
            "max_results": 50,
        }).execute()
        rows_v2 = rpc_v2.data or []
        with_prices = sum(1 for r in rows_v2 if r.get("prices") and r["prices"] != {})
        _ok("RPC get_nearby_stations_v2", f"{len(rows_v2)} stations, {with_prices} with prices")
    except Exception as exc:
        _warn("RPC get_nearby_stations_v2", f"not deployed — compare with {MIGRATIONS_DIR}: {exc}")

    try:
        anon.table("istasyonlar").select("id").limit(1).execute()
        anon.table("fiyatlar").select("id").limit(1).execute()
        anon.table("haberler").select("id").limit(1).execute()
        _ok("anon public reads", "istasyonlar/fiyatlar/haberler")
    except Exception as exc:
        _fail("anon public reads", str(exc))

    try:
        inactive_rows = (
            anon.table("istasyonlar")
            .select("id,aktif")
            .eq("aktif", False)
            .limit(1)
            .execute()
            .data
            or []
        )
        if inactive_rows:
            _fail("anon inactive station visibility", f"inactive rows are public; {_migration_hint()}")
        else:
            _ok("anon inactive station visibility", "hidden by RLS")
    except Exception as exc:
        _fail("anon inactive station visibility", str(exc))

    _anon_yazma_denetimi(anon, service)

    # --- Sessiz bot taraması --------------------------------------------
    # Bot listesi `run_all_bots`'tan gelir; tek doğruluk kaynağı odur.
    # Burada ikinci bir liste tutmak, yeni bir bot eklendiğinde onu sessizce
    # denetim dışı bırakırdı.
    try:
        gruplar = [(bot, "price") for bot in PRICE_BOTS]
        gruplar += [(bot, "yerel" if bot in YEREL_BOTLAR else "station") for bot in STATION_BOTS]
        gruplar += [("news_bot.py", "news")]

        now = datetime.now(timezone.utc)
        for bot_name, grup in gruplar:
            warn_hours, fail_hours = BOT_SILENCE_HOURS[grup]
            son_kosu = son_calisan_kosu(service, bot_name)
            outage = outage_for_bot(bot_name)
            if son_kosu is None:
                _fail(f"bot silence {bot_name}", "veri yazan (success ya da degraded) koşu kaydı yok")
                continue
            yas = (now - son_kosu).total_seconds() / 3600
            for seviye, etiket, ayrinti in evaluate_bot_silence(
                bot_name,
                yas=yas,
                son_kosu=son_kosu,
                warn_hours=warn_hours,
                fail_hours=fail_hours,
                outage=outage,
            ):
                if seviye == "fail":
                    _fail(etiket, ayrinti)
                elif seviye == "warn":
                    _warn(etiket, ayrinti)
                else:
                    _ok(etiket, ayrinti)
    except Exception as exc:
        _fail("bot silence check", str(exc))
    return True


def main() -> int:
    _basarisiz.clear()
    tamamlandi = False
    try:
        tamamlandi = _denetle()
    except Exception as exc:
        _fail("health check crashed", f"{type(exc).__name__}: {exc}")

    alarmlar = {ALARM_ON_EKI + label: detail for label, detail in _basarisiz.items()}
    # Yarıda kesilen koşu, sırası gelmeyen denetimlerin alarmını kapatamaz.
    if tamamlandi:
        resolve_system_alerts(source=ALARM_KAYNAGI, except_titles=alarmlar)
    for title, detail in alarmlar.items():
        create_system_alert(severity="error", source=ALARM_KAYNAGI, title=title, message=detail or title)

    if _basarisiz:
        print(f"[FAIL] backend health: {len(_basarisiz)} check(s) failed")
        return 1
    _ok("backend health", "all checked items passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
