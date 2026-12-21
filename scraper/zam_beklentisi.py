"""Haber başlıklarından beklenen zam ve indirim (B8b).

news_bot başlıkları `haberler` tablosuna yazar (baslik, kaynak, tarih).
Başlıkların çoğu soru ya da günlük fiyat listesidir ("zam var mı?") ve
kaynaklar birbiriyle çelişebilir: 19 Aralık'ta bir kaynak "motorine indirim
bekleniyor" derken iki kaynak "motorine zam bekleniyor" diyordu.

Bu modül yalnızca bir yakıt için açık bir beklenti bildiren cümleleri sayar.
Aynı yakıt ve yöndeki iddiaları zamana göre kümeler ve bir kümeyi iki şartla
beklenti sayar:

- en az iki bağımsız kaynak,
- aynı dönemde karşı yönü bekleyen kaynakların en az üç katı kaynak.

Tutar yalnızca en az iki kaynak birbirine yakın tutar verdiyse gösterilir.
Bir beklenti, aynı yakıt ve yönde bir piyasa olayı (zam_tespiti) süresi içinde
gerçekleşince "gerceklesti", gerçekleşmezse "yansimadi" olur.

Ne kadar güvenilir (Eylül–Aralık 2026, 2.311 başlık, 27 gerçek olay; ölçüm
Fullet-plan/kapi/B8/b8b_esik_taramasi_cikti.txt): bu kurallarla 22 beklentinin
17'si gerçekleşti, 4'ü yansımadı (isabet ~%81). Aynı beklentiler rastgele anlara
konunca tutma oranı ~%32: haberin gerçek sinyali ~2,5 kat ve tavanı ~%80-88.
Yansımayanlar başlıktan bilinemezdi (ör. 12-13 Aralık indirimini ÖTV artışı
iptal etti). Bu yüzden:

- Akışta beklenti "haberlere göre" ve kaynak sayısıyla gösterilir; sonradan
  sonucu dürüstçe yazılır ("gerçekleşti +2,10" ya da "yansımadı"). Akışın
  kuralı PRD v2'ninkidir: en az iki bağımsız kaynak.
- Bildirim akıştan daha sıkıdır: yalnızca BILDIRIM_MIN_KAYNAK kaynaklı ve karşı
  kaynağı olmayan beklenti uygundur (`bildirime_uygun`). Aynı dönemde 14
  beklentinin 12'si gerçekleşti (~%86); yansımayan ikisini 16 Aralık ÖTV
  artışı iptal etti (Fullet-plan/kapi/B8/b8b_son_kural_olcum_cikti.txt).
- Veri az (22 beklenti): eşikler bu veriye ince ayar yapılmadı, yalnızca
  belirgin farklar seçildi. Haber biriktikçe yeniden ölçülmeli.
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
_TUTARLAR = (
    (re.compile(r"(\d+)\s*lira\s*(\d{1,2})\s*kuruş"), lambda m: int(m[1]) + int(m[2]) / 100),
    (re.compile(r"(\d+)[.,](\d{1,2})\s*(?:tl|lira)\b"), lambda m: int(m[1]) + int(m[2].ljust(2, "0")) / 100),
    (re.compile(r"(\d+)\s*(?:tl|lira)\b"), lambda m: float(m[1])),
    (re.compile(r"(\d+)\s*kuruş"), lambda m: int(m[1]) / 100),
)
# Bir zam tutarı bu aralıkta olur; dışı fiyat düzeyidir ("litresi 90 lirayı aşacak")
# ya da depo maliyetidir ("deponun maliyeti 105 lira artacak").
MIN_TUTAR, MAX_TUTAR = 0.05, 15.0
# Cümle sonu: ünlem, soru, iki nokta, noktalı virgül, dikey çizgi ya da iki
# rakam arasında olmayan nokta ("2.10 TL" bölünmez).
_CUMLE = re.compile(r"[^!?:;|]+?(?:[!?:;|]|(?<!\d)\.(?!\d)|$)")

# Aynı yakıt ve yöndeki iddialar bu süreden uzun arayla geldiyse ayrı beklentidir.
# Aynı haber dalgası 2-3 gün sürüyor; 36 saatte bölünen dalgalar ikinci, geç
# kalmış bir beklenti üretiyor ve isabeti düşürüyordu (ölçüm: %70 → %81).
KUME_ARALIGI = timedelta(hours=60)
MIN_KAYNAK = 2
# Bildirime uygunluk: en az bu kadar kaynak ve hiç karşı kaynak yok.
BILDIRIM_MIN_KAYNAK = 3
CELISKI_KATI = 3
CELISKI_PAYI = timedelta(hours=12)
TUTAR_UYUMU = 0.30
# Son haberden sonra bu süre içinde gerçekleşmeyen beklenti "yansımadı" olur;
# gerçekleşen olay ilk haberden en çok CELISKI_PAYI önce olabilir (geç yazılan
# "bekleniyor" haberi).
GERCEKLESME_SURESI = timedelta(hours=72)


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


def _tutar(cumle: str) -> float | None:
    for desen, cevir in _TUTARLAR:
        for eslesme in desen.finditer(cumle):
            deger = round(cevir(eslesme), 2)
            if MIN_TUTAR <= deger <= MAX_TUTAR:
                return deger
    return None


def basligi_coz(baslik: str) -> list[Iddia]:
    """Başlıktaki açık beklenti cümlelerinden (yakıt, yön, tutar) iddialarını çıkarır.

    Soru, olumsuz, gerçekleşmiş ya da hem zam hem indirim geçen cümleler sayılmaz.
    Yakıtı belli olmayan ("akaryakıta zam") cümleler de sayılmaz. Aynı başlıkta
    bir yakıt için iki yön birden iddia edilirse o yakıt atlanır.
    """
    bulunan: dict[tuple[str, str], float | None] = {}
    for cumle in _CUMLE.findall(_kucult(baslik)):
        cumle = cumle.strip()
        if (not cumle or _SORU.search(cumle) or _OLUMSUZ.search(cumle)
                or _GERCEKLESEN.search(cumle) or not _BEKLENEN.search(cumle)):
            continue
        zam, indirim = bool(_ZAM.search(cumle)), bool(_INDIRIM.search(cumle))
        if zam == indirim:
            continue
        yon = "zam" if zam else "indirim"
        tutar = _tutar(cumle)
        for yakit, desen in YAKITLAR:
            if desen.search(cumle):
                onceki = bulunan.get((yakit, yon))
                bulunan[(yakit, yon)] = onceki if onceki is not None else tutar
    iki_yonlu = {y for (y, _) in bulunan if (y, "zam") in bulunan and (y, "indirim") in bulunan}
    return [Iddia(y, yon, t) for (y, yon), t in sorted(bulunan.items()) if y not in iki_yonlu]


def _kaynak(ad: str) -> str:
    return " ".join(_kucult(ad).split())


def beklentiler(haberler: Iterable[Mapping[str, Any]]) -> list[Beklenti]:
    """Haber satırlarından (baslik, kaynak, tarih) beklentileri kurar."""
    iddialar: dict[tuple[str, str], list[tuple[datetime, str, float | None]]] = defaultdict(list)
    for haber in haberler:
        zaman = parse_timestamp(haber.get("tarih"))
        if zaman is None or not haber.get("baslik"):
            continue
        kaynak = _kaynak(haber.get("kaynak") or "")
        for iddia in basligi_coz(haber["baslik"]):
            iddialar[(iddia.yakit, iddia.yon)].append((zaman, kaynak, iddia.tutar))

    sonuc = []
    for (yakit, yon), liste in iddialar.items():
        liste.sort(key=lambda x: x[0])
        kumeler: list[list[tuple[datetime, str, float | None]]] = []
        for kayit in liste:
            if kumeler and kayit[0] - kumeler[-1][-1][0] <= KUME_ARALIGI:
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
    return sorted(sonuc, key=lambda b: (b.ilk_haber, b.yakit))


def _ortak_tutar(kume: list[tuple[datetime, str, float | None]]) -> float | None:
    """En az iki kaynağın birbirine TUTAR_UYUMU içinde verdiği tutarın medyanı."""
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
    """("gerceklesti", olay), ("yansimadi", None) ya da ("beklenen", None)."""
    for olay in olaylar:
        if (olay.yakit == beklenti.yakit and olay.yon == beklenti.yon and not olay.supheli
                and beklenti.ilk_haber - CELISKI_PAYI <= olay.zaman
                <= beklenti.son_haber + GERCEKLESME_SURESI):
            return "gerceklesti", olay
    if simdi > beklenti.son_haber + GERCEKLESME_SURESI:
        return "yansimadi", None
    return "beklenen", None


def beklenti_json(beklenti: Beklenti, olaylar: Iterable[Olay], simdi: datetime) -> dict[str, Any]:
    durum, olay = durum_belirle(beklenti, olaylar, simdi)
    return {
        "yakit": beklenti.yakit,
        "yon": beklenti.yon,
        "tutar": beklenti.tutar,
        "kaynak_sayisi": len(beklenti.kaynaklar),
        "karsi_kaynak_sayisi": len(beklenti.karsi_kaynaklar),
        "bildirime_uygun": beklenti.bildirime_uygun,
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
) -> list[dict[str, Any]]:
    """Haber satırlarından beklenti akışı, en yeni beklenti başta."""
    olaylar = list(olaylar)
    return [beklenti_json(b, olaylar, simdi) for b in reversed(beklentiler(haberler))]
