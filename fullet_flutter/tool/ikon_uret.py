"""Fullet uygulama ikonları: mavi zeminde beyaz pompa (1B, 26 Aralık 2026 seçimi).

Hortumu ve tabancasıyla gerçek bir pompa; ekranında iki fiyat satırı. Üretilenler
(fullet_flutter köküne göre):

  android/app/src/main/res/
    drawable/ic_launcher_background.xml   uyarlanabilir ikonun zemini (mavi geçiş)
    drawable/ic_launcher_foreground.xml   uyarlanabilir ikonun ön katmanı (vektör)
    drawable/ic_launcher_monochrome.xml   Android 13+ temalı ikon (tek renk)
    drawable/ic_stat_fullet.xml           bildirim küçük ikonu (beyaz siluet)
    mipmap-anydpi-v26/ic_launcher.xml     katmanlar (Android 8+)
    mipmap-*/ic_launcher.png              Android 7 (API 24-25) için PNG
  assets/brand/fullet_play_icon_512.png   Play mağaza ikonu, uygulama içi marka görseli

Ölçüler Android uyarlanabilir ikon ızgarasında: 108 birimlik tuval, görünen alan
ortadaki 72x72, güvenli alan merkezden 33 birim yarıçaplı daire. Bütün koordinatlar
önceden dönüştürülür: vektör XML'de grup dönüşümü yok. Renkli katmanlar tek listeden
(renkli_parcalar) hem vektöre hem PNG'ye çizilen SVG'ye yazılır.

Aynı pompa durum uygulamasının ikonlarında da var (admin_panel/scripts/ikon_uret.py);
biri değişirse öbürü de değişmeli.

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

# Zemin geçişi, yukarıdan aşağı.
MAVI_UST = "#3676FF"
MAVI_ALT = "#0D35BA"
BEYAZ = "#FFFFFF"
GOLGE = "#DCE6FF"      # gövdenin sağ kenarı
LACIVERT = "#0F2F94"   # ekran
NANE = "#7CF0C8"       # fiyat satırları ve tabanca

GUVENLI_YARICAP = 33.0
KAYNAK_MERKEZ = (54.15, 54.5)  # aşağıdaki çizimin ortası
OLCEK = 0.98

# Çizim (108'lik ızgarada; Donusum ortalar). Dikdörtgen: x, y, genişlik, yükseklik, köşe.
GOVDE = (34, 30, 26, 46, 5.5)
GOLGE_X = 55.3
TABAN = (30.5, 73, 33, 6, 3)
EKRAN = (38.5, 35, 14.5, 13, 2.6)
SATIRLAR = [(41, 38.2, 9.5, 2.5, 1.25), (41, 42.6, 6, 2.5, 1.25)]
# Hortum gövdeden çıkar, aşağı sarkar, tabancaya yükselir. Yay: (yarıçap, saat yönü mü, uç).
HORTUM = [("M", (59, 52)), ("L", (61.5, 52)), ("A", 4, 1, (65.5, 56)), ("L", (65.5, 66)),
          ("A", 5, 0, (75.5, 66)), ("L", (75.5, 46.5)), ("C", (75.5, 44), (74.6, 42.4), (73, 40.8)),
          ("L", (65.5, 33.5))]
HORTUM_KALINLIK = 4.6
TABANCA = [("M", (69.6, 40.5)), ("L", (75.5, 44.5)), ("L", (75.5, 52.5)), ("L", (73, 52.5)),
           ("A", 4.5, 1, (68.5, 48)), ("Z",)]
TABANCA_KENAR = 2

TUVAL = 108.0  # uyarlanabilir ikon ızgarası
ESKI_ANDROID_BOYUTLARI = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}

# Bildirim küçük ikonu: 24 dp tuval, siluet yüksekliği 22 dp (durum çubuğu
# ikonlarının canlı alanı).
BILDIRIM_TUVAL = 24.0
BILDIRIM_YUKSEKLIK = 22.0


@dataclass(frozen=True)
class Donusum:
    """Çizimden hedef tuvale: p' = merkez + (p - kaynak merkezi) * ölçek."""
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


