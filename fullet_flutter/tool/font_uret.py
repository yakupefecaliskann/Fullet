"""Uygulamaya gömülen yazı tiplerini üretir: Inter ve Space Grotesk (SIL OFL 1.1).

Google Fonts'un değişken dosyalarından sabit ağırlıklar çıkarır ve Türkçe için
gereken karakterlere indirir: dört Inter ve iki Space Grotesk ağırlığı, toplam
yaklaşık 0,31 MB. Eksik karakter varsa hiçbir şey yazmaz.

Kaynaklar google/fonts deposunun sabit bir commit'inden (KAYNAKLAR); betik
indirilen dosyaların sha256 özetini denetler. Lisanslar assets/lisanslar/
altına kopyalanır (OFL, dağıtımda birlikte verilmeli; main.dart lisans
sayfasına ekler). Aynı kaynak ve aynı fontTools sürümüyle çıktı bayt bayt
aynıdır: zaman damgası kaynağınki kalır.

Kullanım (fullet_flutter klasöründe; pip install fonttools==4.69.1):
  KAYNAKLAR'daki dört dosyayı bir klasöre indirin (adları sözlükteki gibi), sonra
  python tool/font_uret.py <o klasör>
"""
from __future__ import annotations

import hashlib
import shutil
import sys
from pathlib import Path

import fontTools
from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

KOK = Path(__file__).resolve().parent.parent
FONT_HEDEF = KOK / "assets" / "fonts"
LISANS_HEDEF = KOK / "assets" / "lisanslar"

FONTTOOLS_SURUMU = "4.69.1"
_DEPO = "https://github.com/google/fonts/raw/ba5b6e57f9ba58c967fbe54dafb5eaa12fcc77c9/ofl"
KAYNAKLAR = {
    # dosya adı: (adres, sha256)
    "Inter[opsz,wght].ttf": (f"{_DEPO}/inter/Inter%5Bopsz,wght%5D.ttf",
                             "29160a80ff49ddcab2c97711247e08b1fab27a484a329ce8b813d820dc559031"),
    "SpaceGrotesk[wght].ttf": (f"{_DEPO}/spacegrotesk/SpaceGrotesk%5Bwght%5D.ttf",
                               "acad6de1fc93436f5c0f1f4137751ef04f1aea3063e7036535970ffcfbd79f72"),
    "OFL_Inter.txt": (f"{_DEPO}/inter/OFL.txt",
                      "5b9321a4298cfeb6b34354164a1c3afc3db114569984c502b9b35d988fd58c57"),
    "OFL_SpaceGrotesk.txt": (f"{_DEPO}/spacegrotesk/OFL.txt",
                             "564ce565c371c5e5bbf286006565a7c9aa55a9f56e7ca58d56e05d649dd61a72"),
}

# Temel Latin, Latin-1 ek, Latin genişletilmiş A (ğ ı İ ş), birleşen üst nokta
# ("İ".toLowerCase() → i + U+0307), tire ve tırnaklar, üç nokta, ‰, ₺, oklar,
# eksi, ince ve dar boşluk (tr-TR sayı biçimi), ✓ (yalnızca Inter'de var; Space
# Grotesk'te sistem fontuna düşer).
KARAKTERLER = [
    *range(0x20, 0x7F), *range(0xA0, 0x100), *range(0x100, 0x180), 0x0307,
    *range(0x2010, 0x2027), 0x2030, 0x2039, 0x203A, 0x20BA,
    *range(0x2190, 0x2194), 0x2212, 0x2009, 0x202F, 0x2713,
]
# Mutlaka bulunması gerekenler: Türkçe harfler, ₺, ↑ ↓, −, ·, –.
ZORUNLU = "ğĞıİşŞüÜöÖçÇâÂîÎûÛ₺↑↓−·–…"
OZELLIKLER = ["kern", "liga", "calt", "ccmp", "locl", "mark", "mkmk", "tnum", "case"]

URETILECEK = [
    # (kaynak, çıktı, eksenler)
    ("Inter[opsz,wght].ttf", "Inter-Regular.ttf", {"wght": 400, "opsz": 14}),
    ("Inter[opsz,wght].ttf", "Inter-Medium.ttf", {"wght": 500, "opsz": 14}),
    ("Inter[opsz,wght].ttf", "Inter-SemiBold.ttf", {"wght": 600, "opsz": 14}),
    ("Inter[opsz,wght].ttf", "Inter-Bold.ttf", {"wght": 700, "opsz": 14}),
    # Space Grotesk: 700 başlık ve büyük rakam, 500 ikincil rakam (pano_tokenlari).
    ("SpaceGrotesk[wght].ttf", "SpaceGrotesk-Medium.ttf", {"wght": 500}),
    ("SpaceGrotesk[wght].ttf", "SpaceGrotesk-Bold.ttf", {"wght": 700}),
]


def kaynaklari_denetle(klasor: Path) -> list[str]:
    hatalar = []
    for ad, (adres, ozet) in KAYNAKLAR.items():
        yol = klasor / ad
        if not yol.is_file():
            hatalar.append(f"{ad} yok ({adres})")
        elif hashlib.sha256(yol.read_bytes()).hexdigest() != ozet:
            hatalar.append(f"{ad} beklenen dosya değil (sha256 farklı; {adres})")
    return hatalar


def uret(kaynak: Path, eksenler: dict[str, float]) -> TTFont:
    font = instancer.instantiateVariableFont(TTFont(kaynak, recalcTimestamp=False), eksenler,
                                             updateFontNames=True)
    secenek = subset.Options()
    secenek.layout_features = OZELLIKLER
    secenek.name_IDs = ["*"]
    secenek.notdef_outline = True
    alt = subset.Subsetter(secenek)
    alt.populate(unicodes=KARAKTERLER)
    alt.subset(font)
    return font


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    kaynak_klasor = Path(argv[0])
    hatalar = kaynaklari_denetle(kaynak_klasor)
    if hatalar:
        print("[FAIL] " + "; ".join(hatalar))
        return 1
    if fontTools.version != FONTTOOLS_SURUMU:
        print(f"[WARN] fontTools {fontTools.version}; çıktı {FONTTOOLS_SURUMU} ile üretildi, baytlar farklı olabilir.")
    fontlar = {cikti: uret(kaynak_klasor / kaynak, eksen) for kaynak, cikti, eksen in URETILECEK}
    eksik = {ad: [c for c in ZORUNLU if ord(c) not in f.getBestCmap()] for ad, f in fontlar.items()}
    eksik = {ad: e for ad, e in eksik.items() if e}
    if eksik:
        print(f"[FAIL] eksik karakter: {eksik}")
        return 1
    FONT_HEDEF.mkdir(parents=True, exist_ok=True)
    for ad, font in fontlar.items():
        yol = FONT_HEDEF / ad
        font.save(yol)
        print(f"[OK] {yol.relative_to(KOK)} {yol.stat().st_size // 1024} KB")
    LISANS_HEDEF.mkdir(parents=True, exist_ok=True)
    for ad in KAYNAKLAR:
        if ad.endswith(".txt"):
            shutil.copyfile(kaynak_klasor / ad, LISANS_HEDEF / ad)
            print(f"[OK] {(LISANS_HEDEF / ad).relative_to(KOK)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
