"""Fullet uygulama ikonları: "Beyaz pompa", Pano renkleri.

Bugünkü (1.0.x) ikonun pompası, aynı geometriyle; petrol yeşili yerine mürekkep
siyahı, yeşil vurgular yerine kehribar. Üretilenler (fullet_flutter köküne göre):

  android/app/src/main/res/
    drawable/ic_launcher_foreground.xml   uyarlanabilir ikonun ön katmanı (vektör)
    drawable/ic_launcher_monochrome.xml   Android 13+ temalı ikon (tek renk)
    drawable/ic_stat_fullet.xml           bildirim küçük ikonu (beyaz siluet)
    values/ic_launcher_background.xml     arka katman rengi
    mipmap-anydpi-v26/ic_launcher.xml     katmanlar (Android 8+)
    mipmap-*/ic_launcher.png              Android 7 (API 24-25) için PNG
  assets/brand/fullet_play_icon_512.png   Play mağaza ikonu, uygulama içi marka görseli

Ölçüler Android uyarlanabilir ikon ızgarasında: 108 birimlik tuval, görünen alan
ortadaki 72x72, güvenli alan merkezden 33 birim yarıçaplı daire. Pompa 512 px'lik
eski ikondan ölçüldü (gövde x 150–325, y 100–375; ekran x 188–287, y 139–217) ve
0,14 ölçekle ortalanır. Bütün koordinatlar önceden dönüştürülür: vektör XML'de
grup dönüşümü yok, PNG'ye çizilen SVG ile birebir aynı yollar.

Kullanım (fullet_flutter klasöründe): python tool/ikon_uret.py
PNG'ler başsız Chrome ile çizilir (--chrome ile yolu verilebilir).
"""
from __future__ import annotations

import argparse
import math
import pathlib
import struct
import subprocess
import tempfile
import zlib
from dataclasses import dataclass

KOK = pathlib.Path(__file__).resolve().parent.parent
RES = KOK / "android" / "app" / "src" / "main" / "res"

MUREKKEP = "#111111"
MUREKKEP_ACIK = "#F5F5F2"
KEHRIBAR = "#FFB000"

GUVENLI_YARICAP = 33.0
KAYNAK_MERKEZ = (254.5, 253.0)  # 512 px'lik kaynakta pompanın ortası
OLCEK = 0.14

# 512 px'lik kaynaktaki parçalar.
KIVRIM = [(86, 385), (140, 368), (240, 380), (310, 374), (360, 370), (400, 352), (432, 326)]
KIVRIM_KALINLIK = 28
HORTUM = [(345, 190), (388, 203), (413, 240), (409, 285), (406, 320), (385, 340), (358, 350)]
HORTUM_KALINLIK = 31
KOL = [(325, 146), (392, 190), (383, 213), (325, 198)]
KOL_KENAR = 6
GOVDE = (150, 100, 175, 275, 30)          # x, y, genişlik, yükseklik, köşe
EKRAN = (188, 139, 99, 78, 13)
# Kıvrım gövdenin altından geçer; gövdenin çevresinde 9 px boşluk ikisini ayırır.
BOSLUK = (141, 91, 193, 293, 38)

LEGACY = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}


@dataclass(frozen=True)
class Donusum:
    """512 px'lik kaynaktan hedef tuvale: p' = merkez + (p - kaynak merkezi) * ölçek."""
    olcek: float
    mx: float
    my: float

    def nokta(self, x: float, y: float) -> tuple[float, float]:
        return self.mx + (x - KAYNAK_MERKEZ[0]) * self.olcek, self.my + (y - KAYNAK_MERKEZ[1]) * self.olcek

    def uzunluk(self, d: float) -> float:
        return d * self.olcek


def _s(v: float) -> str:
    return f"{v:.3f}".rstrip("0").rstrip(".")


def _xy(p: tuple[float, float]) -> str:
    return f"{_s(p[0])},{_s(p[1])}"


