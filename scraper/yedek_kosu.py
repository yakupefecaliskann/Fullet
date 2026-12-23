"""Zamanlanmış (yedek) otopilot koşusu gerekli mi? (B12)

Koşuları zamanında Supabase başlatır (pg_cron → workflow_dispatch, migration
20261223130000). GitHub'ın kendi zamanlaması yedektir: saatlerce gecikebilir.
Bu betik yedek koşunun başında, aynı modun Supabase'ten başlamış koşusuna bakar;
o koşu başarılıysa ya da sürüyorsa yedek kendini atlar.

Koşunun modu API'de görünmez; iş akışının `run-name`i onu başlığa yazar.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Mapping

from freshness import parse_timestamp

# otopilot.yml `on.schedule` → (mod, geriye bakış). Bakış iki dilim arasından
# kısadır (fiyat 6 sa 40 dk, haber 12 sa 40 dk): önceki dilimin koşusu sayılmaz.
YEDEKLER: dict[str, tuple[str, timedelta]] = {
    "0 4,10,16,22 * * *": ("prices", timedelta(hours=6)),
    "30 6,18 * * *": ("news", timedelta(hours=12)),
    "20 2 * * 0": ("stations", timedelta(hours=24)),
}


def kosu_basligi(mod: str) -> str:
    return f"Otopilot {mod}"


def karsilayan_kosu(kosular: Iterable[Mapping[str, Any]], zamanlama: str,
                    simdi: datetime) -> Mapping[str, Any] | None:
    """Yedeğin işini yapmış ya da yapmakta olan koşu; yoksa None."""
    mod, bakis = YEDEKLER[zamanlama]
    for kosu in kosular:
        baslangic = parse_timestamp(kosu["created_at"])
        if (
            kosu["event"] == "workflow_dispatch"
            and kosu["head_branch"] == "main"
            and kosu["display_title"] == kosu_basligi(mod)
            and baslangic is not None
            and simdi - baslangic < bakis
            and (kosu["status"] != "completed" or kosu["conclusion"] == "success")
        ):
            return kosu
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--zamanlama", required=True, choices=YEDEKLER, help="github.event.schedule")
    args = ap.parse_args(argv)
    kosular = json.load(sys.stdin)["workflow_runs"]
    kosu = karsilayan_kosu(kosular, args.zamanlama, datetime.now(timezone.utc))
    if kosu:
        print(f"::notice::Yedek koşu atlandı: {kosu['html_url']} aynı işi yaptı.", file=sys.stderr)
    print(f"gerekli={'hayir' if kosu else 'evet'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
