"""Gerçekleşen zam ve indirim tespiti, il fiyat özeti (B8).

fiyat_gecmisi her istasyonun her fiyat değişimini ayrı satır olarak tutar
(tetikleyici `log_fiyat_degisimi`). Bir zam, aynı markanın istasyonlarının
çoğunun aynı koşuda aynı yönde değişmesidir. Bu modül o kayıtlardan:

1. marka olaylarını (marka × yakıt × koşu kümesi),
2. piyasa olaylarını (aynı yakıtta, aynı yönde, birkaç saat arayla değişen
   markaların birleşimi),
3. il × marka × yakıt fiyat özetini

çıkarır. Hesap fonksiyonları saftır. `main()` veritabanından yalnızca okur ve
sonucu yerel bir JSON dosyasına yazar; veritabanına hiçbir şey yazmaz.

Eşikler 90 günlük fiyat_gecmisi ölçümüne dayanır (Eylül–Aralık 2026):
- Gerçek zam ve indirimler her markada istasyonların ~%100'ünde, ±0,10 TL
  aynı tutarla görünür. En küçüğü 0,80 TL'dir (benzin, 10 Ekim).
- Günlük kıpırtı 0,05–0,30 TL arasındadır ve çoğu zaman markanın bir kısmında
  olur.
- Markalar aynı zamı 37 saate kadar arayla uygular (25–27 Kasım motorin
  indirimi: Aytemiz ve PO 25'i gece, Opet ve TotalEnergies 27'si öğlen).
  Aynı yakıtta birbirinden ayrı iki olay arasında en az 24 saat vardır ve o
  durumda bile ya yönleri zıttır ya da aynı markayı içerirler (1–2 Ekim LPG).
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Mapping

from freshness import parse_timestamp

# Aynı marka × yakıtın değişimleri bu süreden uzun arayla geldiyse ayrı koşudur.
# Bir koşu markanın bütün istasyonlarını birkaç dakikada yazar; koşular 6 saat
# arayla planlanır.
KUME_ARALIGI = timedelta(hours=3)

# Bir marka olayının dört şartı: medyan net fark OLAY_ESIGI_TL'yi geçmeli
# (kıpırtı en fazla 0,30 TL, en küçük gerçek olay 0,80 TL); en az MIN_ISTASYON
# istasyon değişmiş olmalı; bu, markanın o yakıtta fiyat gösterdiği
# istasyonların en az MIN_KAPSAM'ı olmalı; değişenlerin en az
# MIN_YON_TUTARLILIGI kadarı aynı yöne gitmeli.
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

# Tek markanın gördüğü ve fiyatın bu oranından büyük bir değişim şüphelidir:
# zam akışında işaretlenir, il özetinde "son değişim" olarak gösterilmez.
# Ölçülen en büyük gerçek değişim LPG'de %23'tür (2 Kasım, iki markada birden).
# 11 Aralık'taki tek markalı +%58,7 LPG değişimi bozuk bir kaynak satırının
# kopyalanmasıydı.
SUPHELI_ORAN = 0.30

# Uygulamanın fiyat olarak gösterdiği durumlar. ops_report.SHOWN_PRICE_STATUSES
# ile aynı küme; oradaki boş durumu "fresh" sayma kuralı burada gerekmez, çünkü
# price_status kolonu NOT NULL.
GOSTERILEN_DURUMLAR = frozenset({"fresh", "stale"})

SAYFA_BOYUTU = 1000


def iso_utc(an: datetime) -> str:
    """UTC, saniye hassasiyetinde ve `Z` sonekli ISO 8601 metni."""
    return an.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _yuvarla(deger: float) -> float:
    return round(deger, 2)


def _gorunur(istasyon: Mapping[str, Any]) -> bool:
    """Uygulamanın gösterdiği istasyon: aktif ve görünür."""
    return bool(istasyon.get("aktif", True)) and istasyon.get("visibility_status", "visible") == "visible"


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
    supheli: bool

    @property
    def markalar(self) -> tuple[str, ...]:
        return tuple(sorted(self.marka_farklari))

    @property
    def teyitli(self) -> bool:
        return len(self.marka_farklari) >= 2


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

    `populasyon[(marka, yakit)]`: markanın o yakıtta fiyat gösterdiği görünür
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

    sonuc = [
        PiyasaOlayi(
            yakit=yakit,
            yon=yon,
            fark=_yuvarla(statistics.median(grup.farklar.values())),
            zaman=grup.zaman,
            marka_farklari=dict(sorted(grup.farklar.items())),
            supheli=len(grup.farklar) == 1
            and any(abs(oran) > SUPHELI_ORAN for oran in grup.oranlar.values()),
        )
        for (yakit, yon), gruplar in acik.items()
        for grup in gruplar
    ]
    return sorted(sonuc, key=lambda o: (o.zaman, o.yakit, o.yon))


def supheli_olmayanlar(
    olaylar: Iterable[MarkaOlayi],
    piyasa: Iterable[PiyasaOlayi],
) -> list[MarkaOlayi]:
    """Şüpheli bir piyasa olayını oluşturan marka olaylarını eler.

    Şüphelilik piyasa düzeyinde belli olur (tek marka ve büyük oran); bu
    yüzden il özetine verilecek marka olayları buradan geçirilir.
    """
    supheli = {
        (marka, o.yakit, o.zaman)
        for o in piyasa if o.supheli
        for marka in o.marka_farklari
    }
    return [o for o in olaylar if (o.marka, o.yakit, o.baslangic) not in supheli]


def populasyon_hesapla(
    fiyat_satirlari: Iterable[Mapping[str, Any]],
    istasyonlar: Mapping[str, Mapping[str, Any]],
) -> dict[tuple[str, str], int]:
    """Marka × yakıt başına uygulamanın fiyat gösterdiği görünür istasyon sayısı."""
    sayac: dict[tuple[str, str], set[str]] = defaultdict(set)
    for satir in fiyat_satirlari:
        istasyon = istasyonlar.get(satir["istasyon_id"])
        if (istasyon is None or not _gorunur(istasyon)
                or satir.get("price_status") not in GOSTERILEN_DURUMLAR):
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
    Fiyat, ildeki satırların medyanıdır; il içinde fark varsa (ör. İstanbul
    Avrupa ve Anadolu) en düşük ve en yüksek de verilir. Durum, ildeki
    satırlardan biri fresh ise "fresh", hepsi stale ise "stale"dir.
    `son_dogrulama`, satırların en yeni doğrulama anıdır; hiçbirinde yoksa
    boştur (fiyatın değiştiği an olan `son_guncelleme` yerine geçmez).
    `olaylar` şüpheli olanlardan arındırılmış verilmelidir
    (`supheli_olmayanlar`).
    """
    olay_dizini: dict[tuple[str, str], list[MarkaOlayi]] = defaultdict(list)
    for olay in sorted(olaylar, key=lambda o: o.baslangic):
        olay_dizini[(olay.marka, olay.yakit)].append(olay)

    gruplar: dict[tuple[str, str, str], list[Mapping[str, Any]]] = defaultdict(list)
    for satir in fiyat_satirlari:
        istasyon = istasyonlar.get(satir["istasyon_id"])
        if (istasyon is None or not istasyon.get("il") or not _gorunur(istasyon)
                or satir.get("price_status") not in GOSTERILEN_DURUMLAR):
            continue
        gruplar[(istasyon["il"], satir["yakit_tipi"], istasyon["marka"])].append(satir)

    ozet: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    for il, yakit, marka in sorted(gruplar):
        satirlar = gruplar[(il, yakit, marka)]
        fiyatlar = [float(s["fiyat"]) for s in satirlar]
        dogrulamalar = [z for z in (parse_timestamp(s.get("son_dogrulama")) for s in satirlar) if z]
        kayit: dict[str, Any] = {
            "marka": marka,
            "fiyat": _yuvarla(statistics.median(fiyatlar)),
            "istasyon": len(satirlar),
            "durum": "fresh" if any(s["price_status"] == "fresh" for s in satirlar) else "stale",
            "son_dogrulama": iso_utc(max(dogrulamalar)) if dogrulamalar else None,
            "son_degisim": _son_degisim(olay_dizini, marka, yakit, il),
        }
        if min(fiyatlar) != max(fiyatlar):
            kayit["en_dusuk"] = _yuvarla(min(fiyatlar))
            kayit["en_yuksek"] = _yuvarla(max(fiyatlar))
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
    }