def egri(d: Donusum, noktalar) -> str:
    """Başlangıç + üçlü kontrol noktası grupları: M p0 C p1 p2 p3 C ..."""
    t = [d.nokta(*p) for p in noktalar]
    parca = [f"M{_xy(t[0])}"]
    for i in range(1, len(t), 3):
        parca.append("C" + " ".join(_xy(p) for p in t[i:i + 3]))
    return "".join(parca)


def cokgen(d: Donusum, noktalar) -> str:
    t = [d.nokta(*p) for p in noktalar]
    return "M" + "L".join(_xy(p) for p in t) + "Z"


def yuvarlak_dikdortgen(d: Donusum, kutu, saat_yonu: bool = True) -> str:
    """Saat yönünde (ekranda) ya da tersine çizilen yuvarlak köşeli dikdörtgen.

    Ters yönlü olan, saat yönündeki bir dış çerçevenin içinde sıfırdan farklı
    (nonzero) dolgu kuralıyla delik açar: VectorDrawable'ın clip-path'i yalnızca
    bu kuralı bilir.
    """
    x, y, w, h, r = kutu
    (x, y), w, h, r = d.nokta(x, y), d.uzunluk(w), d.uzunluk(h), d.uzunluk(r)
    a = lambda px, py: f"A{_s(r)},{_s(r)} 0 0 {1 if saat_yonu else 0} {_s(px)},{_s(py)}"
    if saat_yonu:
        return (f"M{_s(x + r)},{_s(y)}H{_s(x + w - r)}{a(x + w, y + r)}V{_s(y + h - r)}{a(x + w - r, y + h)}"
                f"H{_s(x + r)}{a(x, y + h - r)}V{_s(y + r)}{a(x + r, y)}Z")
    return (f"M{_s(x + r)},{_s(y)}{a(x, y + r)}V{_s(y + h - r)}{a(x + r, y + h)}"
            f"H{_s(x + w - r)}{a(x + w, y + h - r)}V{_s(y + r)}{a(x + w - r, y)}H{_s(x + r)}Z")


def guvenli_alan_denetimi(d: Donusum) -> list[str]:
    """Her parçanın en uzak noktası güvenli dairenin içinde mi (kalınlık payıyla)."""
    merkez = (d.mx, d.my)
    olcumler = {
        "kıvrım uçları": (max(math.dist(merkez, d.nokta(*p)) for p in (KIVRIM[0], KIVRIM[-1])), KIVRIM_KALINLIK / 2),
        "hortum": (math.dist(merkez, d.nokta(409, 285)), HORTUM_KALINLIK / 2),
        "gövde köşeleri": (max(math.dist(merkez, d.nokta(x, y)) for x, y in ((180, 130), (295, 130), (180, 345), (295, 345))), 30),
    }
    tasan = []
    for ad, (uzak, pay) in olcumler.items():
        if uzak + d.uzunluk(pay) > GUVENLI_YARICAP + 1e-6:
            tasan.append(f"{ad}: {uzak + d.uzunluk(pay):.1f} > {GUVENLI_YARICAP}")
    return tasan


# --------------------------------------------------------------------------- vektör

def _vektor(boyut_dp: int, tuval: float, govde_xml: str, etiket: str) -> str:
    return (f'<?xml version="1.0" encoding="utf-8"?>\n'
            f"<!-- {etiket} tool/ikon_uret.py üretir; elle düzenlemeyin. -->\n"
            f'<vector xmlns:android="http://schemas.android.com/apk/res/android"\n'
            f'    android:width="{boyut_dp}dp"\n    android:height="{boyut_dp}dp"\n'
            f'    android:viewportWidth="{_s(tuval)}"\n    android:viewportHeight="{_s(tuval)}">\n'
            f"{govde_xml}</vector>\n")


def _yol(veri: str, dolgu: str | None = None, cizgi: str | None = None, kalinlik: float = 0,
         dolgu_kurali: str | None = None, girinti: str = "    ") -> str:
    oz = [f'android:pathData="{veri}"']
    if dolgu:
        oz.append(f'android:fillColor="{dolgu}"')
    if dolgu_kurali:
        oz.append(f'android:fillType="{dolgu_kurali}"')
    if cizgi:
        oz += [f'android:strokeColor="{cizgi}"', f'android:strokeWidth="{_s(kalinlik)}"',
               'android:strokeLineCap="round"', 'android:strokeLineJoin="round"']
    ic = girinti + "    "
    return f"{girinti}<path\n" + "".join(f"{ic}{o}\n" for o in oz[:-1]) + f"{ic}{oz[-1]} />\n"


