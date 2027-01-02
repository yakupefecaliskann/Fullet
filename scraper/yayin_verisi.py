"""Zam akışı ve il fiyat özeti yayını (B8).

zam_tespiti'nin özetini (gerçekleşen zam/indirim akışı, haberden beklenen
değişimler, il × marka × yakıt fiyatı) GitHub Pages'te durağan dosyalara böler.
Shell, Aytemiz ve TotalEnergies'in il LPG fiyatı EPDK'dan eklenir (epdk_lpg); okunamazsa önceki
yayındaki (`--onceki`) kendi doğrulama zamanıyla taşınır. Uygulama ve web
sayfaları veritabanına gitmeden okur; veritabanına alarm dışında bir şey
yazılmaz. Otopilot her fiyat ve haber koşusundan sonra üretir, Pages iş akışı
yayınlar.

Dosyalar (sürüm 1, adres öneki `/Fullet/veri/v1/`):

- `ozet.json`: `surum`, `olusturma` (UTC ISO-8601), `haberler`
  (zam_beklentisi.haber_akisi), `zam_akisi` ve `beklentiler` (alanları zam_tespiti.piyasa_olayi_json ve
  zam_beklentisi.beklenti_json'da), `iller` (il kimliği → `ad`: Türkçe
  yazılışı, `dosya`: il dosyasının yolu).
- `il/<il>.json`: `surum`, `olusturma`, `il`, `ad`, `yakitlar` (yakıt → marka
  kayıtları; alanları zam_tespiti.il_ozeti'nde). İl kimliği veritabanındaki
  ASCII büyük harf addır (`ISTANBUL`), dosya adı onun küçük harflisidir
  (`il/istanbul.json`).
  `son_degisim` boşsa son `--gun` günde kayıtlı değişim yoktur; fiyatın aynı
  kaldığını göstermez (kaynağı kesilip dönen markanın aradaki değişimi geçmişe
  yazılmaz). Uygulama boş değeri yalnızca yayının gününden beri geçerli sayar.
- `bildirimler.json`: bildirim akışı; biçimi bildirim modülünde.

Sözleşme: var olan alan kaldırılmaz ya da anlamı değişmez. Uyumsuz bir
değişiklik yeni bir sürüm klasörü (`v2`) açar, eski sürüm bir süre yayında
kalır. Alan eklemek sürüm değiştirmez. yon, durum ya da tur alanına yeni bir
değer eklemek de değiştirmez, ama eski uygulamalar o kaydı göstermez.

Okuma yarım kalırsa (beklenenden az il) hiçbir şey yazılmaz ve çıkış kodu 1
olur: Pages bir önceki yayını tutar, uygulama eski ama tutarlı veriyi görür.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
from functools import partial
from pathlib import Path
from typing import Any, Mapping

import epdk_lpg
import zam_tespiti
from freshness import now_utc, parse_timestamp
from il_adlari import il_adi

SURUM = 1
# 81 il var (21 Aralık 2026: 81). Bundan azı okumanın yarıda kaldığını
# ya da envanterin bozulduğunu gösterir; o durumda yayın yapılmaz.
MIN_IL = 78
# il kimliği (ISTANBUL) dosya adına dönüşür; yol karakteri taşıyamaz.
IL_KIMLIGI = re.compile(r"[A-Z]+")


def il_dosyasi(il: str) -> str:
    if not IL_KIMLIGI.fullmatch(il):
        raise ValueError(f"il kimliği ASCII büyük harf değil: {il!r}")
    return f"il/{il.lower()}.json"


def dosyalara_bol(ozet: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """zam_tespiti özetini {göreli yol: içerik} olarak yayın dosyalarına böler."""
    iller = ozet["iller"]
    if len(iller) < MIN_IL:
        raise ValueError(f"özette {len(iller)} il var, en az {MIN_IL} bekleniyordu")
    ortak = {"surum": SURUM, "olusturma": ozet["olusturma"]}
    dosyalar: dict[str, dict[str, Any]] = {
        "ozet.json": {
            **ortak,
            "zam_akisi": ozet["zam_akisi"],
            "beklentiler": ozet["beklentiler"],
            "haberler": ozet["haberler"],
            "iller": {il: {"ad": il_adi(il), "dosya": il_dosyasi(il)} for il in sorted(iller)},
        },
    }
    for il, yakitlar in iller.items():
        dosyalar[il_dosyasi(il)] = {**ortak, "il": il, "ad": il_adi(il), "yakitlar": yakitlar}
    return dosyalar


def yaz(dosyalar: Mapping[str, Mapping[str, Any]], klasor: str) -> int:
    """Dosyaları önce geçici bir klasöre yazar, sonra hedefin yerine koyar; yazılan bayt sayısını döner.

    Hedefte önceki bir yayından kalan dosya (ör. artık olmayan bir il) kalmaz.
    """
    toplam = 0
    ust = os.path.dirname(os.path.abspath(klasor))
    os.makedirs(ust, exist_ok=True)
    gecici = tempfile.mkdtemp(prefix=".yayin-", dir=ust)
    try:
        for yol, icerik in dosyalar.items():
            tam = os.path.join(gecici, *yol.split("/"))
            os.makedirs(os.path.dirname(tam), exist_ok=True)
            veri = json.dumps(icerik, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            with open(tam, "wb") as dosya:
                dosya.write(veri)
            toplam += len(veri)
        if os.path.exists(klasor):
            shutil.rmtree(klasor)
        os.replace(gecici, klasor)
    except BaseException:
        shutil.rmtree(gecici, ignore_errors=True)
        raise
    return toplam


def onceki_iller(klasor: str | None) -> dict[str, dict[str, list[dict[str, Any]]]]:
    """Önceki yayının il → yakıt → kayıt özeti; yoksa ya da bozuksa boş (yayını durdurmaz)."""
    if klasor is None:
        return {}
    try:
        dosyalar = [json.loads(yol.read_text(encoding="utf-8")) for yol in sorted(Path(klasor, "il").glob("*.json"))]
        return {dosya["il"]: dosya["yakitlar"] for dosya in dosyalar}
    except (OSError, ValueError, KeyError, TypeError) as hata:
        print(f"[WARN] Önceki yayın okunamadı: {hata!r}")
        return {}


def _lpg_alarmlari(sorunlu: list[str], iller: Mapping[str, Any]) -> None:
    """Alarmları yalnızca yazma izni varken günceller."""
    from config import is_write_allowed
    from telemetry import create_system_alert, resolve_system_alerts

    if is_write_allowed():
        epdk_lpg.alarmlari_guncelle(sorunlu, iller, create_system_alert, resolve_system_alerts)
        epdk_lpg.po_lpgsini_denetle(iller, create_system_alert, resolve_system_alerts)


def _lpg_oku(onceki: Mapping[str, Any]) -> tuple[epdk_lpg.Tarife, list[str]]:
    """Servisten okur; EPDK'nın sorgu sayfasına ancak taşınacak fiyat eskidiyse gider."""
    if epdk_lpg.sayfa_gerekli(onceki, now_utc()):
        return epdk_lpg.tarifeyi_oku()
    return epdk_lpg.tarifeyi_oku(yedek=lambda *_: {})


