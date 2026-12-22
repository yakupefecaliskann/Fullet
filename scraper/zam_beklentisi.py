"""Haber başlıklarından beklenen zam ve indirim (B8b).

news_bot başlıkları `haberler` tablosuna yazar (baslik, kaynak, tarih).
Başlıkların çoğu soru ya da günlük fiyat listesidir ("zam var mı?") ve
kaynaklar birbiriyle çelişebilir: 19 Aralık sabahı bir kaynak "motorine
indirim bekleniyor" derken iki kaynak motorine zam geleceğini yazıyordu.

Bu modül yalnızca bir yakıt için açık bir beklenti bildiren cümleleri sayar.
Aynı yakıt ve yöndeki iddiaları zamana göre kümeler; küme, gerçekleşen bir
olayda kesilir ("Motorine bir indirim daha geliyor!" yeni bir beklentidir).
Bir kümeyi iki şartla beklenti sayar:

- en az iki bağımsız kaynak (aynı yayının farklı adları tek kaynaktır),
- aynı dönemde karşı yönü bekleyen kaynakların en az üç katı kaynak.

Tutar yalnızca tutar veren bütün kaynaklar birbirine yakınsa gösterilir.
Bir beklenti, aynı yakıt ve yönde bir piyasa olayı (zam_tespiti) süresi içinde
gerçekleşince "gerceklesti", gerçekleşmezse "yansimadi" olur.

Ne kadar güvenilir (23 Eylül–20 Aralık 2026, 27 gerçek olay; haber arşivi 13
Ocak–20 Aralık 2026, 2.311 başlık; ölçüm Fullet-plan/kapi/B8/
b8b_kesme_olcum_cikti.txt):
- Canlı akış benzetimi (her olaydan 1 saat önce, 14 günlük pencere): 27 olayın
  20'si akışta önceden "beklenen" görünüyordu, 16'sı bildirime uygundu.
- Dönem sonunda 25 beklentinin 19'u gerçekleşti, 5'i yansımadı (isabet ~%79).
  Aynı beklentiler rastgele anlara konunca tutma oranı ~%30: haber gerçek bir
  sinyal, ama kesin değil. Yansımayanlar başlıktan bilinemezdi (ör. 13 ve 15
  Aralık indirimlerini 16 Aralık ÖTV artışı iptal etti).

Bu yüzden:

- Akışta beklenti "haberlere göre" ve kaynak sayısıyla gösterilir; sonradan
  sonucu dürüstçe yazılır ("gerçekleşti +2,10" ya da "yansımadı"). Akışın
  kuralı PRD v2'ninkidir: en az iki bağımsız kaynak.
- Bildirim akıştan daha sıkıdır: yalnızca BILDIRIM_MIN_KAYNAK kaynaklı ve karşı
  kaynağı olmayan beklenti uygundur (`bildirime_uygun`). Aynı dönemde 18
  beklentinin 15'i gerçekleşti (~%83). Yansımayan üçü: 23 Kasım benzin
  indirimi ("petrolde sert gerileme" haberi) ile ÖTV'nin iptal ettiği 13 ve 15
  Aralık indirimleri.
- Veri az (25 beklenti): eşikler bu veriye ince ayar yapılmadı, yalnızca
  belirgin farklar seçildi. Haber biriktikçe yeniden ölçülmeli.

Bilinen sınırlar (bildirime bağlamadan önce okunmalı):
- Beklentinin koşudan koşuya kararlı bir kimliği yoktur: yeni haberle
  ilk_haber, son_haber ve kaynak sayısı değişir, kümeler birleşip bölünebilir.
  Bildirim (yakit, yon) anahtarıyla ve koşular arası kalıcı bir gönderim
  kaydıyla (GERCEKLESME_SURESI kadar soğuma) bir kez gönderilmeli; ilk_haber
  kimlik olarak kullanılmamalı. bildirim.py böyle yapar (_beklenen_kaydi).
- bildirime_uygun yeni haberle yanlıştan doğruya, karşı kaynak gelince
  doğrudan yanlışa dönebilir. Gönderilmiş bildirim geri çekilmez; yalnızca
  sonucu (gerçekleşti / yansımadı) ayrıca bildirilir.
- "Bağımsız kaynak" yayın adına dayanır. Aynı grubun içeriğini paylaşan
  yayınlar ayrı sayılır (Ocak–Aralık 2026'da Ekonomim ile TV5 Haber'in 17
  başlığı birebir aynı).
- İki değişimi tek dalgada anlatan haberler tek beklentidir: 27 Kasım–1 Aralık
  "çifte zam geliyor" haberleri 1 Aralık zammında gerçekleşti. Bir cümlede iki
  yönü birden bekleyen başlık ise hiç sayılmaz ("Motorine çifte zam, benzin ve
  LPG'ye indirim bekleniyor", 29-30 Kasım): 3 Aralık'taki motorin zammı (+3,10)
  ve LPG indirimi (-4,21) akışta önceden görünmedi.
- news_bot her koşuda en çok 12 başlık alır ve GitHub cron'u gecikebilir;
  akış haberden saatler sonra güncellenebilir.
- Pencerenin ilk KUME_ARALIGI'nda başlayan beklenti atlanır (beklenti_akisi).
  zam_tespiti.main'in --gun değeri bu yüzden en az ONERILEN_MIN_GUN olmalı:
  atlanan baş, bir haber dalgası ve GERCEKLESME_SURESI pencereye sığmalı.
  Ölçüm (her olaydan 1 saat önce; 27 olaydan akışta önceden görünen;
  b8b_gun_taramasi_cikti.txt): 5 gün 11, 6 gün 14, 8 gün 17, 10 ve 14 gün 20.
  5 günde "yansımadı" hiç görünmüyordu; 14 günde dönemin beş yansımayanının
  hepsi görünüyordu.
"""
from __future__ import annotations