def ozet_olustur(
    gecmis_satirlari: Iterable[Mapping[str, Any]],
    fiyat_satirlari: list[Mapping[str, Any]],
    istasyon_satirlari: Iterable[Mapping[str, Any]],
    simdi: datetime,
) -> dict[str, Any]:
    """Ham tablo satırlarından uygulamanın ve web sayfalarının okuyacağı özeti kurar."""
    istasyonlar = {s["id"]: s for s in istasyon_satirlari}
    degisimler = degisimleri_hazirla(gecmis_satirlari, istasyonlar)
    olaylar = marka_olaylari(degisimler, populasyon_hesapla(fiyat_satirlari, istasyonlar))
    piyasa = piyasa_olaylari(olaylar)
    return {
        "olusturma": iso_utc(simdi),
        "zam_akisi": [piyasa_olayi_json(o) for o in reversed(piyasa)],
        "iller": il_ozeti(fiyat_satirlari, istasyonlar, supheli_olmayanlar(olaylar, piyasa)),
    }


def _hepsini_oku(istemci, tablo: str, kolonlar: str, gte: tuple[str, str] | None = None,
                 sayfa: int = SAYFA_BOYUTU) -> list[dict[str, Any]]:
    """Tabloyu benzersiz `id` sırasıyla sayfa sayfa okur.

    `degisim_tarihi` sıralama için yetmez: tetikleyici `now()` yazar ve bir toplu
    yazmadaki bütün satırlar aynı zamanı alır; eşit değerler sayfalar arasında
    kayar.
    """
    satirlar: list[dict[str, Any]] = []
    while True:
        sorgu = istemci.table(tablo).select(kolonlar)
        if gte is not None:
            sorgu = sorgu.gte(*gte)
        parca = sorgu.order("id").range(len(satirlar), len(satirlar) + sayfa - 1).execute().data or []
        satirlar.extend(parca)
        if len(parca) < sayfa:
            return satirlar


