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
grup dönüşümü yok. Renkli katmanlar tek listeden (renkli_parcalar) hem vektöre
hem PNG'ye çizilen SVG'ye yazılır.

Aynı pompa durum uygulamasının ikonlarında da var (admin_panel/scripts/ikon_uret.py);
renkler lib/theme/pano.dart ile aynı. Biri değişirse öbürleri de değişmeli.

Kullanım (fullet_flutter klasöründe): python tool/ikon_uret.py
Gerekenler: PNG'ler için başsız Chrome (--chrome ile yolu verilebilir) ve Pillow
(12.3 ile üretildi). Çıktı bayt bayt yeniden üretilebilir.
"""
from __future__ import annotations

import argparse
import math
import pathlib
import subprocess
import tempfile
from dataclasses import dataclass

from PIL import Image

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

TUVAL = 108.0  # uyarlanabilir ikon ızgarası
ESKI_ANDROID_BOYUTLARI = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}

# Bildirim küçük ikonu: 24 dp tuval, siluet genişliği 22 dp (durum çubuğu
# ikonlarının canlı alanı).
BILDIRIM_TUVAL = 24.0
BILDIRIM_GENISLIK = 22.0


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

    def a(px: float, py: float) -> str:
        return f"A{_s(r)},{_s(r)} 0 0 {1 if saat_yonu else 0} {_s(px)},{_s(py)}"

    if saat_yonu:
        return (f"M{_s(x + r)},{_s(y)}H{_s(x + w - r)}{a(x + w, y + r)}V{_s(y + h - r)}{a(x + w - r, y + h)}"
                f"H{_s(x + r)}{a(x, y + h - r)}V{_s(y + r)}{a(x + r, y)}Z")
    return (f"M{_s(x + r)},{_s(y)}{a(x, y + r)}V{_s(y + h - r)}{a(x + r, y + h)}"
            f"H{_s(x + w - r)}{a(x + w, y + h - r)}V{_s(y + r)}{a(x + w - r, y)}H{_s(x + r)}Z")


def _egri_noktalari(noktalar, adim: int = 64):
    """Kübik Bézier parçalarının üstünden örnekler (kaynak koordinatlarında)."""
    for i in range(0, len(noktalar) - 1, 3):
        p0, p1, p2, p3 = noktalar[i:i + 4]
        for k in range(adim + 1):
            t = k / adim
            u = 1 - t
            yield (u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
                   u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1])


def _kose_merkezleri(kutu):
    x, y, w, h, r = kutu
    return [(x + r, y + r), (x + w - r, y + r), (x + r, y + h - r), (x + w - r, y + h - r)]


def guvenli_alan_denetimi(d: Donusum) -> list[str]:
    """Her parçanın en uzak noktası, çizgi kalınlığıyla, güvenli dairenin içinde mi."""
    merkez = (d.mx, d.my)

    def uzak(noktalar) -> float:
        return max(math.dist(merkez, d.nokta(*p)) for p in noktalar)

    olcumler = {
        "kıvrım": (uzak(_egri_noktalari(KIVRIM)), KIVRIM_KALINLIK / 2),
        "hortum": (uzak(_egri_noktalari(HORTUM)), HORTUM_KALINLIK / 2),
        "kol": (uzak(KOL), KOL_KENAR / 2),
        "gövde": (uzak(_kose_merkezleri(GOVDE)), GOVDE[4]),
    }
    tasan = []
    for ad, (uzaklik, pay) in olcumler.items():
        if uzaklik + d.uzunluk(pay) > GUVENLI_YARICAP + 1e-6:
            tasan.append(f"{ad}: {uzaklik + d.uzunluk(pay):.1f} > {GUVENLI_YARICAP}")
    return tasan


@dataclass(frozen=True)
class Parca:
    """Bir katman: yol verisi ve dolgusu ya da çizgisi (uçlar ve birleşimler yuvarlak)."""
    veri: str
    dolgu: str | None = None
    cizgi: str | None = None
    kalinlik: float = 0


def renkli_parcalar(d: Donusum) -> list[Parca]:
    """Ön katman, alttan üste; zemin (mürekkep) arka katmanda."""
    return [
        Parca(egri(d, KIVRIM), cizgi=KEHRIBAR, kalinlik=d.uzunluk(KIVRIM_KALINLIK)),
        # Boşluk arka katmanla aynı renkte: kıvrımı gövdenin çevresinde keser.
        Parca(yuvarlak_dikdortgen(d, BOSLUK), dolgu=MUREKKEP),
        Parca(cokgen(d, KOL), dolgu=MUREKKEP_ACIK, cizgi=MUREKKEP_ACIK, kalinlik=d.uzunluk(KOL_KENAR)),
        Parca(egri(d, HORTUM), cizgi=MUREKKEP_ACIK, kalinlik=d.uzunluk(HORTUM_KALINLIK)),
        Parca(yuvarlak_dikdortgen(d, GOVDE), dolgu=MUREKKEP_ACIK),
        Parca(yuvarlak_dikdortgen(d, EKRAN), dolgu=KEHRIBAR),
    ]


# --------------------------------------------------------------------------- vektör

def _vektor(boyut_dp: float, tuval: float, govde_xml: str, etiket: str) -> str:
    return (f'<?xml version="1.0" encoding="utf-8"?>\n'
            f"<!-- {etiket} tool/ikon_uret.py üretir; elle düzenlemeyin. -->\n"
            f'<vector xmlns:android="http://schemas.android.com/apk/res/android"\n'
            f'    android:width="{_s(boyut_dp)}dp"\n    android:height="{_s(boyut_dp)}dp"\n'
            f'    android:viewportWidth="{_s(tuval)}"\n    android:viewportHeight="{_s(tuval)}">\n'
            f"{govde_xml}</vector>\n")


def _yol(p: Parca, dolgu_kurali: str | None = None, girinti: str = "    ") -> str:
    oz = [f'android:pathData="{p.veri}"']
    if p.dolgu:
        oz.append(f'android:fillColor="{p.dolgu}"')
    if dolgu_kurali:
        oz.append(f'android:fillType="{dolgu_kurali}"')
    if p.cizgi:
        oz += [f'android:strokeColor="{p.cizgi}"', f'android:strokeWidth="{_s(p.kalinlik)}"',
               'android:strokeLineCap="round"', 'android:strokeLineJoin="round"']
    ic = girinti + "    "
    return f"{girinti}<path\n" + "".join(f"{ic}{o}\n" for o in oz[:-1]) + f"{ic}{oz[-1]} />\n"


def on_katman(d: Donusum) -> str:
    return "".join(_yol(p) for p in renkli_parcalar(d))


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
        _yol(Parca(egri(d, KIVRIM), cizgi=renk, kalinlik=d.uzunluk(KIVRIM_KALINLIK)), girinti="        "),
        "    </group>\n",
        _yol(Parca(cokgen(d, KOL), dolgu=renk, cizgi=renk, kalinlik=d.uzunluk(KOL_KENAR))),
        _yol(Parca(egri(d, HORTUM), cizgi=renk, kalinlik=d.uzunluk(HORTUM_KALINLIK))),
        _yol(Parca(govde_delikli, dolgu=renk), dolgu_kurali="evenOdd"),
    ])


# --------------------------------------------------------------------------- SVG

def _svg_yol(p: Parca) -> str:
    oz = [f'd="{p.veri}"', f'fill="{p.dolgu or "none"}"']
    if p.cizgi:
        oz += [f'stroke="{p.cizgi}"', f'stroke-width="{_s(p.kalinlik)}"',
               'stroke-linecap="round"', 'stroke-linejoin="round"']
    return f"<path {' '.join(oz)}/>"


def svg_tam(d: Donusum, kutu: tuple[float, float, float, float], yaricap: float = 0) -> str:
    """Tam renkli ikon: mürekkep zemin + ön katman, isteğe bağlı yuvarlak köşeli kırpma."""
    x, y, w, h = kutu
    icerik = (f'<rect x="0" y="0" width="{_s(TUVAL)}" height="{_s(TUVAL)}" fill="{MUREKKEP}"/>'
              + "".join(_svg_yol(p) for p in renkli_parcalar(d)))
    if yaricap:
        icerik = (f'<defs><clipPath id="k"><rect x="{_s(x)}" y="{_s(y)}" width="{_s(w)}" height="{_s(h)}" '
                  f'rx="{_s(yaricap)}"/></clipPath></defs><g clip-path="url(#k)">{icerik}</g>')
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{" ".join(_s(v) for v in kutu)}">{icerik}</svg>'


def png(chrome: str, svg_metni: str, boyut: int, hedef: pathlib.Path) -> None:
    with tempfile.TemporaryDirectory() as klasor:
        html = pathlib.Path(klasor) / "i.html"
        boyutlu = svg_metni.replace("<svg ", f'<svg width="{boyut}" height="{boyut}" ', 1)
        html.write_text('<!doctype html><html><body style="margin:0;background:transparent">'
                        f'<div style="width:{boyut}px;height:{boyut}px">{boyutlu}</div></body></html>',
                        encoding="utf-8")
        hedef.parent.mkdir(parents=True, exist_ok=True)
        sonuc = subprocess.run([chrome, "--headless", "--disable-gpu", "--hide-scrollbars",
                                "--force-device-scale-factor=1", f"--window-size={boyut},{boyut}",
                                "--default-background-color=00000000", f"--screenshot={hedef}", html.as_uri()],
                               capture_output=True, text=True)
        if sonuc.returncode:
            raise SystemExit(f"Chrome {hedef.name} çizemedi ({sonuc.returncode}): {sonuc.stderr.strip()[-500:]}")
    _rgba_yap(hedef)
    with Image.open(hedef) as resim:
        if resim.size != (boyut, boyut) or resim.mode != "RGBA":
            raise SystemExit(f"{hedef}: {resim.size} {resim.mode}; beklenen {boyut}x{boyut} RGBA")


def _rgba_yap(yol: pathlib.Path) -> None:
    """Chrome tamamen opak görüntüyü RGB kaydeder; Play 32 bit (alfalı) PNG ister."""
    with Image.open(yol) as resim:
        if resim.mode == "RGBA":
            return
        if resim.mode != "RGB":
            raise SystemExit(f"{yol}: beklenmeyen PNG kipi {resim.mode}")
        rgba = resim.convert("RGBA")
    rgba.save(yol, optimize=True)


def yaz(yol: pathlib.Path, metin: str) -> None:
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(metin, encoding="utf-8", newline="\n")
    print(f"yazıldı {yol.relative_to(KOK)}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--chrome", default=r"C:\Program Files\Google\Chrome\Application\chrome.exe")
    ap.add_argument("--yalniz-vektor", action="store_true", help="PNG'leri çizme")
    args = ap.parse_args()

    ikon = Donusum(OLCEK, TUVAL / 2, TUVAL / 2)
    tasan = guvenli_alan_denetimi(ikon)
    if tasan:
        raise SystemExit("güvenli alanı taşıyor: " + "; ".join(tasan))

    # Bildirim ikonu: siluetin kaynaktaki sınırları (kıvrımın iki ucu, gövde
    # üstü, kıvrım altı) BILDIRIM_GENISLIK'e ölçeklenip tuvalin ortasına gelir.
    sol = KIVRIM[0][0] - KIVRIM_KALINLIK / 2
    sag = KIVRIM[-1][0] + KIVRIM_KALINLIK / 2
    ust = GOVDE[1]
    alt = KIVRIM[0][1] + KIVRIM_KALINLIK / 2
    oran = BILDIRIM_GENISLIK / (sag - sol)
    orta = BILDIRIM_TUVAL / 2
    bildirim = Donusum(oran, orta - ((sol + sag) / 2 - KAYNAK_MERKEZ[0]) * oran,
                       orta - ((ust + alt) / 2 - KAYNAK_MERKEZ[1]) * oran)

    yaz(RES / "drawable" / "ic_launcher_foreground.xml",
        _vektor(TUVAL, TUVAL, on_katman(ikon), "Uyarlanabilir ikon ön katmanı."))
    yaz(RES / "drawable" / "ic_launcher_monochrome.xml",
        _vektor(TUVAL, TUVAL, tek_renk(ikon, TUVAL), "Android 13+ temalı ikon: sistem yalnızca alfayı kullanır."))
    yaz(RES / "drawable" / "ic_stat_fullet.xml",
        _vektor(BILDIRIM_TUVAL, BILDIRIM_TUVAL, tek_renk(bildirim, BILDIRIM_TUVAL),
                "Bildirim küçük ikonu: beyaz siluet, saydam zemin."))
    yaz(RES / "values" / "ic_launcher_background.xml",
        '<?xml version="1.0" encoding="utf-8"?>\n<!-- tool/ikon_uret.py üretir; elle düzenlemeyin. -->\n'
        f'<resources>\n    <color name="ic_launcher_background">{MUREKKEP}</color>\n</resources>\n')
    yaz(RES / "mipmap-anydpi-v26" / "ic_launcher.xml",
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<!-- tool/ikon_uret.py üretir; elle düzenlemeyin. monochrome Android 13+ (temalı ikonlar). -->\n'
        '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
        '    <background android:drawable="@color/ic_launcher_background" />\n'
        '    <foreground android:drawable="@drawable/ic_launcher_foreground" />\n'
        '    <monochrome android:drawable="@drawable/ic_launcher_monochrome" />\n'
        '</adaptive-icon>\n')
    if args.yalniz_vektor:
        return
    # Android 7: görünen 72'lik alan, eski ikon gibi yuvarlak köşeli kare.
    gorunen = (18.0, 18.0, 72.0, 72.0)
    eski = svg_tam(ikon, gorunen, yaricap=72 * 0.2)
    for yogunluk, boyut in ESKI_ANDROID_BOYUTLARI.items():
        hedef = RES / f"mipmap-{yogunluk}" / "ic_launcher.png"
        png(args.chrome, eski, boyut, hedef)
        print(f"çizildi {hedef.relative_to(KOK)} ({boyut} px)")
    # Play: tam kare, köşeleri mağaza yuvarlar.
    hedef = KOK / "assets" / "brand" / "fullet_play_icon_512.png"
    png(args.chrome, svg_tam(ikon, gorunen), 512, hedef)
    print(f"çizildi {hedef.relative_to(KOK)} (512 px)")


if __name__ == "__main__":
    main()
