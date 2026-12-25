"""Kendi kaynağı düşen markanın benzin ve motorin fiyatını EPDK bildiriminden sürdürür.

Petrol Ofisi, TotalEnergies, Aytemiz ve Türkiye Petrolleri kendi sitelerinden
okunur. Biri engellerse ya da kapanırsa fiyatı 48 saat sonra gizlenirdi (Opet, 24
Aralık 2026). epdk_bot her koşuda bu markaların bildirimlerini de okuyup dosyaya
yazar; run_all_bots, botu düşen markaları bu betiğe verir. Bot düzelince sonraki
koşu yine markanın kendi kaynağından yazar.

Bildirim körlemesine yazılmaz (25 Aralık 2026, 82 bölge ölçümü):
- Marka × ilin fiyatı Shell ve Opet'in aynı ildeki bildirimine MAX_KIYAS_FARKI_TL'den
  uzaksa o il atlanır. EPDK, il için tek fiyat verir ve bazı markalarda bu, ada
  ilçesinin fiyatıdır (PO Çanakkale 93,10; ana karada 90,90). Olağan fark en çok
  0,24 TL, ada fiyatı taşıyan illerde 0,28-2,12 TL'ydi.
- Kayıtlı fiyata AYNI_FIYAT_TL'den yakınsa kayıtlı fiyat korunur ve doğrulanır:
  kaynak değişimi, zam gibi görünen kuruşluk değişimler üretmez.
- Uzaksa yalnızca bildirim, kayıtlı fiyatın son değiştiği günden yeniyse yazılır.
  Site yeni fiyatı EPDK'dan önce göstermiş olabilir; eski bildirim onu geri alırdı.

Sınırlar: LPG'nin yedeği yoktur (kayıtlı LPG'ye dokunulmaz, tazelik kuralıyla
bayatlar). TP'nin EPDK'da yalnızca 29 bölgesi, istasyonlarının yarısı vardır.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any, Iterable, Mapping

from epdk_bot import MARKALAR, TSI, YEDEK_KAYNAKLAR
from freshness import now_utc, parse_timestamp

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass

# run_all_bots.PRICE_BOTS içindeki bot → markası.
YEDEKLI_BOTLAR = {
    "po_bot.py": "Petrol Ofisi",
    "total_bot.py": "TotalEnergies",
    "aytemiz_bot.py": "Aytemiz",
    "tp_bot.py": "Türkiye Petrolleri",
}

MAX_KIYAS_FARKI_TL = 0.30
AYNI_FIYAT_TL = 0.30

ALARM_KAYNAGI = "yedek_fiyat"


def yedekte_basligi(marka: str) -> str:
    return f"{marka} fiyatı yedek kaynaktan (EPDK)"


def yazilamadi_basligi(marka: str) -> str:
    return f"{marka}: yedek fiyat yazılamadı"


def ada_fiyatlarini_ayikla(kayitlar: Iterable[Mapping[str, Any]], marka: str) -> list[dict[str, Any]]:
    """Markanın, Shell ve Opet'in aynı ildeki bildirimiyle uyuşan il kayıtları.

    Kıyas fiyatı olmayan il de atlanır: denetlenemeyen fiyat yazılmaz.
    """
    kayitlar = list(kayitlar)
    kiyas: dict[tuple[str, str], list[float]] = {}
    for kayit in kayitlar:
        if kayit["marka"] in MARKALAR.values():
            for yakit, fiyat in kayit["fiyatlar"].items():
                kiyas.setdefault((kayit["il"], yakit), []).append(fiyat)
    uygun = []
    for kayit in kayitlar:
        if kayit["marka"] != marka:
            continue
        farklar = {
            yakit: fiyat - statistics.mean(kiyas[(kayit["il"], yakit)])
            for yakit, fiyat in kayit["fiyatlar"].items() if (kayit["il"], yakit) in kiyas
        }
        if len(farklar) < len(kayit["fiyatlar"]):
            print(f"[WARN] Yedek {marka} {kayit['il']}: Shell ve Opet bildirimi yok, denetlenemedi; atlandı.")
        elif any(abs(fark) > MAX_KIYAS_FARKI_TL for fark in farklar.values()):
            ayrinti = ", ".join(f"{yakit} {fark:+.2f} TL" for yakit, fark in farklar.items())
            print(f"[WARN] Yedek {marka} {kayit['il']}: Shell/Opet'ten uzak ({ayrinti}); atlandı.")
        else:
            uygun.append(dict(kayit))
    return uygun


def yazilacak_fiyat(mevcut: Mapping[str, Any] | None, epdk_fiyati: float, bildirim: date) -> float | None:
    """İstasyon satırına yazılacak fiyat; dokunulmayacaksa None (kurallar modülün başında)."""
    if mevcut is None or mevcut.get("fiyat") is None:
        return epdk_fiyati
    kayitli = float(mevcut["fiyat"])
    if abs(kayitli - epdk_fiyati) <= AYNI_FIYAT_TL + 1e-9:
        return kayitli
    son_degisim = parse_timestamp(mevcut.get("son_guncelleme"))
    if son_degisim is None or bildirim > son_degisim.astimezone(TSI).date():
        return epdk_fiyati
    return None


def _mevcut_fiyatlar(istasyon_idleri: Iterable[str]) -> dict[tuple[str, str], dict[str, Any]]:
    from config import supabase
    from database_writes import _chunks

    mevcut = {}
    for parca in _chunks(sorted(set(istasyon_idleri)), 200):
        satirlar = (
            supabase.table("fiyatlar").select("istasyon_id,yakit_tipi,fiyat,son_guncelleme")
            .in_("istasyon_id", parca).execute().data or []
        )
        mevcut.update({(s["istasyon_id"], s["yakit_tipi"]): s for s in satirlar})
    return mevcut


def markayi_yaz(marka: str, kayitlar: list[dict[str, Any]]) -> Counter:
    """Markanın yedek fiyatlarını yazar; satırların sayımını döndürür.

    dogrulanan: kayıtlı fiyat korundu; degisen: EPDK fiyatı yazıldı; bekleyen:
    bildirim kayıtlı fiyattan eski, satıra dokunulmadı.
    """
    from database_writes import _bulk_upsert_prices, _load_brand_stations
    from db_utils import _prepare_prices, normalize_scraped_item
    from matching import _regional_targets_from_loaded

    tarihler = {}
    for kayit in kayitlar:
        oge = normalize_scraped_item(kayit)
        if oge:
            tarihler[(oge["il"], oge["ilce"])] = kayit["tarihler"]
    # Çapraz doğrulama kapısı burada da geçerli; reddedilen yakıt yazılmaz.
    ogeler, _, _ = _prepare_prices(kayitlar, marka, None)
    if not ogeler:
        return Counter()

    istasyonlar = _load_brand_stations([marka])
    hedefler = [(oge, hedef["id"]) for oge in ogeler
                for hedef in _regional_targets_from_loaded(oge, istasyonlar)]
    mevcut = _mevcut_fiyatlar(istasyon_id for _, istasyon_id in hedefler)
    an = now_utc().isoformat()
    sayim: Counter = Counter()
    satirlar = []
    for oge, istasyon_id in hedefler:
        for yakit, epdk_fiyati in oge["fiyatlar"].items():
            satir = mevcut.get((istasyon_id, yakit))
            bildirim = date.fromisoformat(tarihler[(oge["il"], oge["ilce"])][yakit])
            fiyat = yazilacak_fiyat(satir, epdk_fiyati, bildirim)
            if fiyat is None:
                sayim["bekleyen"] += 1
                continue
            korundu = satir is not None and satir.get("fiyat") is not None and fiyat == float(satir["fiyat"])
            sayim["dogrulanan" if korundu else "degisen"] += 1
            satirlar.append({
                "istasyon_id": istasyon_id,
                "yakit_tipi": yakit,
                "fiyat": fiyat,
                "son_guncelleme": an,
                "veri_kaynagi": YEDEK_KAYNAKLAR[marka],
            })
    # Fiyatı değişmeyen satırda yalnızca doğrulama zamanı yenilenir.
    _bulk_upsert_prices(satirlar)
    return sayim


def _dosyayi_oku(dosya: Path | None) -> list[dict[str, Any]]:
    if dosya is None or not dosya.is_file():
        return []
    return json.loads(dosya.read_text(encoding="utf-8"))


def calistir(dusen_botlar: Iterable[str], kayitlar: list[dict[str, Any]], *, yaz=markayi_yaz) -> int:
    from telemetry import create_system_alert, resolve_system_alerts

    dusen = set(dusen_botlar)
    hata = False
    for bot, marka in YEDEKLI_BOTLAR.items():
        yedekte, yazilamadi = yedekte_basligi(marka), yazilamadi_basligi(marka)
        if bot not in dusen:
            for baslik in (yedekte, yazilamadi):
                resolve_system_alerts(source=ALARM_KAYNAGI, title=baslik)
            continue
        neden = "EPDK'dan bu marka için yazılabilir fiyat yok"
        try:
            sayim = yaz(marka, ada_fiyatlarini_ayikla(kayitlar, marka))
        except Exception as exc:  # bir markanın hatası öbürlerinin yedeğini durdurmaz
            sayim, neden = Counter(), f"{type(exc).__name__}: {exc}"
        yazilan = sayim["dogrulanan"] + sayim["degisen"]
        if yazilan:
            mesaj = (f"{bot} fiyat getiremedi. {marka} benzin ve motorini EPDK bildiriminden sürüyor: "
                     f"{sayim['dogrulanan']} fiyat doğrulandı, {sayim['degisen']} fiyat değişti, "
                     f"{sayim['bekleyen']} satıra dokunulmadı. Bot düzelince kendiliğinden kendi kaynağına döner.")
            print(f"[YEDEK] {mesaj}")
            create_system_alert(severity="warning", source=ALARM_KAYNAGI, title=yedekte, message=mesaj,
                                metadata={"bot": bot, **sayim})
            resolve_system_alerts(source=ALARM_KAYNAGI, title=yazilamadi)
        else:
            hata = True
            mesaj = f"{bot} fiyat getiremedi ve yedek de yazılamadı ({neden}). Fiyatlar 48 saat sonra gizlenir."
            print(f"[FAIL] {marka}: {mesaj}")
            create_system_alert(severity="error", source=ALARM_KAYNAGI, title=yazilamadi, message=mesaj,
                                metadata={"bot": bot})
            resolve_system_alerts(source=ALARM_KAYNAGI, title=yedekte)
    return 1 if hata else 0


def main() -> int:
    ayristirici = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ayristirici.add_argument("--dosya", type=Path, help="epdk_bot'un yazdığı bildirim dosyası")
    ayristirici.add_argument("--dusen", nargs="*", default=[], help="bu koşuda fiyat getiremeyen botlar")
    secenekler = ayristirici.parse_args()
    return calistir(secenekler.dusen, _dosyayi_oku(secenekler.dosya))


if __name__ == "__main__":
    raise SystemExit(main())
