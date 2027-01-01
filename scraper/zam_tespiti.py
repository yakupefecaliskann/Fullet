"""Gerçekleşen zam ve indirim tespiti, il fiyat özeti (B8).

fiyat_gecmisi her istasyonun her fiyat değişimini ayrı satır olarak tutar
(tetikleyici `log_fiyat_degisimi`; migration 20261221120000'den beri
gösterilmeyen `unknown` fiyatın yenilenmesi yazılmaz). Bir zam, aynı markanın istasyonlarının
çoğunun aynı koşuda aynı yönde değişmesidir. Bu modül o kayıtlardan:

1. marka olaylarını (marka × yakıt × koşu kümesi),
2. piyasa olaylarını (aynı yakıtta, aynı yönde, birkaç saat arayla değişen
   markaların birleşimi),
3. il × marka × yakıt fiyat özetini

çıkarır. Özete haber başlıklarından beklenen zam ve indirimler de eklenir;
onların kuralları zam_beklentisi'ndedir. Hesap fonksiyonları saftır. `main()`
veritabanından yalnızca okur ve sonucu yerel bir JSON dosyasına yazar;
veritabanına hiçbir şey yazmaz.

Eşikler 90 günlük fiyat_gecmisi ölçümüne dayanır (Eylül–Aralık 2026):
- Gerçek zam ve indirimler her markada istasyonların ~%100'ünde, ±0,10 TL
  aynı tutarla görünür. En küçüğü 0,80 TL'dir (benzin, 10 Ekim).
- Günlük kıpırtı 0,05–0,30 TL arasındadır ve çoğu zaman markanın bir kısmında
  olur.
- Markalar aynı zamı 37 saate kadar arayla uygular (25–27 Kasım motorin
  indirimi: Aytemiz ve PO 25'i gece, Opet ve TotalEnergies 27'si öğlen).
  Aynı yakıtta birbirinden ayrı iki olay arasında yaklaşık bir gün ya da fazlası vardır
  (en kısası 23:59:59, 31 Aralık ve 1 Ocak motorin indirimleri) ve o
  durumda bile ya yönleri zıttır ya da aynı markayı içerirler (1–2 Ekim LPG).

Bilinen sınırlar (bildirime bağlamadan önce okunmalı):
- Kapsamın paydası bugünkü envanterdir. Bir marka sonradan büyüdüyse
  (TP: 1 Aralık öncesi 69, bugün 212 istasyon) eski olayları kapsam şartından
  düşebilir; olay kümesi zamanla değişebilir.
- Bir koşu markanın yarısından azını yazar, kalanı sonraki koşuda gelirse iki
  küme ayrı ayrı kapsam şartına takılabilir. 90 günde yaşanmadı.
- `--gun` penceresi bir kümeyi ortasından kesebilir. Markalar zamı saatlerce
  arayla uyguladığı için bir olay önce tek markalı (`teyitli` değil) görünür,
  sonra teyitli olur. Bildirim yalnızca teyitli olaydan ve kararlı bir olay
  kimliğiyle gönderilmeli. Pencerenin en eski ucundaki geç kalan tek marka
  "duzeltme" olarak da işaretlenebilir (ör. 5 Kasım Aytemiz -5,99, pencere
  olaydan birkaç saat sonra başlarsa).
- "duzeltme" kuralı yalnızca belirgin düzelmeleri yakalar: eski fiyat
  seviyeye 1 TL'den yakınsa ya da yeni fiyat seviyeye yarı yarıya
  yaklaşmıyorsa olay işaretlenmez. (Shell'in Eylül'den bayat fiyatı için bu
  sınır 20261221120000 ile kalkar: `unknown`'dan dönüş geçmişe yazılmaz.)
- Bir markanın kaynağı kesik (`unknown`) iken gelen zam, kaynak dönünce
  geçmişe yazılmaz; populasyon_hesapla o satırları paydada saydığı için o
  markanın olayı kapsam şartından düşebilir.
- Geçmişi olmayan yeni fiyatlar (Shell, Aralık 2026) bugünkü değerleriyle geçmiş
  anların piyasa seviyesine de girer; yalnızca tek markalı eski olayların
  "duzeltme" işaretini etkileyebilir ve `--gun` penceresi dolunca biter.
- Eşikler mutlak TL'dir; enflasyonla yeniden ölçülmelidir.
- Elle çalışan araçlar fiyat_gecmisi'ni etkiler: merge_duplicate_stations bayat
  bir fiyatı toplu yazarsa sahte değişim kaydı düşer; satırı silip yeniden
  ekleyen onarımlar (INSERT) ise hiç kayıt bırakmaz.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Iterable, Mapping, Sequence

from freshness import iso_utc, parse_timestamp
from models import USER_VISIBLE_STATUSES, is_shown_price
from zam_beklentisi import KUME_ARALIGI as BEKLENTI_KUME_ARALIGI
from zam_beklentisi import ONERILEN_MIN_GUN, beklenti_akisi, haber_akisi

# Aynı marka × yakıtın değişimleri bu süreden uzun arayla geldiyse ayrı koşudur.
# Bir koşu markanın bütün istasyonlarını birkaç dakikada yazar; koşular 6 saat
# arayla planlanır.
KUME_ARALIGI = timedelta(hours=3)

# Bir marka olayının dört şartı: medyan net fark OLAY_ESIGI_TL'yi geçmeli
# (kıpırtı en fazla 0,30 TL, en küçük gerçek olay 0,80 TL); en az MIN_ISTASYON
# istasyon değişmiş olmalı; bu, markanın o yakıtta satırı olan istasyonların en
# az MIN_KAPSAM'ı olmalı; değişenlerin en az MIN_YON_TUTARLILIGI kadarı aynı
# yöne gitmeli.
OLAY_ESIGI_TL = 0.50
MIN_ISTASYON = 20
MIN_KAPSAM = 0.50
MIN_YON_TUTARLILIGI = 0.90

# Bundan küçük net fark kayan nokta ve kuruş yuvarlamasıdır, değişim değildir.
NET_FARK_ALT_SINIRI = 0.005

# Piyasa olayı: aynı yakıtta, aynı yönde, ilk marka olayından en çok bu kadar
# sonra başlayan ve tutarı benzer olan marka olayları birleşir. Ölçülen en uzun
# gecikme 37 saattir.
PIYASA_PENCERESI = timedelta(hours=48)
BENZERLIK_TL = 0.50
BENZERLIK_ORANI = 0.25

# İki ayrı şüphe kuralı; şüpheli olay zam akışında işaretlenir, il özetinde
# "son değişim" olarak gösterilmez.
#
# "oran": tek markanın gördüğü ve fiyatın bu oranından büyük bir değişim.
# Ölçülen en büyük gerçek değişim LPG'de %23'tür (2 Kasım, iki markada birden).
# 11 Aralık'taki tek markalı +%58,7 LPG değişimi bozuk bir kaynak satırının
# kopyalanmasıydı.
SUPHELI_ORAN = 0.30
# "duzeltme": tek markalı bir olayda eski fiyat, diğer markaların o andaki
# fiyat seviyesinden bu kadar uzaksa ve yeni fiyat o seviyeye en az yarı yarıya
# yaklaşıyorsa olay piyasa hareketi değil, bayat ya da bozuk bir fiyatın
# düzelmesidir (ör. TotalEnergies LPG 69,64 → 46,5 iken PO LPG 47). Gerçek bir
# zamda eski fiyat zaten piyasa seviyesindedir ve yeni fiyat ondan uzaklaşır.
# Ülke medyanında markalar arası olağan fark 0,13 TL'dir (19 Aralık ölçümü).
DUZELTME_ESIGI_TL = 1.0

# Aynı kaynaktan okunan markalar birbirini teyit etmez: EPDK servisindeki tek bir
# bozukluk ikisini birden kaydırır (epdk_bot.KAYNAKLAR). Yedekten beslenen marka
# (yedek_fiyat.py) burada sayılmaz: kendi kaynağı düşmüşken gerçek bir zammın teyidi
# kaybolmasın. Bedeli: bot düşmüşken EPDK bütün markaları aynı yönde yanlış verirse o
# hata teyitli görünebilir (iki arıza birden gerekir).
ORTAK_KAYNAK = {"Shell": "EPDK", "Opet": "EPDK"}

SAYFA_BOYUTU = 1000


def _yuvarla(deger: float) -> float:
    return round(deger, 2)


def _bagimsiz_kaynak_sayisi(markalar: Iterable[str]) -> int:
    return len({ORTAK_KAYNAK.get(marka, marka) for marka in markalar})


def _gorunur(istasyon: Mapping[str, Any]) -> bool:
    """Uygulamanın gösterdiği istasyon: aktif ve anon'a açık durumda."""
    return (bool(istasyon.get("aktif", True))
            and istasyon.get("visibility_status", "visible") in USER_VISIBLE_STATUSES)


