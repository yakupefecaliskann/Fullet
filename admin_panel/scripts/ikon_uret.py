"""Fullet Durum ikonları: pompa SVG'si → public/ altına favicon.svg ve PNG'ler.

Pompa, uygulama ikonunun geometrisidir (fullet_flutter/tool/ikon_uret.py: mavi
zeminde beyaz pompa); biri değişirse öbürü de değişmeli. Durum uygulaması ana
ekranda onunla karışmasın diye ters renklidir: beyaz zeminde mavi pompa.
PNG'ler başsız Chrome ile çizilir.

Kullanım (depo kökünden): python admin_panel/scripts/ikon_uret.py
Chrome başka yerdeyse CHROME ortam değişkeniyle verilir.
"""
import os
import pathlib
import struct
import subprocess
import tempfile

BEYAZ = "#FFFFFF"
MAVI = "#1748D6"
GOLGE = "#0D35BA"      # gövdenin sağ kenarı
LACIVERT = "#0F2F94"   # ekran
NANE = "#7CF0C8"       # fiyat satırları
HEDEF = pathlib.Path(__file__).resolve().parents[1] / "public"
CHROME = os.environ.get("CHROME", r"C:\Program Files\Google\Chrome\Application\chrome.exe")
# 108'lik uyarlanabilir ikon tuvali; pompa 0,98 ölçekle ortalanır ve platformun hiç
# kırpmadığı 33 birim yarıçaplı daireye sığar (uygulamanın betiği bunu ölçer).
ICERIK = "".join([
    f'<rect width="108" height="108" fill="{BEYAZ}"/>',
    '<g transform="translate(54 54) scale(.98) translate(-54.15 -54.5)">',
    '<path d="M59 52H61.5A4 4 0 0 1 65.5 56V66A5 5 0 0 0 75.5 66V46.5C75.5 44 74.6 42.4 73 40.8L65.5 33.5" '
    f'fill="none" stroke="{MAVI}" stroke-width="4.6" stroke-linecap="round" stroke-linejoin="round"/>',
    f'<path d="M69.6 40.5L75.5 44.5V52.5H73A4.5 4.5 0 0 1 68.5 48Z" fill="{LACIVERT}" stroke="{LACIVERT}" '
    'stroke-width="2" stroke-linejoin="round"/>',
    f'<rect x="34" y="30" width="26" height="46" rx="5.5" fill="{MAVI}"/>',
    f'<path d="M54.5 30A5.5 5.5 0 0 1 60 35.5V70.5A5.5 5.5 0 0 1 54.5 76Z" fill="{GOLGE}"/>',
    f'<rect x="30.5" y="73" width="33" height="6" rx="3" fill="{MAVI}"/>',
    f'<rect x="38.5" y="35" width="14.5" height="13" rx="2.6" fill="{LACIVERT}"/>',
    f'<rect x="41" y="38.2" width="9.5" height="2.5" rx="1.25" fill="{NANE}"/>',
    f'<rect x="41" y="42.6" width="6" height="2.5" rx="1.25" fill="{NANE}"/>',
    '</g>',
])


def svg(kutu: str, yaricap: float = 0) -> str:
    # Görünen alan (18 18 72 72) uyarlanabilir ikonun maskesiz kısmıdır; maskable
    # sürüm tam 108'lik tuvali verir, platform kendi biçimiyle kırpar.
    if not yaricap:
        return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{kutu}">{ICERIK}</svg>'
    x, y, w, h = (float(v) for v in kutu.split())
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{kutu}"><defs><clipPath id="k">'
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{yaricap}"/></clipPath></defs>'
            f'<g clip-path="url(#k)">{ICERIK}</g></svg>')


def png(svg_metni: str, boyut: int, ad: str) -> None:
    with tempfile.TemporaryDirectory() as klasor:
        html = pathlib.Path(klasor) / "i.html"
        boyutlu = svg_metni.replace("<svg ", f'<svg width="{boyut}" height="{boyut}" ', 1)
        html.write_text('<!doctype html><html><body style="margin:0;background:transparent">'
                        f'<div style="width:{boyut}px;height:{boyut}px">{boyutlu}</div></body></html>',
                        encoding="utf-8")
        cikti = HEDEF / ad
        subprocess.run([CHROME, "--headless", "--disable-gpu", "--hide-scrollbars", f"--window-size={boyut},{boyut}",
                        "--default-background-color=00000000", f"--screenshot={cikti}", html.as_uri()],
                       check=True, capture_output=True)
        with open(cikti, "rb") as dosya:
            genislik, yukseklik = struct.unpack(">II", dosya.read(24)[16:24])
        assert (genislik, yukseklik) == (boyut, boyut), (ad, genislik, yukseklik)
        print(f"{ad}: {genislik}x{yukseklik}")


if __name__ == "__main__":
    gorunen = "18 18 72 72"
    (HEDEF / "favicon.svg").write_text(svg(gorunen, yaricap=16), encoding="utf-8")
    print("favicon.svg")
    png(svg(gorunen), 192, "icon-192.png")
    png(svg(gorunen), 512, "icon-512.png")
    png(svg("0 0 108 108"), 512, "icon-maskable-512.png")
    png(svg(gorunen), 180, "apple-touch-icon.png")