import re
import statistics
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Iterable, Mapping, Protocol

from freshness import iso_utc, parse_timestamp

YAKITLAR = (
    ("Kursunsuz 95", re.compile(r"benzin")),
    ("Motorin", re.compile(r"motorin|mazot")),
    ("LPG", re.compile(r"\blpg|otogaz")),
)
_ZAM = re.compile(r"\bzam(?!an)")
_INDIRIM = re.compile(r"indirim")
_SORU = re.compile(r"\?\s*$|\b(mı|mi|mu|mü|mıdır|midir)\b")
_OLUMSUZ = re.compile(r"\byok\b|iptal|gelmeyecek|olmayacak|yapılmayacak|ertelendi")
_GERCEKLESEN = re.compile(r"\bgeldi\b|yapıldı|düştü|değişti|uygulandı|yansıdı|\bindi\b|zamlandı|güncellendi")
_BEKLENEN = re.compile(
    r"bekleniyor|beklentisi|beklenen|geliyor|gelecek|yolda|kapıda|kesinleşti|yapılacak"
    r"|uygulanacak|tarih belli oldu|tarih verildi|inecek|düşecek|artacak|bu gece"
)
# Öncelik sırasıyla. Her desen bir sayının başından başlar: "61,10 lira"nın
# içindeki "10 lira" ayrı tutar değildir.
_SAYI = r"(?<![\d.,])(\d+)"
_TUTARLAR = (
    (re.compile(_SAYI + r"\s*(?:tl|lira)\s*(\d{1,2})\s*kuruş"), lambda m: int(m[1]) + int(m[2]) / 100),
    (re.compile(_SAYI + r"[.,](\d{1,2})\s*(?:tl|lira)\b"), lambda m: int(m[1]) + int(m[2].ljust(2, "0")) / 100),
    (re.compile(_SAYI + r"\s*(?:tl|lira)\b"), lambda m: float(m[1])),
    (re.compile(_SAYI + r"\s*kuruş"), lambda m: int(m[1]) / 100),
)
# Bir zam tutarı bu aralıkta olur; dışı fiyat düzeyidir ("litresi 90 lirayı aşacak")
# ya da depo maliyetidir ("deponun maliyeti 105 lira artacak").
MIN_TUTAR, MAX_TUTAR = 0.05, 15.0
# "Motorinin ardından benzine indirim geliyor": "ardından"dan önceki bölüm olmuş
# olanı anlatır, beklenti yalnızca sonrasındadır. ("Önce benzin, sonra motorine
# zam geliyor" ise iki yakıtı da bekler: 28 Ekim'de böyle yazıldı, 1 Kasım'da
# ikisine de zam geldi.) Yakıt "ardından"dan önce kalırsa ("Motorine zamların
# ardından indirim geliyor") cümle sayılmaz: kaynak eksik sayılır, güvenli taraf.
_ARDINDAN = re.compile(r"\bardından\b")
# Cümle sonu: ünlem, soru, iki nokta, noktalı virgül, dikey çizgi ya da iki
# rakam arasında olmayan nokta ("2.10 TL" bölünmez).
_CUMLE = re.compile(r"[^!?:;|]+?(?:[!?:;|]|(?<!\d)\.(?!\d)|$)")

