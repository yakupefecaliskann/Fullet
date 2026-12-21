"""Uygulamaya gömülen yazı tiplerini üretir: Inter ve Space Grotesk (SIL OFL 1.1).

Google Fonts'un değişken dosyalarından sabit ağırlıklar çıkarır ve Türkçe için
gereken karakterlere indirir (uygulama boyutu: dört Inter + iki Space Grotesk
ağırlığı yaklaşık 0,4 MB). Eksik karakter varsa hiçbir şey yazmaz.

Kaynaklar (lisans dosyalarıyla birlikte assets/fonts/ altına kopyalanır):
  https://github.com/google/fonts/raw/main/ofl/inter/Inter%5Bopsz,wght%5D.ttf
  https://github.com/google/fonts/raw/main/ofl/spacegrotesk/SpaceGrotesk%5Bwght%5D.ttf

Kullanım (fontTools gerekir: pip install fonttools):
  python tool/font_uret.py <indirilenlerin klasörü> assets/fonts
"""
from __future__ import annotations

import sys
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

# Temel Latin, Latin-1 ek, Latin genişletilmiş A (ğ ı İ ş), tire ve tırnaklar,
# üç nokta, ‰, ₺, oklar, eksi, ince ve dar boşluk (tr-TR sayı biçimi).
KARAKTERLER = [
    *range(0x20, 0x7F), *range(0xA0, 0x100), *range(0x100, 0x180),
    *range(0x2010, 0x2027), 0x2030, 0x2039, 0x203A, 0x20BA,
    *range(0x2190, 0x2194), 0x2212, 0x2009, 0x202F,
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
    ("SpaceGrotesk[wght].ttf", "SpaceGrotesk-Medium.ttf", {"wght": 500}),
    ("SpaceGrotesk[wght].ttf", "SpaceGrotesk-Bold.ttf", {"wght": 700}),
]


def uret(kaynak: Path, eksenler: dict[str, float]) -> TTFont:
    font = instancer.instantiateVariableFont(TTFont(kaynak), eksenler, updateFontNames=True)
    secenek = subset.Options()
    secenek.layout_features = OZELLIKLER
    secenek.name_IDs = ["*"]
    secenek.notdef_outline = True
    alt = subset.Subsetter(secenek)
    alt.populate(unicodes=KARAKTERLER)
    alt.subset(font)
    return font


def main(argv: list[str]) -> int:
    kaynak_klasor, hedef = Path(argv[0]), Path(argv[1])
    fontlar = {cikti: uret(kaynak_klasor / kaynak, eksen) for kaynak, cikti, eksen in URETILECEK}
    eksik = {ad: [c for c in ZORUNLU if ord(c) not in f.getBestCmap()] for ad, f in fontlar.items()}
    eksik = {ad: e for ad, e in eksik.items() if e}
    if eksik:
        print(f"[FAIL] eksik karakter: {eksik}")
        return 1
    hedef.mkdir(parents=True, exist_ok=True)
    for ad, font in fontlar.items():
        yol = hedef / ad
        font.save(yol)
        print(f"[OK] {yol} {yol.stat().st_size // 1024} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