def on_katman(d: Donusum) -> str:
    """Renkli ön katman; zemin arka katmanda (mürekkep)."""
    return "".join([
        _yol(egri(d, KIVRIM), cizgi=KEHRIBAR, kalinlik=d.uzunluk(KIVRIM_KALINLIK)),
        # Boşluk arka katmanla aynı renkte: kıvrımı gövdenin çevresinde keser.
        _yol(yuvarlak_dikdortgen(d, BOSLUK), dolgu=MUREKKEP),
        _yol(cokgen(d, KOL), dolgu=MUREKKEP_ACIK, cizgi=MUREKKEP_ACIK, kalinlik=d.uzunluk(KOL_KENAR)),
        _yol(egri(d, HORTUM), cizgi=MUREKKEP_ACIK, kalinlik=d.uzunluk(HORTUM_KALINLIK)),
        _yol(yuvarlak_dikdortgen(d, GOVDE), dolgu=MUREKKEP_ACIK),
        _yol(yuvarlak_dikdortgen(d, EKRAN), dolgu=KEHRIBAR),
    ])


def tek_renk(d: Donusum, tuval: float, renk: str = "#FFFFFF") -> str:
    """Saydam zeminde tek renk siluet: ekran gövdede delik, kıvrım gövdenin çevresinde kesik.

    Temalı ikon ve bildirim ikonu yalnızca alfa kanalını kullanır; boşluğu zemin
    rengiyle boyamak işe yaramaz, gerçekten delik açılmalı.
    """
    dis = f"M0,0H{_s(tuval)}V{_s(tuval)}H0Z"
    kesik = dis + yuvarlak_dikdortgen(d, BOSLUK, saat_yonu=False)
    govde_delikli = yuvarlak_dikdortgen(d, GOVDE) + yuvarlak_dikdortgen(d, EKRAN)
    return "".join([
        "    <group>\n",
        f'        <clip-path android:pathData="{kesik}" />\n',
        _yol(egri(d, KIVRIM), cizgi=renk, kalinlik=d.uzunluk(KIVRIM_KALINLIK), girinti="        "),
        "    </group>\n",
        _yol(cokgen(d, KOL), dolgu=renk, cizgi=renk, kalinlik=d.uzunluk(KOL_KENAR)),
        _yol(egri(d, HORTUM), cizgi=renk, kalinlik=d.uzunluk(HORTUM_KALINLIK)),
        _yol(govde_delikli, dolgu=renk, dolgu_kurali="evenOdd"),
    ])


# --------------------------------------------------------------------------- SVG

def svg_tam(d: Donusum, kutu: str, yaricap: float = 0) -> str:
    """Tam renkli ikon: mürekkep zemin + ön katman, isteğe bağlı yuvarlak köşeli kırpma."""
    x, y, w, h = (float(v) for v in kutu.split())
    parcalar = [
        f'<rect x="0" y="0" width="108" height="108" fill="{MUREKKEP}"/>',
        f'<path d="{egri(d, KIVRIM)}" fill="none" stroke="{KEHRIBAR}" stroke-width="{_s(d.uzunluk(KIVRIM_KALINLIK))}" stroke-linecap="round" stroke-linejoin="round"/>',
        f'<path d="{yuvarlak_dikdortgen(d, BOSLUK)}" fill="{MUREKKEP}"/>',
        f'<path d="{cokgen(d, KOL)}" fill="{MUREKKEP_ACIK}" stroke="{MUREKKEP_ACIK}" stroke-width="{_s(d.uzunluk(KOL_KENAR))}" stroke-linejoin="round"/>',
        f'<path d="{egri(d, HORTUM)}" fill="none" stroke="{MUREKKEP_ACIK}" stroke-width="{_s(d.uzunluk(HORTUM_KALINLIK))}" stroke-linecap="round" stroke-linejoin="round"/>',
        f'<path d="{yuvarlak_dikdortgen(d, GOVDE)}" fill="{MUREKKEP_ACIK}"/>',
        f'<path d="{yuvarlak_dikdortgen(d, EKRAN)}" fill="{KEHRIBAR}"/>',
    ]
    icerik = "".join(parcalar)
    if yaricap:
        icerik = (f'<defs><clipPath id="k"><rect x="{_s(x)}" y="{_s(y)}" width="{_s(w)}" height="{_s(h)}" rx="{_s(yaricap)}"/></clipPath></defs>'
                  f'<g clip-path="url(#k)">{icerik}</g>')
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{kutu}">{icerik}</svg>'


