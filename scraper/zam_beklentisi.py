"""Haber başlıklarından beklenen zam ve indirim (B8b).

news_bot başlıkları `haberler` tablosuna yazar (baslik, kaynak, tarih).
Başlıkların çoğu soru ya da günlük fiyat listesidir ("zam var mı?") ve
kaynaklar birbiriyle çelişebilir: 19 Aralık sabahı bir kaynak "motorine
indirim bekleniyor" derken iki kaynak motorine zam geleceğini yazıyordu.

Bu modül yalnızca bir yakıt için açık bir beklenti bildiren cümleleri sayar.
Aynı yakıt ve yöndeki iddiaları zamana göre kümeler; küme, gerçekleşen bir
olayda kesilir ("Motorine bir indirim daha geliyor!" yeni bir beklentidir).
Bir kümeyi iki şartla beklenti sayar:

- en az iki bağımsız kaynak (aynı yayının farklı adları ve ajans haberini aynı
  başlıkla veren siteler tek kaynaktır),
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
- Bildirim akıştan daha sıkıdır: en az BILDIRIM_MIN_KAYNAK kaynak ve karşı kaynağın
  BILDIRIM_CELISKI_KATI katı gerekir (`bildirime_uygun`). İlk kuralla aynı dönemde 18
  beklentinin 15'i gerçekleşti (~%83). Yansımayan üçü: 23 Kasım benzin
  indirimi ("petrolde sert gerileme" haberi) ile ÖTV'nin iptal ettiği 13 ve 15
  Aralık indirimleri.
- Veri az (25 beklenti): eşikler bu veriye ince ayar yapılmadı, yalnızca
  belirgin farklar seçildi. Haber biriktikçe yeniden ölçülmeli.

28 Aralık 2026: tarama 12 başlıktan geniş aramaya çıktı (news_bot), iki yönlü ve
tarihli cümleler okunur oldu. Aynı 27 olay, aynı benzetim (kendi arşivimiz ve
Google'dan geriye dönük toplananlar, 5.177 başlık; Fullet-plan/kapi/B8/genis_kaynak_olcum_cikti.txt):

                            önceden görünen  bildirime uygun  akış isabeti  bildirim isabeti
  eski kural, eski arşiv         20/27            16/27        %79 (19/24)     %83 (15/18)
  yeni kural, geniş arşiv        24/27            21/27        %89 (24/27)     %91 (21/23)

Ölçümden sonraki iki zam da önceden göründü: 22 Aralık motorin (48 saat önce 3,19 TL,
gerçekleşen 3,20) ve 24 Aralık benzin (12 saat önce 2,26 TL, gerçekleşen 2,30).
Arşiv geriye dönük arandığı için canlıda biraz daha düşük beklenmeli.

Bilinen sınırlar (bildirime bağlamadan önce okunmalı):
- Beklentinin koşudan koşuya kararlı bir kimliği yoktur: yeni haberle
  ilk_haber, son_haber ve kaynak sayısı değişir, kümeler birleşip bölünebilir.
  Bildirim (yakit, yon) anahtarıyla ve koşular arası kalıcı bir gönderim
  kaydıyla (GERCEKLESME_SURESI kadar soğuma) bir kez gönderilmeli; ilk_haber
  kimlik olarak kullanılmamalı. bildirim.py böyle yapar (_beklenen_kaydi).
- bildirime_uygun yeni haberle yanlıştan doğruya, karşı kaynak gelince
  doğrudan yanlışa dönebilir. Gönderilmiş bildirim geri çekilmez; yalnızca
  sonucu (gerçekleşti / yansımadı) ayrıca bildirilir.
- "Bağımsız kaynak" yayın adına ve başlığa dayanır. Aynı ajans haberini kendi
  başlığıyla yazan yayınlar ayrı sayılır.
- İki değişimi tek dalgada anlatan haberler tek beklentidir: 27 Kasım–1 Aralık
  "çifte zam geliyor" haberleri 1 Aralık zammında gerçekleşti.
- İki bağımsız kaynak "yapılmayacak" ya da "iptal edildi" derse beklenti hemen
  "yansimadi" olur (_iptal_ani; 29 Aralık ÖTV zammı). 27 olaylık ölçümde önceden
  görünenleri değiştirmedi. İptalin yalnız vergi zammını mı kapsadığına bakmaz;
  tek kaynağın yazdığı iptal (16 Aralık) beklentiyi süresi dolana kadar bırakır.
- news_bot günde altı kez koşar; akış haberden saatler sonra güncellenebilir.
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
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Iterable, Mapping, NamedTuple, Protocol

from freshness import iso_utc, parse_timestamp

TSI = timezone(timedelta(hours=3))

YAKITLAR = (
    ("Kursunsuz 95", re.compile(r"benzin")),
    ("Motorin", re.compile(r"motorin|mazot")),
    ("LPG", re.compile(r"\blpg|otogaz")),
)
_ZAM = re.compile(r"\bzam(?!an)")
_INDIRIM = re.compile(r"indirim|ucuzla")
_SORU = re.compile(r"\?\s*$|\b(mı|mi|mu|mü|mıdır|midir)\b")
_OLUMSUZ = re.compile(
    r"\byok\b|iptal|gelmeyecek|olmayacak|yapılmayacak|ertelendi"
    r"|\bfreni?\b|mayabilir|meyebilir|\bduruyor\b|durduruldu"
)
# Beklenen değişimin yapılmayacağını kesin söyleyen cümle ("yapılmayabilir" değildir).
_IPTAL = re.compile(r"\b(?:yapılmayacak|olmayacak|uygulanmayacak|gelmeyecek)\b|\biptal (?:edildi|oldu)\b")
_GERCEKLESEN = re.compile(r"\bgeldi\b|yapıldı|düştü|değişti|uygulandı|yansıdı|\bindi\b|zamlandı|güncellendi")
_BEKLENEN = re.compile(
    r"bekleniyor|bekliyor|beklentisi|beklenen|öngörüyor|öngörülüyor|geliyor|gelecek|yolda|kapıda|kesinleşti|yapılacak"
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

# İki yönlü cümlenin parçaları: "Motorine 1 Ocak'ta indirim, 4 Ocak'ta zam
# bekleniyor". Rakam arasındaki virgül ("2,02 TL") bölmez.
_PARCA = re.compile(r"(?<!\d),|,(?!\d)|\b(?:ancak|ama|fakat|sonra)\b")
# ÖTV zammı ayrı bir olaydır; yakıtını kendi söylemiyorsa önceki parçadan almaz.
_VERGI = re.compile(r"\bötv|\bvergi")
# "1 Ocak'ta", "24 Aralık'ta": değişimin beklendiği gün. Eksiz tarih haberin
# günüdür ("23 Aralık güncel fiyatlar"), sayılmaz.
_AYLAR = ("ocak", "şubat", "mart", "nisan", "mayıs", "haziran", "temmuz", "ağustos",
          "eylül", "ekim", "kasım", "aralık")
_GUN = re.compile(r"\b([12]?\d|3[01])\s+(" + "|".join(_AYLAR) + r")['’](?:ta|te|da|de)\b")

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
# Bildirime uygunluk: en az bu kadar kaynak ve karşı kaynağın en az şu kadar katı.
# Geniş taramada otuz kaynağın yanında tek bir ters başlık (çoğu kez yanlış okunan)
# hemen her zaman var; 5 ile 15 kat arası aynı isabeti verdi (%91-92).
BILDIRIM_MIN_KAYNAK = 3
BILDIRIM_CELISKI_KATI = 10
# Uygulamanın Haberler sekmesi (haber_akisi).
HABER_SURESI = timedelta(days=7)
HABER_SINIRI = 40
CELISKI_KATI = 3
# Karşı yön iddiası kümenin bu kadar öncesinden ya da sonrasından gelse de
# aynı döneme sayılır.
CELISKI_PAYI = timedelta(hours=12)
TUTAR_UYUMU = 0.30
# Söylenen gün geçtikten sonra beklenen pay: zam gece yarısı uygulanır, markalar
# birbirini 37 saate kadar arayla izler (zam_tespiti).
GUN_PAYI = timedelta(hours=48)
# Haberin söylediği gün en çok bu kadar uzakta olabilir; ötesi yanlış okumadır.
EN_UZAK_GUN = timedelta(days=21)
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
    gun: tuple[int, int] | None = None  # (ay, gün)


@dataclass(frozen=True)
class Beklenti:
    yakit: str
    yon: str
    tutar: float | None
    kaynaklar: tuple[str, ...]
    karsi_kaynaklar: tuple[str, ...]
    ilk_haber: datetime
    son_haber: datetime
    gun: date | None = None
    iptal: datetime | None = None  # değişimin yapılmayacağı bu anda kesinleşti

    @property
    def bildirime_uygun(self) -> bool:
        return len(self.kaynaklar) >= max(BILDIRIM_MIN_KAYNAK, BILDIRIM_CELISKI_KATI * len(self.karsi_kaynaklar))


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

    Soru, olumsuz ve gerçekleşmiş cümleler sayılmaz. Yakıtı belli olmayan
    ("akaryakıta zam") cümleler de sayılmaz. Hem zam hem indirim geçen cümle
    parça parça okunur (_cumle_iddialari); bir yakıta iki yön kalırsa _tek_yon
    karar verir. "ardından" geçen cümlenin yalnızca sonrası okunur.
    """
    bulunan: dict[tuple[str, str], Iddia] = {}
    for cumle in _CUMLE.findall(_kucult(baslik)):
        cumle = _ARDINDAN.split(cumle)[-1].strip()
        if (not cumle or _SORU.search(cumle) or _OLUMSUZ.search(cumle)
                or _GERCEKLESEN.search(cumle) or not _BEKLENEN.search(cumle)):
            continue
        for iddia in _cumle_iddialari(cumle):
            onceki = bulunan.get((iddia.yakit, iddia.yon))
            if onceki is None or (onceki.tutar is None and iddia.tutar is not None):
                bulunan[(iddia.yakit, iddia.yon)] = iddia
    return sorted(_tek_yon(bulunan.values()), key=lambda i: (i.yakit, i.yon))


