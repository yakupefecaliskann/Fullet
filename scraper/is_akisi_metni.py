"""İş akışı dosyalarını YAML ayrıştırıcısı olmadan parçalayan test yardımcıları.

Depoda PyYAML yok; sözleşme testleri (test_bildirim, test_yayin_alarmi) iş
akışlarının metnine bakar. Bir işin bloğu bir sonraki iş başlığında biter:
dosyanın sonuna kadar kesilirse sonraki işlerin satırları (ör. başka bir işin
`secrets.SUPABASE_URL`'i) sınanan işe aitmiş gibi görünür.
"""
from __future__ import annotations

import os
import re

KLASOR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".github", "workflows")
_IS_BASLIGI = re.compile(r"\n  [A-Za-z0-9_-]+:\n")


def oku(ad: str) -> str:
    with open(os.path.join(KLASOR, ad), encoding="utf-8") as dosya:
        return dosya.read()


def is_blogu(metin: str, ad: str) -> str:
    """`jobs` altındaki `ad` işinin metni: başlığından bir sonraki işin başlığına kadar."""
    basla = metin.index(f"\n  {ad}:\n")
    sonraki = _IS_BASLIGI.search(metin, basla + 1)
    return metin[basla:sonraki.start() + 1 if sonraki else len(metin)]


def alt_blok(metin: str, baslik: str, girinti: int) -> list[str]:
    """`baslik` satırının altındaki, `girinti`den derin satırlar (yorumsuz, kırpılmış)."""
    satirlar = metin[metin.index(baslik) + len(baslik):].split("\n")[1:]
    blok = []
    for satir in satirlar:
        if satir.strip() and not satir.startswith(" " * (girinti + 1)):
            break
        if satir.strip() and not satir.strip().startswith("#"):
            blok.append(satir.strip())
    return blok