def _gosterilen_fiyat(satir: Mapping[str, Any], istasyonlar: Mapping[str, Mapping[str, Any]]) -> bool:
    """Uygulamanın bugün gösterdiği fiyat satırı: istasyonu görünür, durumu fresh ya da stale."""
    istasyon = istasyonlar.get(satir["istasyon_id"])
    return istasyon is not None and _gorunur(istasyon) and is_shown_price(satir)


@dataclass(frozen=True)
class Degisim:
    istasyon_id: str
    marka: str
    il: str | None
    yakit: str
    eski: float
    yeni: float
    zaman: datetime


@dataclass(frozen=True)
class MarkaOlayi:
    marka: str
    yakit: str
    fark: float
    eski: float
    oran: float
    istasyon: int
    kapsam: float
    baslangic: datetime
    bitis: datetime
    il_farklari: Mapping[str, float]


@dataclass(frozen=True)
class PiyasaOlayi:
    yakit: str
    yon: str
    fark: float
    zaman: datetime
    marka_farklari: Mapping[str, float]
    # Olayı oluşturan marka olaylarının başlangıcı: (marka, yakıt, başlangıç)
    # bir marka olayının kimliğidir.
    marka_baslangiclari: Mapping[str, datetime]
    supheli_neden: str | None

    @property
    def markalar(self) -> tuple[str, ...]:
        return tuple(sorted(self.marka_farklari))

    @property
    def teyitli(self) -> bool:
        return _bagimsiz_kaynak_sayisi(self.marka_farklari) >= 2

    @property
    def supheli(self) -> bool:
        return self.supheli_neden is not None