# Aynı yakıt ve yöndeki iddialar bu süreden uzun arayla geldiyse ayrı beklentidir.
# Aynı haber dalgası 2-3 gün sürüyor; 36 saatte bölünen dalgalar ikinci, geç
# kalmış bir beklenti üretiyor ve isabeti düşürüyordu (ölçüm: %70 → %81).
KUME_ARALIGI = timedelta(hours=60)
# Gerçekleşen bir olaydan bu kadar sonra gelen aynı yön iddiası yeni bir
# beklentidir ("Motorine bir indirim daha geliyor!"). Pay, olaydan sonra geç
# yayımlanan "bekleniyor" haberlerini eski beklentide tutar. 12, 18 ve 24 saat
# aynı sonucu verdi, 36 saat bir olayı kaçırdı. ERKEN_GERCEKLESME_PAYI'ndan kısa
# olamaz: kısa olsaydı olaydan sonra başlayan yeni beklenti az önceki olayla
# "gerçekleşti" sayılırdı (6 saatte isabet böyle sahte biçimde yükseldi).
KESME_PAYI = timedelta(hours=12)
MIN_KAYNAK = 2
# Bildirime uygunluk: en az bu kadar kaynak ve hiç karşı kaynak yok.
BILDIRIM_MIN_KAYNAK = 3
CELISKI_KATI = 3
# Karşı yön iddiası kümenin bu kadar öncesinden ya da sonrasından gelse de
# aynı döneme sayılır.
CELISKI_PAYI = timedelta(hours=12)
TUTAR_UYUMU = 0.30
# Son haberden sonra bu süre içinde gerçekleşmeyen beklenti "yansımadı" olur.
GERCEKLESME_SURESI = timedelta(hours=72)
# Beklenti akışının okuduğu pencere en az bu kadar gün olmalı (modül belgesi,
# "Bilinen sınırlar").
ONERILEN_MIN_GUN = 10
# Gerçekleşen olay ilk haberden en çok bu kadar önce olabilir: zam gece
# yarısı uygulanır, "bekleniyor" haberi kimi zaman sabaha kalır.
ERKEN_GERCEKLESME_PAYI = timedelta(hours=12)

# Kaynak kimliği. Google News aynı yayını kimi zaman adla, kimi zaman alan
# adıyla verir ("Habertürk" / "haberturk.com", "BirGün Gazetesi" / "birgun.net");
# Ocak–Aralık 2026 verisinde (2.311 başlık) 182 ad 147 yayına iner, 30 yayın
# birden çok adla geçer. Alan adının kökü alınır, Türkçe harfler katlanır,
# boşluk ve noktalama atılır, sondaki genel ek düşer. Fazla birleştirme kaynak
# sayısını yalnızca düşürür, yani güvenli taraftadır.
_KATLA = str.maketrans("çğıöşüâîû", "cgiosuaiu")
_UST_ALAN = frozenset({"com", "net", "org", "tr", "tv", "digital", "link", "info",
                       "co", "gov", "biz", "news", "gen", "web"})
_GENEL_EKLER = ("gazetesi", "haber")
# Yazanı bilinmeyen kaynak bağımsız kaynak sayılmaz.
_SAYILMAYAN_KAYNAKLAR = frozenset({"", "instagram", "facebook", "twitter", "x", "youtube", "tiktok"})