def png(chrome: str, svg_metni: str, boyut: int, hedef: pathlib.Path) -> None:
    with tempfile.TemporaryDirectory() as klasor:
        html = pathlib.Path(klasor) / "i.html"
        boyutlu = svg_metni.replace("<svg ", f'<svg width="{boyut}" height="{boyut}" ', 1)
        html.write_text('<!doctype html><html><body style="margin:0;background:transparent">'
                        f'<div style="width:{boyut}px;height:{boyut}px">{boyutlu}</div></body></html>', encoding="utf-8")
        hedef.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([chrome, "--headless", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
                        f"--window-size={boyut},{boyut}", "--default-background-color=00000000",
                        f"--screenshot={hedef}", html.as_uri()], check=True, capture_output=True)
    _rgba_yap(hedef)
    with open(hedef, "rb") as f:
        baslik = f.read(26)
    w, h = struct.unpack(">II", baslik[16:24])
    if (w, h) != (boyut, boyut) or baslik[25] != 6:
        raise SystemExit(f"{hedef}: {w}x{h}, renk tipi {baslik[25]}; beklenen {boyut}x{boyut} RGBA")


def _rgba_yap(yol: pathlib.Path) -> None:
    """Chrome tamamen opak görüntüyü RGB kaydeder; Play 32 bit (alfalı) PNG ister."""
    veri = yol.read_bytes()
    parcalar, i = {}, 8
    while i < len(veri):
        uzunluk, tur = struct.unpack(">I4s", veri[i:i + 8])
        parcalar.setdefault(tur, []).append(veri[i + 8:i + 8 + uzunluk])
        i += 12 + uzunluk
    w, h, derinlik, renk, _, _, gecisli = struct.unpack(">IIBBBBB", parcalar[b"IHDR"][0])
    if renk == 6:
        return
    if (derinlik, renk, gecisli) != (8, 2, 0):
        raise SystemExit(f"{yol}: beklenmeyen PNG biçimi (derinlik {derinlik}, renk {renk}, geçişli {gecisli})")
    ham, bpp, satir = zlib.decompress(b"".join(parcalar[b"IDAT"])), 3, w * 3
    onceki, cikti = bytearray(satir), bytearray()
    for y in range(h):
        filtre, s = ham[y * (satir + 1)], bytearray(ham[y * (satir + 1) + 1:(y + 1) * (satir + 1)])
        for x in range(satir):
            a = s[x - bpp] if x >= bpp else 0
            b, c = onceki[x], onceki[x - bpp] if x >= bpp else 0
            if filtre == 1:
                s[x] = (s[x] + a) & 255
            elif filtre == 2:
                s[x] = (s[x] + b) & 255
            elif filtre == 3:
                s[x] = (s[x] + (a + b) // 2) & 255
            elif filtre == 4:
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                s[x] = (s[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        cikti.append(0)
        for x in range(0, satir, 3):
            cikti += s[x:x + 3] + b"\xff"
        onceki = s

    def parca(tur: bytes, icerik: bytes) -> bytes:
        return struct.pack(">I", len(icerik)) + tur + icerik + struct.pack(">I", zlib.crc32(tur + icerik))

    yol.write_bytes(b"\x89PNG\r\n\x1a\n" + parca(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
                    + parca(b"IDAT", zlib.compress(bytes(cikti), 9)) + parca(b"IEND", b""))


def yaz(yol: pathlib.Path, metin: str) -> None:
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(metin, encoding="utf-8", newline="\n")
    print(f"yazıldı {yol.relative_to(KOK)}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--chrome", default=r"C:\Program Files\Google\Chrome\Application\chrome.exe")
    ap.add_argument("--yalniz-vektor", action="store_true", help="PNG'leri çizme")
    args = ap.parse_args()

    ikon = Donusum(OLCEK, 54, 54)
    tasan = guvenli_alan_denetimi(ikon)
    if tasan:
        raise SystemExit("güvenli alanı taşıyor: " + "; ".join(tasan))

    # Bildirim ikonu: 24 dp, siluet genişliği 22 dp (durum çubuğu ikonlarının canlı alanı).
    sol, sag = ikon.nokta(KIVRIM[0][0] - KIVRIM_KALINLIK / 2, 0)[0], ikon.nokta(KIVRIM[-1][0] + KIVRIM_KALINLIK / 2, 0)[0]
    ust, alt = ikon.nokta(0, GOVDE[1])[1], ikon.nokta(0, KIVRIM[0][1] + KIVRIM_KALINLIK / 2)[1]
    bildirim_tuval = 24.0
    bildirim_olcek = OLCEK * 22.0 / (sag - sol)
    bildirim = Donusum(bildirim_olcek, 12 - ((sol + sag) / 2 - 54) * 22.0 / (sag - sol),
                       12 - ((ust + alt) / 2 - 54) * 22.0 / (sag - sol))

    yaz(RES / "drawable" / "ic_launcher_foreground.xml",
        _vektor(108, 108, on_katman(ikon), "Uyarlanabilir ikon ön katmanı."))
    yaz(RES / "drawable" / "ic_launcher_monochrome.xml",
        _vektor(108, 108, tek_renk(ikon, 108), "Android 13+ temalı ikon: sistem yalnızca alfayı kullanır."))
    yaz(RES / "drawable" / "ic_stat_fullet.xml",
        _vektor(24, bildirim_tuval, tek_renk(bildirim, bildirim_tuval), "Bildirim küçük ikonu: beyaz siluet, saydam zemin."))
    yaz(RES / "values" / "ic_launcher_background.xml",
        '<?xml version="1.0" encoding="utf-8"?>\n<!-- tool/ikon_uret.py üretir. -->\n<resources>\n'
        f'    <color name="ic_launcher_background">{MUREKKEP}</color>\n</resources>\n')
    yaz(RES / "mipmap-anydpi-v26" / "ic_launcher.xml",
        '<?xml version="1.0" encoding="utf-8"?>\n<!-- tool/ikon_uret.py üretir. monochrome Android 13+ (temalı ikonlar). -->\n'
        '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
        '    <background android:drawable="@color/ic_launcher_background" />\n'
        '    <foreground android:drawable="@drawable/ic_launcher_foreground" />\n'
        '    <monochrome android:drawable="@drawable/ic_launcher_monochrome" />\n'
        '</adaptive-icon>\n')
    if args.yalniz_vektor:
        return
    # Android 7: görünen 72'lik alan, eski ikon gibi yuvarlak köşeli kare.
    eski = svg_tam(ikon, "18 18 72 72", yaricap=72 * 0.2)
    for yogunluk, boyut in LEGACY.items():
        hedef = RES / f"mipmap-{yogunluk}" / "ic_launcher.png"
        png(args.chrome, eski, boyut, hedef)
        print(f"çizildi {hedef.relative_to(KOK)} ({boyut} px)")
    # Play: tam kare, köşeleri mağaza yuvarlar.
    hedef = KOK / "assets" / "brand" / "fullet_play_icon_512.png"
    png(args.chrome, svg_tam(ikon, "18 18 72 72"), 512, hedef)
    print(f"çizildi {hedef.relative_to(KOK)} (512 px)")


if __name__ == "__main__":
    main()