def degisimleri_hazirla(
    gecmis_satirlari: Iterable[Mapping[str, Any]],
    istasyonlar: Mapping[str, Mapping[str, Any]],
) -> list[Degisim]:
    """fiyat_gecmisi satırlarını istasyonun marka ve iliyle birleştirir.

    İstasyonu bilinmeyen, eski fiyatı olmayan (ilk kez yazılan) ya da zamanı
    okunamayan satırlar değişim değildir, atlanır.
    """
    degisimler = []
    for satir in gecmis_satirlari:
        istasyon = istasyonlar.get(satir["istasyon_id"])
        zaman = parse_timestamp(satir.get("degisim_tarihi"))
        if istasyon is None or satir.get("eski_fiyat") is None or zaman is None:
            continue
        degisimler.append(Degisim(
            istasyon_id=satir["istasyon_id"],
            marka=istasyon["marka"],
            il=istasyon.get("il"),
            yakit=satir["yakit_tipi"],
            eski=float(satir["eski_fiyat"]),
            yeni=float(satir["yeni_fiyat"]),
            zaman=zaman,
        ))
    return degisimler


def _kumeler(degisimler: list[Degisim]) -> list[list[Degisim]]:
    """Zamana göre sıralı değişimleri KUME_ARALIGI'ndan uzun boşluklarda böler."""
    kumeler: list[list[Degisim]] = []
    for degisim in sorted(degisimler, key=lambda d: d.zaman):
        if kumeler and degisim.zaman - kumeler[-1][-1].zaman <= KUME_ARALIGI:
            kumeler[-1].append(degisim)
        else:
            kumeler.append([degisim])
    return kumeler


def _kume_olayi(kume: list[Degisim], populasyon: int) -> MarkaOlayi | None:
    # İstasyon başına net değişim: kümedeki ilk eski fiyattan son yeni fiyata.
    # Aynı koşuda yazılıp geri alınan bir fiyat böylece değişim sayılmaz. Aynı
    # istasyonun aynı andaki (toplu yazmada `now()` eşit) iki kaydının sırası
    # belirsizdir; bu nadir durumda net fark yine iki kaydın toplamıdır.
    ilk: dict[str, Degisim] = {}
    son: dict[str, Degisim] = {}
    for degisim in kume:
        ilk.setdefault(degisim.istasyon_id, degisim)
        son[degisim.istasyon_id] = degisim
    net = {
        istasyon_id: son[istasyon_id].yeni - ilk[istasyon_id].eski
        for istasyon_id in ilk
        if abs(son[istasyon_id].yeni - ilk[istasyon_id].eski) >= NET_FARK_ALT_SINIRI
    }
    if len(net) < MIN_ISTASYON or populasyon <= 0:
        return None
    medyan_fark = statistics.median(net.values())
    if abs(medyan_fark) < OLAY_ESIGI_TL:
        return None
    ayni_yon = sum(1 for fark in net.values() if (fark > 0) == (medyan_fark > 0))
    if ayni_yon / len(net) < MIN_YON_TUTARLILIGI:
        return None
    kapsam = len(net) / populasyon
    if kapsam < MIN_KAPSAM:
        return None

    il_degerleri: dict[str, list[float]] = defaultdict(list)
    for istasyon_id, fark in net.items():
        il = ilk[istasyon_id].il
        if il:
            il_degerleri[il].append(fark)
    medyan_eski = statistics.median(ilk[istasyon_id].eski for istasyon_id in net)
    return MarkaOlayi(
        marka=kume[0].marka,
        yakit=kume[0].yakit,
        fark=_yuvarla(medyan_fark),
        eski=_yuvarla(medyan_eski),
        oran=round(medyan_fark / medyan_eski, 4) if medyan_eski else 0.0,
        istasyon=len(net),
        kapsam=round(min(kapsam, 1.0), 3),
        baslangic=kume[0].zaman,
        bitis=kume[-1].zaman,
        il_farklari={il: _yuvarla(statistics.median(v)) for il, v in sorted(il_degerleri.items())},
    )