class Olay(Protocol):
    """Gerçekleşen piyasa olayı; zam_tespiti.PiyasaOlayi bu biçimdedir."""

    yakit: str
    yon: str
    fark: float
    zaman: datetime

    @property
    def supheli(self) -> bool: ...


@dataclass(frozen=True)
class Iddia:
    yakit: str
    yon: str
    tutar: float | None


@dataclass(frozen=True)
class Beklenti:
    yakit: str
    yon: str
    tutar: float | None
    kaynaklar: tuple[str, ...]
    karsi_kaynaklar: tuple[str, ...]
    ilk_haber: datetime
    son_haber: datetime

    @property
    def bildirime_uygun(self) -> bool:
        return len(self.kaynaklar) >= BILDIRIM_MIN_KAYNAK and not self.karsi_kaynaklar


def _kucult(metin: str) -> str:
    return metin.replace("I", "ı").replace("İ", "i").lower()


def _tutarlar(cumle: str) -> list[tuple[int, float]]:
    """Cümledeki tutarlar, (konum, değer) olarak konuma göre sıralı.

    Desenler öncelik sırasıyla okunur; bir eşleşmenin kapladığı yer bir daha
    okunmaz ("6 lira 58 kuruş" içindeki "58 kuruş" ayrı tutar değildir). Aralık
    dışındaki değer (fiyat düzeyi, depo maliyeti) yerini kaplar ama tutar sayılmaz.
    """
    kaplanan: list[tuple[int, int]] = []
    tutarlar = []
    for desen, cevir in _TUTARLAR:
        for eslesme in desen.finditer(cumle):
            bas, bit = eslesme.span()
            if any(bas < k_bit and k_bas < bit for k_bas, k_bit in kaplanan):
                continue
            kaplanan.append((bas, bit))
            deger = round(cevir(eslesme), 2)
            if MIN_TUTAR <= deger <= MAX_TUTAR:
                tutarlar.append((bas, deger))
    return sorted(tutarlar)


def _yakit_tutarlari(cumle: str) -> dict[str, float | None]:
    """Cümlede geçen her yakıtın tutarı.

    Cümlede tek bir tutar varsa bütün yakıtlarındır ("benzin ve motorine 2 lira").
    Birden çok farklı tutar varsa her yakıt kendi adından sonraki ilk tutarı alır
    ("benzine 12,48 lira, motorine 3,60 lira"); kendi bölümünde tutar yoksa tutarı
    boştur.
    """
    konumlar = sorted((eslesme.start(), yakit) for yakit, desen in YAKITLAR
                      if (eslesme := desen.search(cumle)))
    tutarlar = _tutarlar(cumle)
    farkli = {deger for _, deger in tutarlar}
    if len(farkli) <= 1:
        ortak = next(iter(farkli), None)
        return {yakit: ortak for _, yakit in konumlar}
    sonuc: dict[str, float | None] = {}
    for sira, (bas, yakit) in enumerate(konumlar):
        bit = konumlar[sira + 1][0] if sira + 1 < len(konumlar) else len(cumle)
        sonuc[yakit] = next((deger for konum, deger in tutarlar if bas <= konum < bit), None)
    return sonuc


def basligi_coz(baslik: str) -> list[Iddia]:
    """Başlıktaki açık beklenti cümlelerinden (yakıt, yön, tutar) iddialarını çıkarır.

    Soru, olumsuz, gerçekleşmiş ya da hem zam hem indirim geçen cümleler sayılmaz.
    Yakıtı belli olmayan ("akaryakıta zam") cümleler de sayılmaz. Aynı başlıkta
    bir yakıt için iki yön birden iddia edilirse o yakıt atlanır. "ardından"
    geçen cümlenin yalnızca sonrası okunur.
    """
    bulunan: dict[tuple[str, str], float | None] = {}
    for cumle in _CUMLE.findall(_kucult(baslik)):
        cumle = _ARDINDAN.split(cumle)[-1].strip()
        if (not cumle or _SORU.search(cumle) or _OLUMSUZ.search(cumle)
                or _GERCEKLESEN.search(cumle) or not _BEKLENEN.search(cumle)):
            continue
        zam, indirim = bool(_ZAM.search(cumle)), bool(_INDIRIM.search(cumle))
        if zam == indirim:
            continue
        yon = "zam" if zam else "indirim"
        for yakit, tutar in _yakit_tutarlari(cumle).items():
            onceki = bulunan.get((yakit, yon))
            bulunan[(yakit, yon)] = onceki if onceki is not None else tutar
    iki_yonlu = {y for (y, _) in bulunan if (y, "zam") in bulunan and (y, "indirim") in bulunan}
    return [Iddia(y, yon, t) for (y, yon), t in sorted(bulunan.items()) if y not in iki_yonlu]


