"""Fullet Durum ikonları: pompa SVG'si → public/ altına favicon.svg ve PNG'ler.

Pompa, uygulama ikonunun geometrisidir (1.1.0 ikonu "Beyaz pompa": siyah
zeminde beyaz pompa). Durum uygulaması ana ekranda onunla karışmasın diye ters
renklidir: kehribar zeminde siyah pompa. PNG'ler başsız Chrome ile çizilir.

Kullanım (depo kökünden): python admin_panel/scripts/ikon_uret.py
Chrome başka yerdeyse CHROME ortam değişkeniyle verilir.
"""
import math
import os
import pathlib
import struct
import subprocess
import tempfile

KEHRIBAR = "#FFB000"
MUREKKEP = "#111111"
HEDEF = pathlib.Path(__file__).resolve().parents[1] / "public"
CHROME = os.environ.get("CHROME", r"C:\Program Files\Google\Chrome\Application\chrome.exe")
# Uyarlanabilir ikonun 108'lik tuvalinde platformun hiç kırpmadığı güvenli daire.
GUVENLI_R, MERKEZ = 33.0, (54.0, 54.0)


def pompa(arka: str, govde: str, ekran: str, hortum: str, zemin: str) -> str:
    """Uygulama ikonunun pompası (512 px'lik özgün dosyadan ölçülen geometri).

    Gövde x 150–325, y 100–375; ekran x 188–287, y 139–217; kol gövdenin sağ
    üstünden iner, hortum x≈409'a açılıp gövdenin sağ altına döner; zemin
    kıvrımı soldan sağa yükselir. Güvenli daireye sığması için 0,14 ölçekle
    108'lik tuvale ortalanır.
    """
    s, cx, cy = 0.14, 254.5, 253.0

    def tuvalde(x, y):
        return 54 + (x - cx) * s, 54 + (y - cy) * s

    for noktalar, pay in (([tuvalde(86, 385), tuvalde(432, 326)], 14 * s),
                          ([tuvalde(180, 130), tuvalde(295, 130)], 30 * s),
                          ([tuvalde(409, 285)], 16 * s)):
        assert max(math.dist(MERKEZ, p) for p in noktalar) + pay <= GUVENLI_R, "pompa güvenli daireden taşıyor"
    return "".join([
        f'<rect width="108" height="108" fill="{arka}"/>',
        f'<g transform="translate(54 54) scale({s}) translate({-cx} {-cy})">',
        f'<path d="M86,385 C140,368 240,380 310,374 C360,370 400,352 432,326" fill="none" stroke="{zemin}" '
        'stroke-width="28" stroke-linecap="round"/>',
        # Kıvrım gövdenin altından geçer; zemin renginde ince bir boşluk ikisini ayırır.
        f'<rect x="141" y="91" width="193" height="293" rx="38" fill="{arka}"/>',
        f'<polygon points="325,146 392,190 383,213 325,198" fill="{hortum}" stroke="{hortum}" stroke-width="6" '
        'stroke-linejoin="round"/>',
        f'<path d="M345,190 C388,203 413,240 409,285 C406,320 385,340 358,350" fill="none" stroke="{hortum}" '
        'stroke-width="31" stroke-linecap="round" stroke-linejoin="round"/>',
        f'<rect x="150" y="100" width="175" height="275" rx="30" fill="{govde}"/>',
        f'<rect x="188" y="139" width="99" height="78" rx="13" fill="{ekran}"/>',
        '</g>',
    ])


ICERIK = pompa(KEHRIBAR, MUREKKEP, KEHRIBAR, MUREKKEP, MUREKKEP)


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