def marka_olaylari(
    degisimler: Iterable[Degisim],
    populasyon: Mapping[tuple[str, str], int],
) -> list[MarkaOlayi]:
    """Her marka × yakıt için koşu kümelerinden olay şartını sağlayanları döndürür.

    `populasyon[(marka, yakit)]`: markanın o yakıtta satırı olan görünür
    istasyon sayısı (kapsamın paydası, bkz. `populasyon_hesapla`). Bilinmeyen
    marka × yakıt için olay çıkmaz.
    """
    gruplar: dict[tuple[str, str], list[Degisim]] = defaultdict(list)
    for degisim in degisimler:
        gruplar[(degisim.marka, degisim.yakit)].append(degisim)
    olaylar = []
    for anahtar, grup in gruplar.items():
        for kume in _kumeler(grup):
            olay = _kume_olayi(kume, populasyon.get(anahtar, 0))
            if olay is not None:
                olaylar.append(olay)
    return sorted(olaylar, key=lambda o: (o.baslangic, o.marka, o.yakit))


@dataclass
class _AcikPiyasaOlayi:
    zaman: datetime
    referans: float
    farklar: dict[str, float] = field(default_factory=dict)
    oranlar: dict[str, float] = field(default_factory=dict)
    baslangiclar: dict[str, datetime] = field(default_factory=dict)


def _benzer(fark: float, referans: float) -> bool:
    return abs(fark - referans) <= max(BENZERLIK_TL, BENZERLIK_ORANI * abs(referans))


def piyasa_olaylari(olaylar: Iterable[MarkaOlayi]) -> list[PiyasaOlayi]:
    """Marka olaylarını yakıt ve yön bazında piyasa olaylarına birleştirir.

    Marka olayları başlangıç zamanı (eşitlikte marka adı) sırasıyla işlenir; sonuç
    girdi sırasından bağımsızdır. Bir marka olayı, açık piyasa olaylarından
    şu üç şartı sağlayan İLKİNE katılır: ilk marka olayından en çok
    PIYASA_PENCERESI sonra başlamış olmalı, tutarı o olayın ilk (referans)
    tutarına benzemeli ve aynı marka o olayda henüz bulunmamalı (aynı markanın
    art arda iki zammı iki ayrı olaydır). Hiçbiri uymazsa yeni olay açar.
    Burada yalnızca "oran" şüphesi konur; "duzeltme" için bkz.
    `duzeltmeleri_isaretle`.
    """
    acik: dict[tuple[str, str], list[_AcikPiyasaOlayi]] = defaultdict(list)
    for olay in sorted(olaylar, key=lambda o: (o.baslangic, o.marka)):
        yon = "zam" if olay.fark > 0 else "indirim"
        hedef = next(
            (grup for grup in acik[(olay.yakit, yon)]
             if olay.baslangic - grup.zaman <= PIYASA_PENCERESI
             and olay.marka not in grup.farklar
             and _benzer(olay.fark, grup.referans)),
            None,
        )
        if hedef is None:
            hedef = _AcikPiyasaOlayi(zaman=olay.baslangic, referans=olay.fark)
            acik[(olay.yakit, yon)].append(hedef)
        hedef.farklar[olay.marka] = olay.fark
        hedef.oranlar[olay.marka] = olay.oran
        hedef.baslangiclar[olay.marka] = olay.baslangic

    sonuc = []
    for (yakit, yon), gruplar in acik.items():
        for grup in gruplar:
            tek_kaynakli = _bagimsiz_kaynak_sayisi(grup.farklar) == 1
            asiri = any(abs(oran) > SUPHELI_ORAN for oran in grup.oranlar.values())
            sonuc.append(PiyasaOlayi(
                yakit=yakit,
                yon=yon,
                fark=_yuvarla(statistics.median(grup.farklar.values())),
                zaman=grup.zaman,
                marka_farklari=dict(sorted(grup.farklar.items())),
                marka_baslangiclari=dict(sorted(grup.baslangiclar.items())),
                supheli_neden="oran" if tek_kaynakli and asiri else None,
            ))
    return sorted(sonuc, key=lambda o: (o.zaman, o.yakit, o.yon))


SeviyeFonksiyonu = Callable[[str, datetime, frozenset[str]], float | None]


