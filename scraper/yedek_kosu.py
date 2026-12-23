"""Yedek otopilot koşusu: gerekli mi, zamanlayıcı çalışıyor mu? (B12)

Koşuları zamanında Supabase başlatır (pg_cron → workflow_dispatch, migration
20261223130000). GitHub'ın kendi zamanlaması 40 dakika sonraki yedektir ve
saatlerce gecikebilir.

- `karar` (yedek koşunun başında): aynı modun Supabase'ten başlamış koşusuna
  bakar; başarılıysa ya da sürüyorsa yedek kendini atlar.
- `alarm` (koşunun sonunda): yedek, Supabase hiç koşu başlatmadığı için koştuysa
  alarm açar; Supabase'in başlattığı koşu alarmı kapatır.

Koşunun modu API'de görünmez; iş akışının `run-name`i onu başlığa yazar. Elle
başlatılan koşu Supabase'inkinden ayırt edilemez: o da yedeği atlatır ve alarmı
kapatır, arıza sürüyorsa alarm sonraki yedekte yeniden açılır.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Iterable, Mapping

from freshness import parse_timestamp

# otopilot.yml `on.schedule` → (mod, geriye bakış). Bakış, yedeğin saati ile bir
# önceki dilimin Supabase koşusu arasından kısadır (fiyat 6 sa 40 dk, haber
# 12 sa 40 dk): önceki dilimin koşusu sayılmaz.
YEDEKLER: dict[str, tuple[str, timedelta]] = {
    "0 4,10,16,22 * * *": ("prices", timedelta(hours=6)),
    "30 6,18 * * *": ("news", timedelta(hours=12)),
    "20 2 * * 0": ("stations", timedelta(hours=24)),
}

KAYNAK = "zamanlayici"
BASLIK = "Otopilot zamanında başlatılamadı"


def kosu_basligi(mod: str) -> str:
    return f"Otopilot {mod}"


def baslatilan_kosular(kosular: Iterable[Mapping[str, Any]], zamanlama: str,
                       simdi: datetime) -> list[Mapping[str, Any]]:
    """Bu dilimde yedeğin moduyla başlatılmış koşular (sonucu ne olursa olsun)."""
    mod, bakis = YEDEKLER[zamanlama]
    return [
        kosu for kosu in kosular
        if kosu["event"] == "workflow_dispatch"
        and kosu["head_branch"] == "main"
        and kosu["display_title"] == kosu_basligi(mod)
        and simdi - parse_timestamp(kosu["created_at"]) < bakis
    ]


def isi_yapti(kosu: Mapping[str, Any]) -> bool:
    return kosu["status"] != "completed" or kosu["conclusion"] == "success"


def alarmi_guncelle(baslatildi: bool, kosu: str, alarm_ac: Callable[..., None],
                    alarm_kapat: Callable[..., None]) -> None:
    if baslatildi:
        alarm_kapat(source=KAYNAK, title=BASLIK)
    else:
        alarm_ac(severity="warning", source=KAYNAK, title=BASLIK,
                 message=("Supabase bu dilimin koşusunu başlatmadı; işi yedek GitHub zamanlaması "
                          f"yaptı ve saatlerce gecikebilir. Nedeni bulmak için runbook §6. {kosu}"),
                 metadata={"kosu": kosu})


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    komutlar = ap.add_subparsers(dest="komut", required=True)
    karar = komutlar.add_parser("karar", help="koşu listesini stdin'den okur, GITHUB_OUTPUT satırları basar")
    karar.add_argument("--zamanlama", required=True, choices=YEDEKLER, help="github.event.schedule")
    alarm = komutlar.add_parser("alarm")
    alarm.add_argument("--baslatildi", required=True, choices=("evet", "hayir"))
    alarm.add_argument("--kosu", required=True, help="koşunun Actions adresi")
    args = ap.parse_args(argv)

    if args.komut == "karar":
        baslatilan = baslatilan_kosular(json.load(sys.stdin)["workflow_runs"], args.zamanlama,
                                        datetime.now(timezone.utc))
        yapan = next(filter(isi_yapti, baslatilan), None)
        if yapan:
            print(f"::notice::Yedek koşu atlandı, işi bu koşu yapıyor: {yapan['html_url']}", file=sys.stderr)
        print(f"gerekli={'hayir' if yapan else 'evet'}")
        print(f"baslatildi={'evet' if baslatilan else 'hayir'}")
        return 0

    # İçe aktarılınca .env'i yükleyip canlı istemciyi kurar: yalnızca burada.
    from telemetry import create_system_alert, resolve_system_alerts
    alarmi_guncelle(args.baslatildi == "evet", args.kosu, create_system_alert, resolve_system_alerts)
    print(f"[OK] Zamanlayıcı bu dilimde koşu başlattı mı: {args.baslatildi}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