def yol(d: Donusum, komutlar) -> str:
    """Komut listesini (M, L, C, A, Z) dönüştürülmüş yol verisine yazar."""
    parca = []
    for ad, *deger in komutlar:
        if ad == "A":
            r, saat_yonu, uc = deger
            r = _s(d.uzunluk(r))
            parca.append(f"A{r},{r} 0 0 {saat_yonu} {_xy(d.nokta(*uc))}")
        else:
            parca.append(ad + " ".join(_xy(d.nokta(*p)) for p in deger))
    return "".join(parca)


def yuvarlak_dikdortgen(d: Donusum, kutu) -> str:
    x, y, w, h, r = kutu
    return yol(d, [("M", (x + r, y)), ("L", (x + w - r, y)), ("A", r, 1, (x + w, y + r)), ("L", (x + w, y + h - r)),
                   ("A", r, 1, (x + w - r, y + h)), ("L", (x + r, y + h)), ("A", r, 1, (x, y + h - r)),
                   ("L", (x, y + r)), ("A", r, 1, (x + r, y)), ("Z",)])


def golge(d: Donusum) -> str:
    """Gövdenin sağ kenarındaki şerit; gövdenin köşelerini izler."""
    x, y, w, h, r = GOVDE
    return yol(d, [("M", (GOLGE_X - 0.8, y)), ("L", (x + w - r, y)), ("A", r, 1, (x + w, y + r)),
                   ("L", (x + w, y + h - r)), ("A", r, 1, (x + w - r, y + h)), ("L", (GOLGE_X - 0.8, y + h)), ("Z",)])


def _kose_merkezleri(kutu):
    x, y, w, h, r = kutu
    return [(x + r, y + r), (x + w - r, y + r), (x + r, y + h - r), (x + w - r, y + h - r)]


def _uclar(komutlar):
    """Komutların uç ve kontrol noktaları; yayın uçları arası için yarıçap ayrıca eklenir."""
    return [n for _, *deger in komutlar for n in deger if isinstance(n, tuple)]