def _an_fiyati(liste: Sequence[Degisim], bugun: float, an: datetime) -> float:
    """Satırın `an` anındaki fiyatı: `an`dan sonraki ilk değişimin eski fiyatı, yoksa bugünkü fiyat."""
    return next((d.eski for d in liste if d.zaman >= an), bugun)


def piyasa_seviyesi(
    degisimler: Iterable[Degisim],
    fiyat_satirlari: Iterable[Mapping[str, Any]],
    istasyonlar: Mapping[str, Mapping[str, Any]],
) -> SeviyeFonksiyonu:
    """`seviye(yakit, an, haric_markalar)`: o anda diğer markaların medyan fiyatı.

    Bugün gösterilen her fiyat satırının `an` anındaki fiyatı geçmişten geri
    hesaplanır: `an`dan sonraki ilk değişimin eski fiyatı, hiç değişimi yoksa
    bugünkü fiyat. İlk kayıtlı değişimi `an`dan sonra olan satır seviyeye
    girmez: o istasyon `an`da henüz yok olabilir (tetikleyici yalnızca
    güncellemeyi kaydeder, ilk yazımı değil) ve fiyatı bilinmez. 1 Aralık'ta
    eklenen 143 TP istasyonu bu yüzden Kasım seviyesine katılmaz. Gösterilen
    satırı olmayan (ör. fiyatsız Shell, bozuk TotalEnergies LPG) markalar da
    girmez. MIN_ISTASYON'dan az satır kalırsa sonuç None'dır: bugün LPG'yi
    yalnızca PO veriyor, ya da `--gun` penceresi olaydan kısa süre önce
    başladığı için satırların çoğu dışarıda kaldı (8 Aralık motorini, pencere
    olaydan 2 gün önce başlarsa 4914 yerine 3 satır ve 6 TL hatalı seviye).
    """
    gecmis: dict[tuple[str, str], list[Degisim]] = defaultdict(list)
    for degisim in degisimler:
        gecmis[(degisim.istasyon_id, degisim.yakit)].append(degisim)
    for liste in gecmis.values():
        liste.sort(key=lambda d: d.zaman)

    satirlar: dict[str, list[tuple[str, float, list[Degisim]]]] = defaultdict(list)
    for satir in fiyat_satirlari:
        if not _gosterilen_fiyat(satir, istasyonlar):
            continue
        anahtar = (satir["istasyon_id"], satir["yakit_tipi"])
        satirlar[satir["yakit_tipi"]].append(
            (istasyonlar[satir["istasyon_id"]]["marka"], float(satir["fiyat"]), gecmis.get(anahtar, [])))

    def seviye(yakit: str, an: datetime, haric: frozenset[str]) -> float | None:
        fiyatlar = [
            _an_fiyati(liste, bugun, an)
            for marka, bugun, liste in satirlar.get(yakit, [])
            if marka not in haric and not (liste and liste[0].zaman >= an)
        ]
        return statistics.median(fiyatlar) if len(fiyatlar) >= MIN_ISTASYON else None

    return seviye


def _duzeltme_mi(eski: float, yeni: float, seviye: float) -> bool:
    """Eski fiyat seviyeden DUZELTME_ESIGI_TL'den uzak ve yeni fiyat bu uzaklığın yarısından yakın mı."""
    uzaklik = abs(eski - seviye)
    return uzaklik > DUZELTME_ESIGI_TL and abs(yeni - seviye) < uzaklik / 2


def duzeltmeleri_isaretle(
    piyasa: Iterable[PiyasaOlayi],
    olaylar: Iterable[MarkaOlayi],
    seviye: SeviyeFonksiyonu,
) -> list[PiyasaOlayi]:
    """Bir fiyat düzeltmesi olan tek kaynaklı piyasa olayını şüpheli işaretler.

    Seviye olayda olmayan markalardan ölçülür. Zamı ilk uygulayan markada diğerlerinin
    fiyatı onun eski fiyatına eşittir ve olay işaretlenmez. Teyitli (en az iki
    kaynaklı) olaya bu kural uygulanmaz: birbirinden bağımsız iki kaynağın aynı
    yönde benzer tutarda değişmesi zaten teyittir, geri hesaplanan seviyenin
    hata payı ise gerçek bir zammı gizleyebilir (ilk denemede envanteri sonradan
    büyüyen TP yüzünden Kasım'ın beş gerçek indirimi böyle işaretlenmişti).
    """
    dizin = {(o.marka, o.yakit, o.baslangic): o for o in olaylar}
    sonuc = []
    for piyasa_olayi in piyasa:
        if not piyasa_olayi.supheli and not piyasa_olayi.teyitli:
            baslangiclar = piyasa_olayi.marka_baslangiclari
            duzey = seviye(piyasa_olayi.yakit, piyasa_olayi.zaman, frozenset(baslangiclar))
            olayin_markalari = [dizin[(marka, piyasa_olayi.yakit, an)] for marka, an in baslangiclar.items()]
            if duzey is not None and all(_duzeltme_mi(o.eski, o.eski + o.fark, duzey) for o in olayin_markalari):
                piyasa_olayi = replace(piyasa_olayi, supheli_neden="duzeltme")
        sonuc.append(piyasa_olayi)
    return sonuc