def kaynak_kimligi(ad: str) -> str:
    """Kaynak adını yayının kimliğine indirger: aynı yayının adları aynı sonucu verir."""
    ad = _kucult(ad).translate(_KATLA).strip()
    if " " not in ad and "." in ad:  # alan adı: kökü al (ekonomi.haber7.com → haber7)
        etiketler = ad.split(".")
        while len(etiketler) > 1 and etiketler[-1] in _UST_ALAN:
            etiketler.pop()
        ad = etiketler[-1]
    ad = re.sub(r"[^0-9a-z]", "", ad)
    for ek in _GENEL_EKLER:
        if ad.endswith(ek) and len(ad) > len(ek):
            ad = ad[: -len(ek)]
    return ad


def beklentiler(
    haberler: Iterable[Mapping[str, Any]],
    olaylar: Iterable[Olay] = (),
) -> list[Beklenti]:
    """Haber satırlarından (baslik, kaynak, tarih) beklentileri kurar.

    Bir yakıtın aynı yöndeki iddiaları iki durumda ayrı beklentidir: araları
    KUME_ARALIGI'ndan uzunsa ya da aralarında o yakıt ve yönde şüpheli olmayan
    bir olay gerçekleştiyse (olaydan KESME_PAYI sonrasına kadar gelenler eski
    beklentidedir). Haberlerin sırası önemsizdir.
    """
    iddialar: dict[tuple[str, str], list[tuple[datetime, str, float | None]]] = defaultdict(list)
    for haber in haberler:
        zaman = parse_timestamp(haber.get("tarih"))
        kaynak = kaynak_kimligi(haber.get("kaynak") or "")
        if zaman is None or not haber.get("baslik") or kaynak in _SAYILMAYAN_KAYNAKLAR:
            continue
        for iddia in basligi_coz(haber["baslik"]):
            iddialar[(iddia.yakit, iddia.yon)].append((zaman, kaynak, iddia.tutar))
    kesimler: dict[tuple[str, str], list[datetime]] = defaultdict(list)
    for olay in olaylar:
        if not olay.supheli:
            kesimler[(olay.yakit, olay.yon)].append(olay.zaman + KESME_PAYI)

    sonuc = []
    for (yakit, yon), liste in iddialar.items():
        liste.sort(key=lambda x: x[0])
        kumeler: list[list[tuple[datetime, str, float | None]]] = []
        for kayit in liste:
            onceki = kumeler[-1][-1][0] if kumeler else None
            if (onceki is not None and kayit[0] - onceki <= KUME_ARALIGI
                    and not any(onceki <= kesim < kayit[0] for kesim in kesimler[(yakit, yon)])):
                kumeler[-1].append(kayit)
            else:
                kumeler.append([kayit])
        karsi_yon = "indirim" if yon == "zam" else "zam"
        for kume in kumeler:
            ilk, son = kume[0][0], kume[-1][0]
            destek = sorted({k for _, k, _ in kume})
            karsi = sorted({k for z, k, _ in iddialar.get((yakit, karsi_yon), [])
                            if ilk - CELISKI_PAYI <= z <= son + CELISKI_PAYI})
            if len(destek) < MIN_KAYNAK or len(destek) < CELISKI_KATI * len(karsi):
                continue
            sonuc.append(Beklenti(yakit, yon, _ortak_tutar(kume), tuple(destek), tuple(karsi), ilk, son))
    return sorted(sonuc, key=lambda b: (b.ilk_haber, b.yakit, b.yon))