def _yon(metin: str) -> str | None:
    zam, indirim = bool(_ZAM.search(metin)), bool(_INDIRIM.search(metin))
    return None if zam == indirim else "zam" if zam else "indirim"


def _gun(metin: str) -> tuple[int, int] | None:
    gunler = {(_AYLAR.index(ay) + 1, int(gun)) for gun, ay in _GUN.findall(metin)}
    return next(iter(gunler)) if len(gunler) == 1 else None


def _cumle_iddialari(cumle: str) -> list[Iddia]:
    """Bir beklenti cümlesinin iddiaları.

    İki yön birden geçiyorsa cümle parçalara ayrılır; yakıtı yazılmayan parça
    öncekinin yakıtını sürdürür. Yönü yine belirsiz kalan parça sayılmaz.
    """
    yon = _yon(cumle)
    if yon is not None:
        return [Iddia(yakit, yon, tutar, _gun(cumle)) for yakit, tutar in _yakit_tutarlari(cumle).items()]
    iddialar: list[Iddia] = []
    yakitlar: list[str] = []
    for parca in _PARCA.split(cumle):
        kendi = _yakit_tutarlari(parca)
        if kendi:
            yakitlar = list(kendi)
        elif not _VERGI.search(parca):
            tutarlar = {deger for _, deger in _tutarlar(parca)}
            kendi = dict.fromkeys(yakitlar, next(iter(tutarlar)) if len(tutarlar) == 1 else None)
        yon = _yon(parca)
        if yon is not None:
            iddialar += [Iddia(yakit, yon, tutar, _gun(parca)) for yakit, tutar in kendi.items()]
    return iddialar