def guvenli_alan_denetimi(d: Donusum) -> list[str]:
    """Her parçanın en uzak noktası, çizgi kalınlığıyla, güvenli dairenin içinde mi."""
    merkez = (d.mx, d.my)

    def uzak(noktalar) -> float:
        return max(math.dist(merkez, d.nokta(*p)) for p in noktalar)

    olcumler = {
        # Alttaki yarım daire (merkez 70.5,66; yarıçap 5) uçlarından aşağı sarkar.
        "hortum": (max(uzak(_uclar(HORTUM)), uzak([(70.5, 66)]) + d.uzunluk(5)), HORTUM_KALINLIK / 2),
        "tabanca": (uzak(_uclar(TABANCA)), TABANCA_KENAR / 2),
        "gövde": (uzak(_kose_merkezleri(GOVDE)), GOVDE[4]),
        "taban": (uzak(_kose_merkezleri(TABAN)), TABAN[4]),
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
    """Ön katman, alttan üste; mavi zemin arka katmanda."""
    return [
        Parca(yol(d, HORTUM), cizgi=BEYAZ, kalinlik=d.uzunluk(HORTUM_KALINLIK)),
        Parca(yol(d, TABANCA), dolgu=NANE, cizgi=NANE, kalinlik=d.uzunluk(TABANCA_KENAR)),
        Parca(yuvarlak_dikdortgen(d, GOVDE), dolgu=BEYAZ),
        Parca(golge(d), dolgu=GOLGE),
        Parca(yuvarlak_dikdortgen(d, TABAN), dolgu=BEYAZ),
        Parca(yuvarlak_dikdortgen(d, EKRAN), dolgu=LACIVERT),
        *(Parca(yuvarlak_dikdortgen(d, s), dolgu=NANE) for s in SATIRLAR),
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


def tek_renk(d: Donusum, satirlar: bool, renk: str = "#FFFFFF") -> str:
    """Saydam zeminde tek renk siluet; ekran gövdede delik.

    Temalı ikon ve bildirim ikonu yalnızca alfa kanalını kullanır. Fiyat satırları
    24 dp'lik bildirim ikonunda bulanıklaşır, orada çizilmez.
    """
    govde_delikli = yuvarlak_dikdortgen(d, GOVDE) + yuvarlak_dikdortgen(d, EKRAN)
    return "".join([
        _yol(Parca(yol(d, HORTUM), cizgi=renk, kalinlik=d.uzunluk(HORTUM_KALINLIK))),
        _yol(Parca(yol(d, TABANCA), dolgu=renk, cizgi=renk, kalinlik=d.uzunluk(TABANCA_KENAR))),
        _yol(Parca(govde_delikli, dolgu=renk), dolgu_kurali="evenOdd"),
        _yol(Parca(yuvarlak_dikdortgen(d, TABAN), dolgu=renk)),
        *(_yol(Parca(yuvarlak_dikdortgen(d, s), dolgu=renk)) for s in SATIRLAR if satirlar),
    ])


# --------------------------------------------------------------------------- SVG

def _svg_yol(p: Parca) -> str:
    oz = [f'd="{p.veri}"', f'fill="{p.dolgu or "none"}"']
    if p.cizgi:
        oz += [f'stroke="{p.cizgi}"', f'stroke-width="{_s(p.kalinlik)}"',
               'stroke-linecap="round"', 'stroke-linejoin="round"']
    return f"<path {' '.join(oz)}/>"


def svg_tam(d: Donusum, kutu: tuple[float, float, float, float], yaricap: float = 0) -> str:
    """Tam renkli ikon: mavi zemin + ön katman, isteğe bağlı yuvarlak köşeli kırpma."""
    x, y, w, h = kutu
    icerik = (f'<defs><linearGradient id="z" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{MAVI_UST}"/>'
              f'<stop offset="1" stop-color="{MAVI_ALT}"/></linearGradient></defs>'
              f'<rect x="0" y="0" width="{_s(TUVAL)}" height="{_s(TUVAL)}" fill="url(#z)"/>'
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

    # Bildirim ikonu: siluetin yüksekliği BILDIRIM_YUKSEKLIK'e ölçeklenir, ortalanır.
    oran = BILDIRIM_YUKSEKLIK / (TABAN[1] + TABAN[3] - GOVDE[1])
    bildirim = Donusum(oran, BILDIRIM_TUVAL / 2, BILDIRIM_TUVAL / 2)

    yaz(RES / "drawable" / "ic_launcher_background.xml",
        '<?xml version="1.0" encoding="utf-8"?>\n<!-- tool/ikon_uret.py üretir; elle düzenlemeyin. -->\n'
        '<shape xmlns:android="http://schemas.android.com/apk/res/android" android:shape="rectangle">\n'
        f'    <gradient android:angle="270" android:startColor="{MAVI_UST}" android:endColor="{MAVI_ALT}" />\n'
        '</shape>\n')
    yaz(RES / "drawable" / "ic_launcher_foreground.xml",
        _vektor(TUVAL, TUVAL, on_katman(ikon), "Uyarlanabilir ikon ön katmanı."))
    yaz(RES / "drawable" / "ic_launcher_monochrome.xml",
        _vektor(TUVAL, TUVAL, tek_renk(ikon, satirlar=True), "Android 13+ temalı ikon: sistem yalnızca alfayı kullanır."))
    yaz(RES / "drawable" / "ic_stat_fullet.xml",
        _vektor(BILDIRIM_TUVAL, BILDIRIM_TUVAL, tek_renk(bildirim, satirlar=False),
                "Bildirim küçük ikonu: beyaz siluet, saydam zemin."))
    yaz(RES / "mipmap-anydpi-v26" / "ic_launcher.xml",
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<!-- tool/ikon_uret.py üretir; elle düzenlemeyin. monochrome Android 13+ (temalı ikonlar). -->\n'
        '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
        '    <background android:drawable="@drawable/ic_launcher_background" />\n'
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