def _pozitif_gun(deger: str) -> int:
    gun = int(deger)
    if gun < 1:
        raise argparse.ArgumentTypeError("en az 1 gün olmalı")
    return gun


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Zam akışı ve il fiyat özeti (salt okuma).")
    parser.add_argument("--gun", type=_pozitif_gun, default=14,
                        help="fiyat_gecmisi'nden kaç gün geriye bakılsın (en az 1)")
    parser.add_argument("--cikti", required=True, help="özetin yazılacağı yerel JSON dosyası")
    args = parser.parse_args(argv)

    from config import supabase  # yalnızca komut satırında gerekir; testler istemcisiz çalışır

    if supabase is None:
        print("[FAIL] Supabase istemcisi yok (SUPABASE_URL ve anahtar gerekli).")
        return 1
    simdi = datetime.now(timezone.utc)
    baslangic = iso_utc(simdi - timedelta(days=args.gun))
    gecmis = _hepsini_oku(supabase, "fiyat_gecmisi",
                          "istasyon_id,yakit_tipi,eski_fiyat,yeni_fiyat,degisim_tarihi",
                          gte=("degisim_tarihi", baslangic))
    fiyatlar = _hepsini_oku(supabase, "fiyatlar", "istasyon_id,yakit_tipi,fiyat,price_status,son_dogrulama")
    istasyonlar = _hepsini_oku(supabase, "istasyonlar", "id,marka,il,aktif,visibility_status")
    ozet = ozet_olustur(gecmis, fiyatlar, istasyonlar, simdi)
    with open(args.cikti, "w", encoding="utf-8") as dosya:
        json.dump(ozet, dosya, ensure_ascii=False, separators=(",", ":"))
    print(f"[OK] {len(gecmis)} değişim, {len(ozet['zam_akisi'])} piyasa olayı, "
          f"{len(ozet['iller'])} il → {args.cikti}")
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    sys.exit(main())