def _tek_yon(iddialar: Iterable[Iddia]) -> list[Iddia]:
    """Bir başlık aynı yakıta iki yön birden söylüyorsa: iki ayrı gün veriyorsa
    önce olacak olan, vermiyorsa hiçbiri."""
    yakit_iddialari: dict[str, list[Iddia]] = defaultdict(list)
    for iddia in iddialar:
        yakit_iddialari[iddia.yakit].append(iddia)
    sonuc = []
    for liste in yakit_iddialari.values():
        if len(liste) == 1:
            sonuc += liste
        elif None not in (gunler := [i.gun for i in liste]) and gunler[0] != gunler[1]:
            # Aralık'tan Ocak'a geçişte küçük ay sonradır.
            yil_donumu = max(gunler)[0] - min(gunler)[0] > 6
            sonuc.append((max if yil_donumu else min)(liste, key=lambda i: i.gun))
    return sonuc


def basligin_iptalleri(baslik: str) -> list[tuple[str, str]]:
    """Başlığın yapılmayacağını söylediği değişimler: (yakıt, yön).

    "Akaryakıt" bütün yakıtlardır; yakıt başlığın başka cümlesinde de yazabilir
    ("Akaryakıt için ÖTV kararı! Zam yapılmayacak").
    """
    metin = _kucult(baslik)
    yakitlar = [yakit for yakit, desen in YAKITLAR if "akaryakıt" in metin or desen.search(metin)]
    yonler = {_yon(cumle) for cumle in _CUMLE.findall(metin)
              if _IPTAL.search(cumle) and not _SORU.search(cumle.strip())} - {None}
    return [(yakit, yon) for yakit in yakitlar for yon in sorted(yonler)]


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