def main(argv: list[str] | None = None, istemci=None, lpg_oku=_lpg_oku) -> int:
    parser = argparse.ArgumentParser(description="Zam akışı ve il fiyat özeti yayın dosyaları (salt okuma).")
    zam_tespiti.gun_argumani(parser)
    parser.add_argument("--klasor", required=True, help="yayın dosyalarının yazılacağı klasör (ör. yayin/v1)")
    parser.add_argument("--onceki", help="önceki yayının klasörü (ör. yayin-son/v1); okunamayan LPG oradan taşınır")
    args = parser.parse_args(argv)

    onceki = onceki_iller(args.onceki)
    tarife, sorunlu = lpg_oku(onceki)
    ozet = zam_tespiti.ozet_oku(istemci, args.gun, partial(epdk_lpg.il_satirlari, tarife))
    if ozet is None:
        return 1
    tasinan = epdk_lpg.eksikleri_tasi(ozet["iller"], onceki, parse_timestamp(ozet["olusturma"]))
    if tasinan:
        print(f"[INFO] {tasinan} il × marka LPG fiyatı önceki yayından taşındı.")
    _lpg_alarmlari(sorunlu, ozet["iller"])
    try:
        dosyalar = dosyalara_bol(ozet)
    except ValueError as hata:
        print(f"[FAIL] Yayın yapılmadı: {hata}.")
        return 1
    boyut = yaz(dosyalar, args.klasor)
    print(f"[OK] {len(dosyalar)} dosya, {boyut / 1024:.0f} KB → {args.klasor}")
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    sys.exit(main())
