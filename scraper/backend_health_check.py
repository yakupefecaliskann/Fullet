from __future__ import annotations

import os
import sys
import base64
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

from dotenv import load_dotenv
from supabase import create_client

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
    "news": (NEWS_STALE_WARN_HOURS, NEWS_STALE_FAIL_HOURS),  # kadans 12 saat
}
load_dotenv(ROOT / "scraper" / ".env")
load_dotenv(ROOT / "fullet_flutter" / ".env")


def _env(*names: str) -> str | None:
    for name in names:
        value = os.environ.get(name)
        if value:
            return value
    return None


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

    if outage is not None and yas <= warn_hours:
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
    "bot sessiz" diye kırmızıya çevirirdi; bot oysa 81/82 bölgeyi yazıyor.
    """
    from telemetry import NON_FAILURE_STATUSES  # main()'deki geç import'larla aynı: modül yüklenirken .env okunmasın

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
    return _parse_datetime(rows[0]["started_at"]) if rows else None


def _warn(label: str, detail: str = "") -> None:
    print(f"[WARN] {label}{': ' + detail if detail else ''}")


def _fail(label: str, detail: str = "") -> None:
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


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _select_all(client, table: str, select: str, page_size: int = 1000):
    rows = []
    start = 0
    while True:
        end = start + page_size - 1
        page = (
            client.table(table).select(select).order("id").range(start, end).execute().data or []
        )
        rows.extend(page)
        if len(page) < page_size:
            break
        start += page_size
    return rows


def main() -> int:
    url = _env("SUPABASE_URL")
    service_key = _env("SUPABASE_SERVICE_ROLE_KEY", "SUPABASE_SERVICE_KEY", "SUPABASE_KEY")
    anon_key = _env("SUPABASE_ANON_KEY")

    if not url or not service_key:
        _fail("service env", "SUPABASE_URL or service key missing")
        return 1
    if not anon_key:
        _fail("anon env", "SUPABASE_ANON_KEY missing")
        return 1

    parsed = urlparse(url)
    _ok("supabase project", parsed.netloc or url)

    service_role = _jwt_role(service_key)
    anon_role = _jwt_role(anon_key)
    if service_role != "service_role":
        _fail("service key role", f"expected service_role, got {service_role or 'unknown'}")
        return 1
    _ok("service key role", "service_role")
    if anon_role != "anon":
        _fail("anon key role", f"expected anon, got {anon_role or 'unknown'}")
        return 1
    _ok("anon key role", "anon")

    service = create_client(url, service_key)
    anon = create_client(url, anon_key)

    failed = False

    for table in ("istasyonlar", "fiyatlar", "fiyat_gecmisi", "haberler"):
        try:
            count = _count(service, table)
            _ok(f"{table} service read", f"{count} rows")
        except Exception as exc:
            _fail(f"{table} service read", str(exc))
            failed = True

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
        latest_at = _parse_datetime(latest.get("tarih") if latest else None)
        if latest_at is None:
            _fail("news freshness", "latest haberler.tarih is missing or invalid")
            failed = True
        else:
            age_hours = (datetime.now(timezone.utc) - latest_at).total_seconds() / 3600
            detail = f"{age_hours:.1f}h old; {latest.get('kaynak')}: {latest.get('baslik')}"
            if age_hours > NEWS_STALE_FAIL_HOURS:
                _fail("news freshness", detail)
                failed = True
            elif age_hours > NEWS_STALE_WARN_HOURS:
                _warn("news freshness", detail)
            else:
                _ok("news freshness", detail)
    except Exception as exc:
        _fail("news freshness", str(exc))
        failed = True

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
            failed = True

    try:
        has_active_column = True
        try:
            stations = _select_all(service, "istasyonlar", "id,marka,isim,il,ilce,enlem,boylam,aktif,visibility_status")
        except Exception as exc:
            if "aktif" not in str(exc) and "visibility_status" not in str(exc):
                raise
            has_active_column = False
            _fail("schema istasyonlar.aktif/visibility_status", f"missing; {_migration_hint()}")
            stations = _select_all(service, "istasyonlar", "id,marka,isim,il,ilce,enlem,boylam")
            failed = True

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
            failed = True
        else:
            _ok("station coordinate quality", "sample clean")
        if empty_core:
            _fail("station required fields", f"{len(empty_core)} empty brand/name rows in sample")
            failed = True
        else:
            _ok("station required fields", "all checked rows clean")
        if has_active_column:
            inactive_visible_risk = [row for row in stations if row.get("aktif") is False]
            if inactive_visible_risk:
                _warn("inactive stations", f"{len(inactive_visible_risk)} inactive rows exist; RLS should hide them")
            hidden_risk = [row for row in stations if row.get("visibility_status") == "hidden" and row.get("aktif") is True]
            if hidden_risk:
                _warn("hidden but active stations", f"{len(hidden_risk)} rows are active but visibility_status is hidden")
    except Exception as exc:
        _fail("station quality check", str(exc))
        failed = True

    try:
        prices = _select_all(service, "fiyatlar", "id,istasyon_id,yakit_tipi,fiyat,son_guncelleme,price_status")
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
            failed = True
        else:
            _ok("fuel price quality", "all checked rows clean (5 <= fiyat < 200)")
        if duplicate_keys:
            _fail("fuel price duplicates", f"{len(duplicate_keys)} duplicate keys")
            failed = True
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
        failed = True

    try:
        rpc = service.rpc("get_nearby_stations", {
            "lat": 41.0082,
            "lng": 28.9784,
            "max_dist_meters": 20000,
            "max_results": 50,
        }).execute()
        _ok("RPC get_nearby_stations v1", f"{len(rpc.data or [])} rows")
    except Exception as exc:
        _warn("RPC new signature", f"{exc}")
        try:
            rpc = service.rpc("get_nearby_stations", {
                "lat": 41.0082,
                "lng": 28.9784,
                "max_dist_meters": 20000,
            }).execute()
            _warn("RPC legacy signature still active", f"{len(rpc.data or [])} rows; {_migration_hint()}")
            failed = True
        except Exception as legacy_exc:
            _fail("RPC get_nearby_stations", str(legacy_exc))
            failed = True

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
        failed = True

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
            failed = True
        else:
            _ok("anon inactive station visibility", "hidden by RLS")
    except Exception as exc:
        _fail("anon inactive station visibility", str(exc))
        failed = True

    test_name = f"RLS_TEST_{uuid4()}"
    inserted_id = None
    try:
        response = anon.table("istasyonlar").insert({
            "marka": "RLS_TEST",
            "isim": test_name,
            "il": "ISTANBUL",
            "ilce": "TEST",
        }).execute()
        if response.data:
            inserted_id = response.data[0].get("id")
            _fail("anon station write blocked", "anon insert unexpectedly succeeded")
            failed = True
        else:
            _ok("anon station write blocked")
    except Exception:
        _ok("anon station write blocked")
    finally:
        if inserted_id:
            service.table("istasyonlar").delete().eq("id", inserted_id).execute()
            _warn("anon write cleanup", inserted_id)

    # --- Sessiz bot taraması --------------------------------------------
    # Bot listesi `run_all_bots`'tan gelir; tek doğruluk kaynağı odur.
    # Burada ikinci bir liste tutmak, yeni bir bot eklendiğinde onu sessizce
    # denetim dışı bırakırdı.
    try:
        from run_all_bots import PRICE_BOTS, STATION_BOTS
        from known_outages import outage_for_bot

        gruplar = [(bot, "price") for bot in PRICE_BOTS]
        gruplar += [(bot, "station") for bot in STATION_BOTS]
        gruplar += [("news_bot.py", "news")]

        now = datetime.now(timezone.utc)
        for bot_name, grup in gruplar:
            warn_hours, fail_hours = BOT_SILENCE_HOURS[grup]
            son_kosu = son_calisan_kosu(service, bot_name)
            outage = outage_for_bot(bot_name)
            if son_kosu is None:
                _fail(f"bot silence {bot_name}", "veri yazan (success ya da degraded) koşu kaydı yok")
                failed = True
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
                    failed = True
                elif seviye == "warn":
                    _warn(etiket, ayrinti)
                else:
                    _ok(etiket, ayrinti)
    except Exception as exc:
        _fail("bot silence check", str(exc))
        failed = True

    if failed:
        _fail("backend health", "not perfect yet")
        return 1

    _ok("backend health", "all checked items passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