class _Kayit(NamedTuple):
    zaman: datetime
    kaynak: str
    tutar: float | None
    gun: date | None
    metin: str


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
    iddialar: dict[tuple[str, str], list[_Kayit]] = defaultdict(list)
    iptaller: dict[tuple[str, str], list[_Kayit]] = defaultdict(list)
    for haber in haberler:
        zaman = parse_timestamp(haber.get("tarih"))
        kaynak = kaynak_kimligi(haber.get("kaynak") or "")
        if zaman is None or not haber.get("baslik") or kaynak in _SAYILMAYAN_KAYNAKLAR:
            continue
        for iddia in basligi_coz(haber["baslik"]):
            iddialar[(iddia.yakit, iddia.yon)].append(
                _Kayit(zaman, kaynak, iddia.tutar, _beklenen_gun(iddia.gun, zaman), _metin_kimligi(haber["baslik"])))
        for degisim in basligin_iptalleri(haber["baslik"]):
            iptaller[degisim].append(_Kayit(zaman, kaynak, None, None, _metin_kimligi(haber["baslik"])))
    kesimler: dict[tuple[str, str], list[datetime]] = defaultdict(list)
    for olay in olaylar:
        if not olay.supheli:
            kesimler[(olay.yakit, olay.yon)].append(olay.zaman + KESME_PAYI)

    sonuc = []
    for (yakit, yon), liste in iddialar.items():
        liste.sort(key=lambda k: (k.zaman, k.kaynak, k.metin))
        kumeler: list[list[_Kayit]] = []
        for kayit in liste:
            onceki = kumeler[-1][-1].zaman if kumeler else None
            if (onceki is not None and kayit.zaman - onceki <= KUME_ARALIGI
                    and not any(onceki <= kesim < kayit.zaman for kesim in kesimler[(yakit, yon)])):
                kumeler[-1].append(kayit)
            else:
                kumeler.append([kayit])
        karsi_yon = "indirim" if yon == "zam" else "zam"
        for kume in kumeler:
            ilk, son = kume[0].zaman, kume[-1].zaman
            destek = _bagimsiz_kaynaklar(kume)
            karsi = _bagimsiz_kaynaklar(k for k in iddialar.get((yakit, karsi_yon), [])
                                        if ilk - CELISKI_PAYI <= k.zaman <= son + CELISKI_PAYI)
            if len(destek) < MIN_KAYNAK or len(destek) < CELISKI_KATI * len(karsi):
                continue
            sonuc.append(Beklenti(yakit, yon, _ortak_tutar(kume), tuple(destek), tuple(karsi), ilk, son,
                                  _ortak_gun(kume), _iptal_ani(kume, iptaller[(yakit, yon)])))
    return sorted(sonuc, key=lambda b: (b.ilk_haber, b.yakit, b.yon))