def supheli_olmayanlar(
    olaylar: Iterable[MarkaOlayi],
    piyasa: Iterable[PiyasaOlayi],
) -> list[MarkaOlayi]:
    """Şüpheli bir piyasa olayını oluşturan marka olaylarını eler.

    Şüphelilik piyasa düzeyinde belli olur; bu yüzden il özetine verilecek
    marka olayları buradan geçirilir.
    """
    supheli = {
        (marka, piyasa_olayi.yakit, an)
        for piyasa_olayi in piyasa if piyasa_olayi.supheli
        for marka, an in piyasa_olayi.marka_baslangiclari.items()
    }
    return [o for o in olaylar if (o.marka, o.yakit, o.baslangic) not in supheli]


def populasyon_hesapla(
    fiyat_satirlari: Iterable[Mapping[str, Any]],
    istasyonlar: Mapping[str, Mapping[str, Any]],
) -> dict[tuple[str, str], int]:
    """Marka × yakıt başına o yakıtta satırı olan görünür istasyon sayısı.

    Fiyat durumu (fresh/stale/unknown) bilerek gözetilmez: bugün bilinmeyen
    durumdaki bir satır geçmişteki olay anında fiyat gösteriyordu. Payda bugünkü
    gösterilen fiyatlara bağlansaydı, kaynağı sonradan bozulan bir markanın
    (TotalEnergies LPG, 11 Aralık'tan beri) bütün geçmiş olayları düşerdi.
    """
    sayac: dict[tuple[str, str], set[str]] = defaultdict(set)
    for satir in fiyat_satirlari:
        istasyon = istasyonlar.get(satir["istasyon_id"])
        if istasyon is None or not _gorunur(istasyon):
            continue
        sayac[(istasyon["marka"], satir["yakit_tipi"])].add(satir["istasyon_id"])
    return {anahtar: len(kume) for anahtar, kume in sayac.items()}


def _son_degisim(
    olay_dizini: Mapping[tuple[str, str], list[MarkaOlayi]],
    marka: str,
    yakit: str,
    il: str,
) -> dict[str, Any] | None:
    for olay in reversed(olay_dizini.get((marka, yakit), [])):
        if il in olay.il_farklari:
            return {"fark": olay.il_farklari[il], "tarih": iso_utc(olay.baslangic)}
    return None


def il_ozeti(
    fiyat_satirlari: Iterable[Mapping[str, Any]],
    istasyonlar: Mapping[str, Mapping[str, Any]],
    olaylar: Iterable[MarkaOlayi],
) -> dict[str, dict[str, list[dict[str, Any]]]]:
    """il → yakıt → markalar (alfabetik) özetini kurar.

    Yalnızca görünür istasyonların gösterilen (fresh/stale) fiyatları sayılır.
    Her il × marka × yakıt grubu ayrı özetlenir: grupta fresh satır varsa özet
    yalnızca fresh satırlardan kurulur ve durum "fresh" olur; yoksa stale
    satırlardan ve durum "stale"dir. Bir zamdan
    hemen sonra eski fiyatlı stale satırlar böylece taze fiyatı geri çekmez.
    Fiyat, satırların alt medyanıdır (çift sayıda satırda ikisinin ortası
    değil, küçüğü): gösterilen fiyat her zaman ildeki gerçek bir istasyonun
    fiyatıdır. İl içinde fark varsa (ör. İstanbul Avrupa ve Anadolu) en düşük
    ve en yüksek de verilir. `son_dogrulama`, satırların en yeni doğrulama
    anıdır; hiçbirinde yoksa boştur (fiyatın değiştiği an olan
    `son_guncelleme` yerine geçmez). `olaylar` şüpheli olanlardan arındırılmış
    verilmelidir (`supheli_olmayanlar`). `degisim_izlenmez` işaretli satırların
    (epdk_lpg) kaydı da işaretlidir: o markanın zammı akışta hiç görünmez.
    """
    olay_dizini: dict[tuple[str, str], list[MarkaOlayi]] = defaultdict(list)
    for olay in sorted(olaylar, key=lambda o: o.baslangic):
        olay_dizini[(olay.marka, olay.yakit)].append(olay)

    gruplar: dict[tuple[str, str, str], list[Mapping[str, Any]]] = defaultdict(list)
    for satir in fiyat_satirlari:
        if not _gosterilen_fiyat(satir, istasyonlar):
            continue
        istasyon = istasyonlar[satir["istasyon_id"]]
        if istasyon.get("il"):
            gruplar[(istasyon["il"], satir["yakit_tipi"], istasyon["marka"])].append(satir)

    ozet: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    for il, yakit, marka in sorted(gruplar):
        tum = gruplar[(il, yakit, marka)]
        taze = [s for s in tum if s["price_status"] != "stale"]  # boş durum da tazedir (is_shown_price)
        satirlar = taze or tum
        fiyatlar = [float(s["fiyat"]) for s in satirlar]
        dogrulamalar = [z for z in (parse_timestamp(s.get("son_dogrulama")) for s in satirlar) if z]
        kayit: dict[str, Any] = {
            "marka": marka,
            "fiyat": _yuvarla(statistics.median_low(fiyatlar)),
            "istasyon": len(satirlar),
            "durum": "fresh" if taze else "stale",
            "son_dogrulama": iso_utc(max(dogrulamalar)) if dogrulamalar else None,
            "son_degisim": _son_degisim(olay_dizini, marka, yakit, il),
        }
        if min(fiyatlar) != max(fiyatlar):
            kayit["en_dusuk"] = _yuvarla(min(fiyatlar))
            kayit["en_yuksek"] = _yuvarla(max(fiyatlar))
        if all(s.get("degisim_izlenmez") for s in satirlar):
            kayit["degisim_izlenmez"] = True
        ozet[il][yakit].append(kayit)
    return {il: dict(yakitlar) for il, yakitlar in ozet.items()}


