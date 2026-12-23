"""Kullanım sayacı denetimi: olağandışı yeni cihaz artışını alarma çevirir (B7).

Uygulamada hesap yok; cihazlar `record_app_heartbeat` ile anonim kaydolur ve bu
çağrı dışarıdan taklit edilebilir. Veritabanı yeni cihazı saatte 60 ile sınırlar
(migration 20261223120000); bu denetim sınırın altında kalan şişmeyi de görünür
kılar. Alarm "sahte" demek değildir: reklam ya da haber de aynı artışı yapar.
Play Console'daki kurulum sayısı artmadıysa haftalık etkin cihaz sayısına
güvenilmez.
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

KAYNAK = "kullanim_sayaci"
BASLIK = "Olağandışı yeni cihaz artışı"
PENCERE = timedelta(hours=24)
# Aralık 2026'da en yoğun günde 11 yeni cihaz geldi. Olağan günlük kurulum bu
# sayıya yaklaşınca ve reklamdan önce yükseltilmeli.
GUNLUK_YENI_CIHAZ_ESIGI = 30


def yeni_cihaz_sayisi(istemci: Any, simdi: datetime) -> int:
    yanit = (
        istemci.table("app_heartbeats")
        .select("install_id", count="exact", head=True)
        .gte("first_seen", (simdi - PENCERE).isoformat())
        .execute()
    )
    if yanit.count is None:
        raise RuntimeError("app_heartbeats sayısı gelmedi")
    return yanit.count


def denetle(sayi: int, alarm_ac: Callable[..., None], alarm_kapat: Callable[..., None]) -> None:
    if sayi >= GUNLUK_YENI_CIHAZ_ESIGI:
        alarm_ac(
            severity="warning", source=KAYNAK, title=BASLIK,
            message=(f"Son 24 saatte {sayi} yeni cihaz kaydoldu (eşik {GUNLUK_YENI_CIHAZ_ESIGI}). "
                     "Play Console'daki kurulumlar da arttıysa eşiği yükseltin; artmadıysa "
                     "sayaç dışarıdan şişiriliyor olabilir."),
            metadata={"yeni_cihaz": sayi},
        )
    else:
        alarm_kapat(source=KAYNAK, title=BASLIK)


def main() -> int:
    # İçe aktarılınca .env'i yükleyip canlı istemciyi kurar: testler kullanmaz.
    from telemetry import create_system_alert, resolve_system_alerts, supabase

    if supabase is None:
        print("[FAIL] Supabase env values are missing.")
        return 1
    sayi = yeni_cihaz_sayisi(supabase, datetime.now(timezone.utc))
    denetle(sayi, create_system_alert, resolve_system_alerts)
    print(f"[OK] Son 24 saatte {sayi} yeni cihaz (eşik {GUNLUK_YENI_CIHAZ_ESIGI}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