def _beklenen_gun(gun: tuple[int, int] | None, haber_ani: datetime) -> date | None:
    """(ay, gün) → haberden sonraki en yakın takvim günü; uzaksa ya da geçmişse None."""
    if gun is None:
        return None
    haber_gunu = haber_ani.astimezone(TSI).date()
    for yil in (haber_gunu.year, haber_gunu.year + 1):
        try:
            aday = date(yil, *gun)
        except ValueError:
            continue
        if haber_gunu <= aday <= haber_gunu + EN_UZAK_GUN:
            return aday
    return None


def _metin_kimligi(baslik: str) -> str:
    return re.sub(r"[^0-9a-z]", "", _kucult(baslik).translate(_KATLA))


def _bagimsiz_kaynaklar(kayitlar: Iterable[_Kayit]) -> list[str]:
    """Kendi başlığı olan yayınlar. Ajans haberini aynı başlıkla veren siteler
    tek kaynaktır: ilk yayımlayan sayılır."""
    ilk_yazan: dict[str, str] = {}
    for kayit in sorted(kayitlar, key=lambda k: (k.zaman, k.kaynak)):
        ilk_yazan.setdefault(kayit.metin, kayit.kaynak)
    return sorted(set(ilk_yazan.values()))


def _iptal_ani(kume: list[_Kayit], iptaller: list[_Kayit]) -> datetime | None:
    """Beklenti sürerken en az iki bağımsız kaynağın "yapılmayacak" dediği an.

    Bundan sonra yine en az iki kaynak değişimi bekliyorsa iptal sayılmaz.
    """
    ilk, son = kume[0].zaman, kume[-1].zaman + GERCEKLESME_SURESI
    gorulen: list[_Kayit] = []
    for kayit in sorted(iptaller, key=lambda k: (k.zaman, k.kaynak)):
        if ilk <= kayit.zaman <= son:
            gorulen.append(kayit)
            if len(_bagimsiz_kaynaklar(gorulen)) >= MIN_KAYNAK:
                sonraki = _bagimsiz_kaynaklar(k for k in kume if k.zaman > kayit.zaman)
                return None if len(sonraki) >= MIN_KAYNAK else kayit.zaman
    return None


def _ortak_gun(kume: list[_Kayit]) -> date | None:
    """Kaynakların çoğunun söylediği gün; en az iki kaynak söylemeli."""
    kaynak_gunu = {k.kaynak: k.gun for k in kume if k.gun is not None}
    if not kaynak_gunu:
        return None
    gun, sayi = Counter(kaynak_gunu.values()).most_common(1)[0]
    return gun if sayi >= MIN_KAYNAK and sayi * 2 > len(kaynak_gunu) else None