def _ortak_tutar(kume: list[tuple[datetime, str, float | None]]) -> float | None:
    """Kümenin tutarı ya da None.

    Her kaynağın ilk verdiği tutar alınır. En az iki kaynak tutar verdiyse ve
    bütün tutarlar birbirine TUTAR_UYUMU içindeyse medyan döner; tek bir aykırı
    tutar sonucu boşaltır (2,10 / 2,10 / 2,15 / 4,15 → None).
    """
    kaynak_tutari: dict[str, float] = {}
    for _, kaynak, tutar in kume:
        if tutar is not None:
            kaynak_tutari.setdefault(kaynak, tutar)
    tutarlar = list(kaynak_tutari.values())
    if len(tutarlar) < MIN_KAYNAK or max(tutarlar) - min(tutarlar) > TUTAR_UYUMU:
        return None
    return round(statistics.median(tutarlar), 2)


def durum_belirle(
    beklenti: Beklenti,
    olaylar: Iterable[Olay],
    simdi: datetime,
) -> tuple[str, Olay | None]:
    """("gerceklesti", olay), ("yansimadi", None) ya da ("beklenen", None).

    Süre içinde birden çok olay varsa en erkeni beklentinin gerçekleşmesidir.
    """
    for olay in sorted(olaylar, key=lambda o: o.zaman):
        if (olay.yakit == beklenti.yakit and olay.yon == beklenti.yon and not olay.supheli
                and beklenti.ilk_haber - ERKEN_GERCEKLESME_PAYI <= olay.zaman
                <= beklenti.son_haber + GERCEKLESME_SURESI):
            return "gerceklesti", olay
    if simdi > beklenti.son_haber + GERCEKLESME_SURESI:
        return "yansimadi", None
    return "beklenen", None


def beklenti_json(beklenti: Beklenti, olaylar: Iterable[Olay], simdi: datetime) -> dict[str, Any]:
    """Özetteki beklenti kaydı.

    Zaman alanları (ilk_haber, son_haber, gerceklesme) UTC ISO-8601'dir.
    gerceklesme, zam_akisi'ndaki olayın `zaman` alanıyla aynı andır; ikisi
    (yakit, yon, zaman) üzerinden eşleşir. bildirime_uygun yalnızca durum
    "beklenen" iken doğru olabilir. Kaydın kararlı bir kimliği yoktur: ilk_haber
    ve kaynak sayısı yeni haberle ve pencere kaydıkça değişir (bkz. modülün
    "Bilinen sınırlar" bölümü).
    """
    durum, olay = durum_belirle(beklenti, olaylar, simdi)
    return {
        "yakit": beklenti.yakit,
        "yon": beklenti.yon,
        "tutar": beklenti.tutar,
        "kaynak_sayisi": len(beklenti.kaynaklar),
        "karsi_kaynak_sayisi": len(beklenti.karsi_kaynaklar),
        "bildirime_uygun": beklenti.bildirime_uygun and durum == "beklenen",
        "ilk_haber": iso_utc(beklenti.ilk_haber),
        "son_haber": iso_utc(beklenti.son_haber),
        "durum": durum,
        "gerceklesen_fark": olay.fark if olay else None,
        "gerceklesme": iso_utc(olay.zaman) if olay else None,
    }


def beklenti_akisi(
    haberler: Iterable[Mapping[str, Any]],
    olaylar: Iterable[Olay],
    simdi: datetime,
    pencere_baslangici: datetime | None = None,
) -> list[dict[str, Any]]:
    """Haber satırlarından beklenti akışı, en yeni beklenti başta.

    Haberler ve olaylar pencere_baslangici'ndan okunduysa, pencerenin ilk
    KUME_ARALIGI'nda başlayan beklenti atlanır: pencere dışında başlamış olabilir,
    kaynakları eksik sayılır ve gerçekleştiği olay pencere dışında kalabilir.
    """
    olaylar = list(olaylar)
    sonuc = beklentiler(haberler, olaylar)
    if pencere_baslangici is not None:
        sonuc = [b for b in sonuc if b.ilk_haber - pencere_baslangici > KUME_ARALIGI]
    return [beklenti_json(b, olaylar, simdi) for b in reversed(sonuc)]
