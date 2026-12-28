"""81 ilin akaryakıt fiyat sayfaları: yayın verisinden (/veri/v1) durağan HTML (M4).

Arama motorundan gelen kişi için: ilin fiyatları uygulamasız ve JavaScript'siz
okunur. Sayfalar her yayında yeniden üretilir ve yayındaki veriyle aynıdır;
veritabanına bağlanmaz.

- `fiyat/index.html`: bütün iller
- `fiyat/<il>/index.html`: ilin yakıt × marka tabloları
- `sitemap.xml`: ikisinin listesi

Kullanım: python il_sayfalari.py --veri <site>/veri/v1 --site <site>
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
from typing import Any, Iterable, Mapping

from freshness import parse_timestamp

ADRES = "https://yakupefecaliskann.github.io/Fullet/"
PLAY = ("https://play.google.com/store/apps/details?id=com.fullet.app"
        "&referrer=utm_source%3Dil_sayfasi%26utm_medium%3Dweb")
TSI = timezone(timedelta(hours=3))
AYLAR = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz",
         "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")
# Veritabanındaki ad → sayfadaki ad, sayfadaki sırayla.
YAKITLAR = {"Kursunsuz 95": "Benzin", "Motorin": "Motorin", "LPG": "LPG"}

STIL = """
:root{color-scheme:light dark;--zemin:#F4F4F0;--yuzey:#FFF;--ink:#111;--soluk:#5C5C57;--cizgi:#DEDED8;--zam:#B83E0B;--indirim:#14703A;--marka:#1748D6;--ustu:#FFF}
@media(prefers-color-scheme:dark){:root{--zemin:#0B0B0C;--yuzey:#17171A;--ink:#F5F5F2;--soluk:#A1A19A;--cizgi:#2A2A2E;--zam:#FB923C;--indirim:#4ADE80;--marka:#7AA2FF;--ustu:#111}}
*{box-sizing:border-box}
body{margin:0;background:var(--zemin);color:var(--ink);font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
.w{max-width:720px;margin:0 auto;padding:20px 16px 48px}
a{color:inherit}
nav{font-size:15px;display:flex;justify-content:space-between;gap:16px}
nav a,.iller a{display:inline-block;padding:10px 0}
h1{font-size:clamp(28px,7vw,40px);line-height:1.15;margin:20px 0 6px;letter-spacing:-.02em}
h2{font-size:21px;margin:32px 0 10px}
.s{color:var(--soluk);font-size:15px;margin:0}
.b{border-left:4px solid var(--marka);padding:2px 0 2px 12px;margin:20px 0 0}
table{width:100%;border-collapse:collapse;background:var(--yuzey);border-radius:16px;overflow:hidden}
th,td{text-align:left;padding:12px 16px;border-top:1px solid var(--cizgi);vertical-align:top}
thead th{border-top:0;color:var(--soluk);font-size:14px;font-weight:500}
td:last-child,th:last-child{text-align:right;white-space:nowrap}
.f{font-size:21px;font-weight:700;font-variant-numeric:tabular-nums}
small{display:block;color:var(--soluk);font-size:14px;font-weight:400}
.zam{color:var(--zam)}.indirim{color:var(--indirim)}
.u{background:var(--marka);color:var(--ustu);border-radius:16px;padding:18px 20px;margin:36px 0 0}
.u b{display:block;font-size:19px}
.u a{display:inline-block;margin-top:12px;background:var(--ustu);color:var(--marka);padding:12px 18px;border-radius:12px;text-decoration:none;font-weight:600}
.iller{columns:2 150px;list-style:none;padding:0;margin:16px 0 0}
.iller li{break-inside:avoid}
""".strip()


def _cumle_ici(yakit_adi: str) -> str:
    return yakit_adi if yakit_adi == "LPG" else yakit_adi.lower()


def tl(sayi: float) -> str:
    return f"{sayi:.2f}".replace(".", ",")


def gun(an: datetime, yil: bool = False) -> str:
    yerel = an.astimezone(TSI)
    return f"{yerel.day} {AYLAR[yerel.month - 1]}" + (f" {yerel.year}" if yil else "")


def gun_saat(an: datetime) -> str:
    return f"{gun(an)} {an.astimezone(TSI):%H:%M}"


def _sayfa(*, baslik: str, aciklama: str, yol: str, govde: str) -> str:
    return f"""<!doctype html>
<html lang="tr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(baslik)}</title>
<meta name="description" content="{escape(aciklama)}">
<link rel="canonical" href="{ADRES}{yol}">
<link rel="icon" href="/Fullet/favicon.svg" type="image/svg+xml">
<meta property="og:title" content="{escape(baslik)}">
<meta property="og:description" content="{escape(aciklama)}">
<meta property="og:url" content="{ADRES}{yol}">
<meta property="og:image" content="{ADRES}icon-512.png">
<meta property="og:locale" content="tr_TR">
<style>
{STIL}
</style>
</head>
<body>
<main class="w">
{govde}
<div class="u"><b>Fullet uygulaması</b>Yakınındaki istasyonlar ve fiyatları haritada. Ücretsiz, reklamsız.<br><a href="{escape(PLAY)}">Google Play'den indir</a></div>
<p class="s" style="margin-top:28px">Fiyatlar markaların kendi yayınlarından ya da EPDK'ya bildirdikleri fiyatlardan okunur ve il düzeyindedir; istasyondaki fiyat farklı olabilir. Sıralama alfabetiktir. Fullet hiçbir akaryakıt markasıyla bağlantılı değildir.</p>
</main>
</body>
</html>
"""


def _satir(kayit: Mapping[str, Any]) -> str:
    alt = []
    if kayit["durum"] != "fresh":
        alt.append("<small><b>Güncel olmayabilir</b></small>")
    dogrulama = parse_timestamp(kayit.get("son_dogrulama"))
    if dogrulama:
        alt.append(f"<small>{gun_saat(dogrulama)} doğrulandı</small>")
    degisim = kayit.get("son_degisim")
    if degisim:
        yon = "zam" if degisim["fark"] > 0 else "indirim"
        alt.append(f'<small class="{yon}">{tl(abs(degisim["fark"]))} TL {yon}, '
                   f'{gun(parse_timestamp(degisim["tarih"]))}</small>')
    aralik = ""
    if "en_dusuk" in kayit:
        aralik = f'<small>il içinde {tl(kayit["en_dusuk"])}–{tl(kayit["en_yuksek"])}</small>'
    return (f'<tr><td><b>{escape(kayit["marka"])}</b>{"".join(alt)}</td>'
            f'<td><span class="f">{tl(kayit["fiyat"])}</span> TL{aralik}</td></tr>')


def beklenti_kaynagi(beklenti: Mapping[str, Any]) -> str:
    """'1 Ocak için 10 haber kaynağı yazıyor; kesinleşmedi.' Gün belli değilse onsuz."""
    gun = beklenti.get("beklenen_gun")
    once = ""
    if gun:
        _, ay, gun_no = map(int, gun.split("-"))
        once = f"{gun_no} {AYLAR[ay - 1]} için "
    return f"{once}{beklenti['kaynak_sayisi']} haber kaynağı yazıyor; kesinleşmedi."


def _beklenti_metni(beklentiler: Iterable[Mapping[str, Any]]) -> str:
    """Bildirim kuralını geçen haber beklentileri; öbürleri sayfaya girmez."""
    return "".join(
        f'<p class="b"><b>{YAKITLAR[b["yakit"]]} için {b["yon"]} bekleniyor.</b> '
        f'{beklenti_kaynagi(b)}</p>\n'
        for b in beklentiler
        if b["durum"] == "beklenen" and b["bildirime_uygun"] and b["yakit"] in YAKITLAR
    )


def il_sayfasi(il: Mapping[str, Any], beklentiler: Iterable[Mapping[str, Any]], yol: str) -> str:
    ad = il["ad"]
    zaman = parse_timestamp(il["olusturma"])
    bolumler, ozet = [], []
    for yakit, yakit_adi in YAKITLAR.items():
        kayitlar = il["yakitlar"].get(yakit)
        if not kayitlar:
            continue
        fiyatlar = [k["fiyat"] for k in kayitlar]
        dusuk, yuksek = min(fiyatlar), max(fiyatlar)
        ozet.append(f"{yakit_adi} {tl(dusuk)}" + (f"–{tl(yuksek)}" if yuksek != dusuk else "") + " TL")
        bolumler.append(
            f"<h2>{escape(ad)} {_cumle_ici(yakit_adi)} fiyatı</h2>\n"
            '<table><thead><tr><th scope="col">Marka</th><th scope="col">Litre fiyatı</th></tr></thead>\n'
            f"<tbody>{''.join(map(_satir, kayitlar))}</tbody></table>\n"
        )
    adlar = [a for y, a in YAKITLAR.items() if il["yakitlar"].get(y)]
    return _sayfa(
        baslik=f"{ad} akaryakıt fiyatları, {gun(zaman, yil=True)} | Fullet",
        aciklama=f"{ad} litre fiyatları: {', '.join(ozet)}. Marka marka, son fiyat değişimi ve doğrulanma saatiyle.",
        yol=yol,
        govde=(
            f'<nav><a href="../">Bütün iller</a><a href="{escape(PLAY)}">Fullet uygulaması</a></nav>\n'
            f"<h1>{escape(ad)} akaryakıt fiyatları</h1>\n"
            f'<p class="s">{adlar[0]}{"".join(", " + _cumle_ici(a) for a in adlar[1:])}. Son güncelleme: '
            f'<time datetime="{il["olusturma"]}">{gun(zaman, yil=True)}, {zaman.astimezone(TSI):%H:%M}</time></p>\n'
            f"{_beklenti_metni(beklentiler)}{''.join(bolumler)}"
        ),
    )


def dizin_sayfasi(iller: Mapping[str, str], zaman: datetime) -> str:
    """`iller`: sayfa adı (`istanbul`) → görünen ad, Türkçe alfabe sırasında."""
    baglar = "".join(f'<li><a href="{s}/">{escape(ad)}</a></li>' for s, ad in iller.items())
    return _sayfa(
        baslik=f"İl il akaryakıt fiyatları, {gun(zaman, yil=True)} | Fullet",
        aciklama=f"{len(iller)} ilin benzin, motorin ve LPG fiyatları; marka marka, son fiyat değişimiyle.",
        yol="fiyat/",
        govde=(
            "<h1>İl il akaryakıt fiyatları</h1>\n"
            f'<p class="s">Son güncelleme: {gun(zaman, yil=True)}, {zaman.astimezone(TSI):%H:%M}</p>\n'
            f'<ul class="iller">{baglar}</ul>\n'
        ),
    )


_ALFABE = "abcçdefgğhıijklmnoöprsştuüvyz"


def _turkce_sira(ad: str) -> list[int]:
    kucuk = ad.replace("I", "ı").replace("İ", "i").lower()
    return [_ALFABE.find(harf) for harf in kucuk]


def site_haritasi(sayfalar: Iterable[str], zaman: datetime) -> str:
    satirlar = "".join(
        f"<url><loc>{ADRES}{yol}</loc><lastmod>{zaman.astimezone(TSI).isoformat(timespec='seconds')}</lastmod></url>\n"
        for yol in sayfalar
    )
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{satirlar}</urlset>\n')


def uret(veri: Path) -> dict[str, str]:
    """Site köküne göre yol → içerik."""
    ozet = json.loads((veri / "ozet.json").read_text(encoding="utf-8"))
    zaman = parse_timestamp(ozet["olusturma"])
    cikti: dict[str, str] = {}
    iller: dict[str, str] = {}
    for kayit in sorted(ozet["iller"].values(), key=lambda k: _turkce_sira(k["ad"])):
        ad = Path(kayit["dosya"]).stem
        if not re.fullmatch(r"[a-z]+", ad):
            raise ValueError(f"il dosyası adı sayfa adı olamaz: {kayit['dosya']}")
        iller[ad] = kayit["ad"]
        il = json.loads((veri / kayit["dosya"]).read_text(encoding="utf-8"))
        cikti[f"fiyat/{ad}/index.html"] = il_sayfasi(il, ozet["beklentiler"], f"fiyat/{ad}/")
    cikti["fiyat/index.html"] = dizin_sayfasi(iller, zaman)
    cikti["sitemap.xml"] = site_haritasi(["fiyat/", *(f"fiyat/{ad}/" for ad in iller)], zaman)
    return cikti


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--veri", type=Path, required=True)
    ap.add_argument("--site", type=Path, required=True)
    args = ap.parse_args(argv)
    # Önce hepsi üretilir: yarım kalan bir üretim siteye dosya bırakmaz.
    sayfalar = uret(args.veri)
    for yol, icerik in sayfalar.items():
        hedef = args.site / yol
        hedef.parent.mkdir(parents=True, exist_ok=True)
        hedef.write_text(icerik, encoding="utf-8", newline="\n")
    print(f"[OK] {len(sayfalar)} dosya yazıldı: {args.site}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