def _ortak_tutar(kume: list[_Kayit]) -> float | None:
    """Kümenin tutarı ya da None.

    Her kaynağın ilk verdiği tutar alınır. En az iki kaynak tutar verdiyse ve
    bütün tutarlar birbirine TUTAR_UYUMU içindeyse medyan döner; tek bir aykırı
    tutar sonucu boşaltır (2,10 / 2,10 / 2,15 / 4,15 → None).
    """
    kaynak_tutari: dict[str, float] = {}
    for kayit in kume:
        if kayit.tutar is not None:
            kaynak_tutari.setdefault(kayit.kaynak, kayit.tutar)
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
    son_an = beklenti.son_haber + GERCEKLESME_SURESI
    if beklenti.gun is not None:
        son_an = max(son_an, datetime.combine(beklenti.gun, time(), TSI) + GUN_PAYI)
    for olay in sorted(olaylar, key=lambda o: o.zaman):
        if (olay.yakit == beklenti.yakit and olay.yon == beklenti.yon and not olay.supheli
                and beklenti.ilk_haber - ERKEN_GERCEKLESME_PAYI <= olay.zaman
                <= son_an):
            return "gerceklesti", olay
    if simdi > son_an or (beklenti.iptal is not None and simdi >= beklenti.iptal):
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
        "beklenen_gun": beklenti.gun.isoformat() if beklenti.gun else None,
        "ilk_haber": iso_utc(beklenti.ilk_haber),
        "son_haber": iso_utc(beklenti.son_haber),
        "durum": durum,
        "gerceklesen_fark": olay.fark if olay else None,
        "gerceklesme": iso_utc(olay.zaman) if olay else None,
    }


# Başka ülkenin fiyatı ya da akaryakıtın yalnızca sayıldığı genel zam haberi.
_KONU_DISI = re.compile(r"\babd['’]de\b|almanya|avrupa['’]da|kktc|kıbrıs|asgari ücret")


def ilgili_mi(baslik: str) -> bool:
    """Zam ya da indirimden söz eden akaryakıt haberi mi? Soru soran ("zam var mı?")
    ve yalnızca fiyat sıralayan başlıklar değildir."""
    metin = _kucult(baslik)
    return bool(("akaryakıt" in metin or any(desen.search(metin) for _, desen in YAKITLAR))
                and (_ZAM.search(metin) or _INDIRIM.search(metin))
                and "?" not in metin and not _SORU.search(metin) and not _KONU_DISI.search(metin))


def _kaynak_adi(ad: str) -> str:
    """Ekranda yazılacak ad: 'Aydın Haber, Son Dakika … | Aydinpost.com' → 'Aydın Haber'."""
    ad = re.sub(r"^https?://(www\.)?|/.*$", "", ad.strip())
    return re.split(r"\s*[|,]\s*|\s+-\s+", ad)[0]


def haber_akisi(haberler: Iterable[Mapping[str, Any]], simdi: datetime) -> list[dict[str, Any]]:
    """Uygulamanın Haberler sekmesi: ilgili başlıklar, en yeni önce.

    Aynı başlığı veren sitelerden ilk yayımlayan kalır. yon ve yakitlar başlıktan
    okunur; iki yön birden geçiyorsa ya da yakıt yazmıyorsa boştur.
    """
    satirlar = []
    for haber in haberler:
        zaman = parse_timestamp(haber.get("tarih"))
        baslik, link = haber.get("baslik") or "", haber.get("link") or ""
        if (zaman is not None and zaman >= simdi - HABER_SURESI and link.startswith("https://")
                and ilgili_mi(baslik) and kaynak_kimligi(haber.get("kaynak") or "") not in _SAYILMAYAN_KAYNAKLAR):
            satirlar.append((zaman, baslik, link, _kaynak_adi(haber.get("kaynak") or "")))
    tekil: dict[str, tuple[datetime, str, str, str]] = {}
    for satir in sorted(satirlar):
        tekil.setdefault(_metin_kimligi(satir[1]), satir)
    return [{
        "baslik": baslik, "kaynak": kaynak, "link": link, "tarih": iso_utc(zaman),
        "yon": _yon(_kucult(baslik)),
        "yakitlar": [yakit for yakit, desen in YAKITLAR if desen.search(_kucult(baslik))],
    } for zaman, baslik, link, kaynak in sorted(tekil.values(), reverse=True)[:HABER_SINIRI]]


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