def piyasa_olayi_json(olay: PiyasaOlayi) -> dict[str, Any]:
    return {
        "yakit": olay.yakit,
        "yon": olay.yon,
        "fark": olay.fark,
        "zaman": iso_utc(olay.zaman),
        "markalar": dict(olay.marka_farklari),
        "teyitli": olay.teyitli,
        "supheli": olay.supheli,
        "supheli_neden": olay.supheli_neden,
    }


def ozet_olustur(
    gecmis_satirlari: Iterable[Mapping[str, Any]],
    fiyat_satirlari: Sequence[Mapping[str, Any]],
    istasyon_satirlari: Iterable[Mapping[str, Any]],
    simdi: datetime,
    haber_satirlari: Iterable[Mapping[str, Any]] = (),
    pencere_baslangici: datetime | None = None,
    il_ek_satirlari: Iterable[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """Ham tablo satırlarından uygulamanın ve web sayfalarının okuyacağı özeti kurar.

    `fiyat_satirlari` üç kez dolaşılır; bu yüzden tek geçişlik bir yineleyici değil,
    bir dizi olmalıdır. `haber_satirlari` (baslik, kaynak, tarih, link) beklenen zam ve
    indirimleri verir (zam_beklentisi); durumları aynı piyasa olaylarıyla belirlenir.
    Satırlar `pencere_baslangici`'ndan okunduysa o verilir: pencerenin başında
    eksik okunmuş olabilecek beklentiler atlanır. `il_ek_satirlari` yalnızca il
    özetine girer (epdk_lpg.il_satirlari), zam tespitine girmez.
    """
    istasyonlar = {s["id"]: s for s in istasyon_satirlari}
    degisimler = degisimleri_hazirla(gecmis_satirlari, istasyonlar)
    olaylar = marka_olaylari(degisimler, populasyon_hesapla(fiyat_satirlari, istasyonlar))
    piyasa = duzeltmeleri_isaretle(piyasa_olaylari(olaylar), olaylar,
                                   piyasa_seviyesi(degisimler, fiyat_satirlari, istasyonlar))
    return {
        "olusturma": iso_utc(simdi),
        "zam_akisi": [piyasa_olayi_json(o) for o in reversed(piyasa)],
        "beklentiler": beklenti_akisi(haber_satirlari, piyasa, simdi, pencere_baslangici),
        "haberler": haber_akisi(haber_satirlari, simdi),
        "iller": il_ozeti([*fiyat_satirlari, *il_ek_satirlari], istasyonlar, supheli_olmayanlar(olaylar, piyasa)),
    }


def _hepsini_oku(istemci, tablo: str, kolonlar: str, gte: tuple[str, str] | None = None,
                 sayfa: int = SAYFA_BOYUTU) -> list[dict[str, Any]]:
    """Tabloyu `id` anahtarıyla (keyset) sayfa sayfa, boş sayfaya dek okur.

    Her sayfa bir öncekinin son `id`'sinden büyükleri ister. Kaydırmalı
    (offset) okumanın aksine okuma sırasında eklenen ya da silinen satır,
    sayfalardaki satırları kaydırıp tekrar ya da kayıp üretmez. Boş sayfaya
    dek okumak, sunucunun satır sınırı `sayfa`dan küçük olsa bile tabloyu
    sessizce yarıda kesmez. Okuma sırasında eklenen bir satır, imlecin
    gerisinde kalan bir `id` aldıysa bu okumada görünmez; sonraki koşuda gelir.
    """
    secim = kolonlar if "id" in kolonlar.split(",") else f"id,{kolonlar}"
    satirlar: list[dict[str, Any]] = []
    while True:
        sorgu = istemci.table(tablo).select(secim)
        if gte is not None:
            sorgu = sorgu.gte(*gte)
        if satirlar:
            sorgu = sorgu.gt("id", satirlar[-1]["id"])
        parca = sorgu.order("id").limit(sayfa).execute().data or []
        if not parca:
            return satirlar
        satirlar.extend(parca)


def _pozitif_gun(deger: str) -> int:
    gun = int(deger)
    if gun < 1:
        raise argparse.ArgumentTypeError("en az 1 gün olmalı")
    return gun


def gun_argumani(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--gun", type=_pozitif_gun, default=14,
                        help="fiyat_gecmisi ve haberlerden kaç gün geriye bakılsın (en az 1). "
                             f"Beklentiler pencerenin ilk {BEKLENTI_KUME_ARALIGI / timedelta(hours=1):.0f} "
                             f"saatini atlar; en az {ONERILEN_MIN_GUN} gün önerilir.")


def ozet_oku(
    istemci,
    gun: int,
    il_ek_satirlari: Callable[[list[dict[str, Any]], datetime], list[dict[str, Any]]] | None = None,
) -> dict[str, Any] | None:
    """Veritabanından salt okuyup özeti kurar; okuma boş gelirse None (nedeni basılır).

    `istemci` None ise komut satırındaki gibi config.supabase kullanılır.
    `il_ek_satirlari` okunan istasyonlardan il özetinin ek satırlarını üretir.
    """
    if gun < ONERILEN_MIN_GUN:
        print(f"[WARN] --gun {gun}: beklenti akışı {ONERILEN_MIN_GUN} günden kısa pencerede "
              "beklentilerin bir kısmını göstermez.")
    if istemci is None:
        import config  # yalnızca komut satırında; testler kendi istemcisini verir
        istemci = config.supabase
    if istemci is None:
        print("[FAIL] Supabase istemcisi yok (SUPABASE_URL ve anahtar gerekli).")
        return None
    simdi = datetime.now(timezone.utc)
    pencere = simdi - timedelta(days=gun)
    baslangic = iso_utc(pencere)
    gecmis = _hepsini_oku(istemci, "fiyat_gecmisi",
                          "istasyon_id,yakit_tipi,eski_fiyat,yeni_fiyat,degisim_tarihi",
                          gte=("degisim_tarihi", baslangic))
    fiyatlar = _hepsini_oku(istemci, "fiyatlar", "istasyon_id,yakit_tipi,fiyat,price_status,son_dogrulama")
    istasyonlar = _hepsini_oku(istemci, "istasyonlar", "id,marka,il,ilce,aktif,visibility_status")
    haberler = _hepsini_oku(istemci, "haberler", "baslik,kaynak,tarih,link", gte=("tarih", baslangic))
    if not fiyatlar or not istasyonlar:
        print(f"[FAIL] Okuma boş geldi (fiyatlar {len(fiyatlar)}, istasyonlar {len(istasyonlar)}); "
              "özet yazılmadı.")
        return None
    if not gecmis:
        print(f"[WARN] Son {gun} günde hiç fiyat değişimi yok; zam akışı boş olacak.")
    ek = il_ek_satirlari(istasyonlar, simdi) if il_ek_satirlari else []
    ozet = ozet_olustur(gecmis, fiyatlar, istasyonlar, simdi, haberler, pencere, ek)
    print(f"[OK] {len(gecmis)} değişim, {len(ozet['zam_akisi'])} piyasa olayı, "
          f"{len(haberler)} haber, {len(ozet['beklentiler'])} beklenti, {len(ozet['iller'])} il")
    return ozet


def main(argv: list[str] | None = None, istemci=None) -> int:
    parser = argparse.ArgumentParser(description="Zam akışı ve il fiyat özeti (salt okuma).")
    gun_argumani(parser)
    parser.add_argument("--cikti", required=True, help="özetin yazılacağı yerel JSON dosyası")
    args = parser.parse_args(argv)

    ozet = ozet_oku(istemci, args.gun)
    if ozet is None:
        return 1
    gecici = f"{args.cikti}.tmp"
    with open(gecici, "w", encoding="utf-8") as dosya:
        json.dump(ozet, dosya, ensure_ascii=False, separators=(",", ":"))
    os.replace(gecici, args.cikti)
    print(f"[OK] → {args.cikti}")
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    sys.exit(main())
