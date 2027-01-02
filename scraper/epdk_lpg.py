"""Shell, Aytemiz ve TotalEnergies'in il LPG (otogaz) fiyatı.

Önce dağıtıcının kendi sitesi okunur (lpg_siteleri.py, 2 Ocak 2027'den beri); okunamayan
marka EPDK'nın açık LPG tarife servisinden tamamlanır (`epdkden_oku`).

Yalnızca yayın verisinin il özetine girer (zam_tespiti.il_ozeti: uygulamanın
Fiyatlar ekranı ve il sayfaları), veritabanına yazılmaz: hangi istasyonun LPG
sattığı bilinmiyor, istasyona yazılsaydı satmayan istasyon da LPG'li görünürdü.

Servis (sorgu 54: gün gg/aa/yyyy, il kodu) o gün geçerli tarifeyi dağıtıcı
unvanıyla döndürür. Doğrulama: Petrol Ofisi'nin buradaki fiyatı kendi sitesiyle
aynıydı (25 Aralık 2026, Ankara 46,59); Shell'inki, kapanan kendi sitesiyle İzmir,
Antalya ve Van'da birebirdi (3 Eylül 2026). Opet, TotalEnergies ve Türkiye
Petrolleri'nin kendi adına tarifesi yok (Güzel Enerji yalnızca bir bölgede veriyor).

TotalEnergies istasyonlarında Milangaz otogazı satılır (iki şirketin de sitesi böyle
yazıyor, 28 Aralık 2026); fiyatı bu yüzden Milangaz'ın, yani Likitgaz'ın tarifesidir.
Kendi fiyat servisi otogazı yalnızca bir ilçede ve hatalı veriyor (69,64 TL): okunmaz.

EPDK servisi bazı geceler yanıt vermiyor (24-26 Aralık 2026, 00:20 koşuları). Okunamayan
bölge EPDK'nın LPG sorgu sayfasından tamamlanır (`sayfadan_oku`); o da olmazsa
fiyatın yerine önceki yayındaki, kendi doğrulama zamanıyla taşınır (`eksikleri_tasi`).
"""
from __future__ import annotations

import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from typing import Any, Callable, Iterable, Mapping

import epdk_sayfa
import epdk_soap
import lpg_siteleri
from config import ISTANBUL_REGION_DISTRICTS
from epdk_bot import ARDISIK_HATA_SINIRI, AYKIRI_ORAN, BOLGE_KODLARI, ES_ZAMANLI, TSI
from freshness import FRESH_MAX_HOURS, STALE_MAX_HOURS, iso_utc, parse_timestamp
from http_utils import ErisimReddi, build_session
from il_adlari import IL_KODLARI
from normalization import normalize_city

UC_NOKTA = "https://lisansws.epdk.gov.tr/services/bildirimLPGTarife.bildirimLPGTarifeHttpSoap11Endpoint"
SORGU_NO = 54
URUN = "Otogaz"
# Dağıtıcı unvanı → Fullet marka adı.
UNVANLAR = {
    "SHELL & TURCAS PETROL ANONİM ŞİRKETİ": "Shell",
    "AYTEMİZ AKARYAKIT DAĞITIM ANONİM ŞİRKETİ": "Aytemiz",
    "LİKİTGAZ DAĞITIM VE ENDÜSTRİ ANONİM ŞİRKETİ": "TotalEnergies",  # Milangaz
}
# Petrol Ofisi'nin LPG'si kendi sitesinden istasyonlara yazılır, yayına ayrıca eklenmez. Tarifesi
# yalnızca o site okunamayınca sorulur (yedek_fiyat.po_lpgsini_surdur). 2 Ocak 2027 ölçümü: 82
# bölgenin 82'sinde sitedeki fiyatla birebir.
PETROL_OFISI = "Petrol Ofisi"
_OKUNAN_UNVANLAR = {**UNVANLAR, "PETROL OFİSİ ANONİM ŞİRKETİ": PETROL_OFISI}
# LPG yan veridir, fiyat yayınını bekletemez: bu süreden sonra yeni bölge sorulmaz.
SURE_SINIRI_SN = 240
# Servis bütün süreyi tüketse de yedeğe kalan pay. Sayfaya dağıtıcı başına en çok ~25 istek
# gider, istek ~1,3 sn sürer.
YEDEK_SURESI_SN = 150
# Sayfa bildirimleri listeler, geçerli olan en yenisidir. Fiyat ayda bir değişebiliyor (Aytemiz ve
# Likitgaz: 3 Kasım, 3 Aralık 2026); üç ayda bildirimi olmayan dağıtıcı alınmaz.
MAX_BILDIRIM_YASI = timedelta(days=92)
# Üç dağıtıcının okuması ~165 istek tutuyor ve yayın günde altı kez çıkıyor. Fiyat ayda bir
# değiştiğinden, kaynaklara ancak önceki yayının fiyatı bu kadar saat eskiyince gidilir.
OKUMA_ARALIGI = timedelta(hours=11)
# 2 Ocak 2027: üç markanın il medyanları %3 içinde. Aytemiz'in bayat LPG sayfası %31 aşağıdaydı.
MAX_MARKA_SAPMASI = 0.10
# Petrol Ofisi LPG'sini karşılaştıracak başka site yok. Dört dağıtıcının medyanı %3 içinde (2 Ocak
# 2027); gerçek değişimleri bir gün arayla gelebiliyor, bu yüzden fiyat durdurulmaz, uyarı açılır.
PO_LPG_MAX_SAPMA = 0.15
ZAMAN_ASIMI = (5, 15)
_OTURUM = build_session(total_retries=1)
# Shell 81, Aytemiz ve Likitgaz 82 bölgede tarife veriyor (28 Aralık 2026). Bunun altında okuma
# yarım kalmıştır ya da unvan değişmiştir: markanın yeni tarifesi alınmaz.
MIN_BOLGE = 70

ISTANBUL_YAKALARI = {"341": "ANADOLU", "342": "AVRUPA"}
_YAKA_KODLARI = {f"İSTANBUL ({yaka})": kod for kod, yaka in ISTANBUL_YAKALARI.items()}

Tarife = dict[tuple[str, str], float]  # (marka, bölge kodu) → TL/litre


def yaniti_coz(soap_metni: str) -> dict[str, float]:
    """Tanınan markaların otogaz fiyatı. Satır: c1 ürün, c2 dağıtıcı unvanı, c3 fiyat."""
    fiyatlar = {}
    for alan in epdk_soap.satirlar(soap_metni, "Row"):
        marka = _OKUNAN_UNVANLAR.get(alan.get("c2", ""))
        if marka is None or alan.get("c1") != URUN:
            continue
        try:
            fiyat = float(alan["c3"])
        except (KeyError, ValueError):
            continue
        if fiyat > 0:
            fiyatlar[marka] = round(fiyat, 2)
    return fiyatlar


def bolgeyi_sor(bolge_kodu: str, gun: date) -> dict[str, float]:
    return yaniti_coz(epdk_soap.sor(_OTURUM, UC_NOKTA, ZAMAN_ASIMI, SORGU_NO, f"{gun:%d/%m/%Y}", int(bolge_kodu)))


def sayfadan_oku(
    gun: date, sure_doldu: Callable[[], bool], markalar: Iterable[str] = tuple(UNVANLAR.values()),
    oku: Callable[..., list[dict[str, str]]] = epdk_sayfa.bildirimleri_oku,
) -> dict[str, dict[str, float]]:
    """EPDK'nın LPG sorgu sayfasından bölge kodu → {marka: fiyat}; her bölgede en yeni bildirim.

    Aynı gün iki fiyat varsa hangisinin sonra geldiği bilinmez, yüksek olan alınır (epdk_bot'taki gibi).
    """
    en_yeni: dict[tuple[str, str], tuple[str, float]] = {}
    unvanlar = [unvan for unvan, marka in _OKUNAN_UNVANLAR.items() if marka in markalar]
    for satir in oku(unvanlar, [URUN], gun - MAX_BILDIRIM_YASI, gun, sure_doldu, epdk_sayfa.LPG):
        kod = _YAKA_KODLARI.get(satir["Il"]) or IL_KODLARI.get(normalize_city(satir["Il"]))
        try:
            fiyat = round(float(satir["Fiyat"]), 2)
        except ValueError:
            continue
        if kod is None or fiyat <= 0 or satir["Tarih"] > gun.isoformat():
            continue
        anahtar = (kod, _OKUNAN_UNVANLAR[satir["FirmaMarkasi"]])
        en_yeni[anahtar] = max(en_yeni.get(anahtar, ("", 0.0)), (satir["Tarih"], fiyat))
    fiyatlar: dict[str, dict[str, float]] = {}
    for (kod, marka), (_, fiyat) in en_yeni.items():
        fiyatlar.setdefault(kod, {})[marka] = fiyat
    return fiyatlar


def tarifeyi_oku(
    siteler: Callable[[], dict[str, dict[str, float]]] = lpg_siteleri.oku,
    epdk: Callable[..., tuple[Tarife, list[str]]] | None = None,
) -> tuple[Tarife, list[str]]:
    """(tarife, sorunlu markalar): dağıtıcıların siteleri, okunamayan marka için EPDK."""
    yanitlar = siteler()
    kopuk = _oburlerinden_kopuk(yanitlar)
    for marka in kopuk:
        print(f"[WARN] LPG {marka}: sitesindeki fiyat öbür markalardan çok uzak, alınmadı.")
    tarife, eksik = _tarifeyi_kur(
        {kod: {m: f for m, f in fiyatlar.items() if m not in kopuk} for kod, fiyatlar in yanitlar.items()},
        UNVANLAR.values())
    if not eksik:
        return tarife, []
    epdk_tarifesi, sorunlu = (epdk or epdkden_oku)(markalar=eksik)
    return {**tarife, **epdk_tarifesi}, sorunlu


def _oburlerinden_kopuk(yanitlar: Mapping[str, Mapping[str, float]]) -> set[str]:
    """Medyanı markaların ortancasından MAX_MARKA_SAPMASI'ndan çok uzak markalar (bayat sayfa)."""
    markalar: dict[str, list[float]] = {}
    for fiyatlar in yanitlar.values():
        for marka, fiyat in fiyatlar.items():
            markalar.setdefault(marka, []).append(fiyat)
    if len(markalar) < 2:
        return set()
    medyanlar = {marka: statistics.median(fiyatlar) for marka, fiyatlar in markalar.items()}
    orta = statistics.median(medyanlar.values())
    return {marka for marka, medyan in medyanlar.items() if abs(medyan - orta) / orta > MAX_MARKA_SAPMASI}


def epdkden_oku(
    gun: date | None = None,
    sor: Callable[[str, date], dict[str, float]] = bolgeyi_sor,
    bolgeler: Iterable[str] = BOLGE_KODLARI,
    saat: Callable[[], float] = time.monotonic,
    yedek: Callable[..., dict[str, dict[str, float]]] = sayfadan_oku,
    markalar: Iterable[str] = tuple(UNVANLAR.values()),
) -> tuple[Tarife, list[str]]:
    """`markalar`ın EPDK tarifesi: (tarife, sorunlu markalar). Tek bölgenin hatası okumayı durdurmaz; ret, üst üste
    ARDISIK_HATA_SINIRI hata ve SURE_SINIRI_SN durdurur.

    Servisten okunamayan bölgelerin fiyatı `yedek`ten alınır.
    """
    gun = gun or datetime.now(TSI).date()
    bitis = saat() + SURE_SINIRI_SN
    ardisik_hata = 0  # iş parçacıkları paylaşır; birkaç istek fazladan gidebilir

    def dene(kod: str) -> tuple[str, dict[str, float] | None]:
        nonlocal ardisik_hata
        if saat() > bitis or ardisik_hata >= ARDISIK_HATA_SINIRI:
            return kod, None
        try:
            fiyatlar = sor(kod, gun)
        except Exception as exc:  # ağ, HTTP ya da bozuk XML: yalnızca bu bölge düşer
            ardisik_hata += ARDISIK_HATA_SINIRI if isinstance(exc, ErisimReddi) else 1
            print(f"[WARN] EPDK LPG bölge {kod} okunamadı: {exc}")
            return kod, None
        ardisik_hata = 0
        return kod, fiyatlar

    with ThreadPoolExecutor(ES_ZAMANLI) as havuz:
        yanitlar = dict(havuz.map(dene, bolgeler))
    okunamayan = [kod for kod, yanit in yanitlar.items() if yanit is None]
    if okunamayan:
        yedek_bitis = saat() + YEDEK_SURESI_SN
        sayfadaki = yedek(gun, lambda: saat() > yedek_bitis, markalar)
        yanitlar.update({kod: sayfadaki.get(kod, {}) for kod in okunamayan})
        print(f"[YEDEK] EPDK LPG: servisten okunamayan {len(okunamayan)} bölgenin "
              f"{sum(bool(yanitlar[kod]) for kod in okunamayan)} tanesi sorgu sayfasından alındı.")
    return _tarifeyi_kur(yanitlar, markalar)


def _tarifeyi_kur(
    yanitlar: Mapping[str, Mapping[str, float]], markalar: Iterable[str],
) -> tuple[Tarife, list[str]]:
    """Bölge yanıtlarını denetler: (tarife, sorunlu markalar).

    Markanın iller medyanından AYKIRI_ORAN'dan fazla sapan bölge atılır; MIN_BOLGE'den
    az bölgesi kalan markanın tarifesi hiç alınmaz ve marka sorunlu sayılır.
    İstanbul'un bir yakası eksikse ikisi de alınmaz (önceki yayından taşınır).
    """
    tarife: Tarife = {}
    sorunlu = []
    for marka in markalar:
        fiyatlar = {kod: yanit[marka] for kod, yanit in yanitlar.items() if marka in yanit}
        orta = statistics.median(fiyatlar.values()) if fiyatlar else 0.0
        saglam = {kod: f for kod, f in fiyatlar.items() if abs(f - orta) <= AYKIRI_ORAN * orta}
        if len(saglam) < MIN_BOLGE:
            print(f"[WARN] LPG {marka}: {len(saglam)} bölge (en az {MIN_BOLGE}); yeni tarife alınmadı.")
            sorunlu.append(marka)
            continue
        # İstanbul tek kayıttır: bir yakası eksikse öbürü bütün ilin fiyatı gibi görünürdü.
        if any(yaka not in saglam for yaka in ISTANBUL_YAKALARI):
            print(f"[WARN] LPG {marka}: İstanbul'un en az bir yakası eksik; İstanbul alınmadı.")
            saglam = {kod: f for kod, f in saglam.items() if kod not in ISTANBUL_YAKALARI}
        tarife.update({(marka, kod): f for kod, f in saglam.items()})
    return tarife, sorunlu


def _bolge_kodu(istasyon: Mapping[str, Any]) -> str | None:
    if istasyon.get("il") != "ISTANBUL":
        return IL_KODLARI.get(istasyon.get("il") or "")
    ilce = normalize_city(istasyon.get("ilce"))
    for kod, yaka in ISTANBUL_YAKALARI.items():
        if ilce in ISTANBUL_REGION_DISTRICTS[yaka]:
            return kod
    return None


def il_satirlari(
    tarife: Tarife,
    istasyonlar: Iterable[Mapping[str, Any]],
    simdi: datetime,
) -> list[dict[str, Any]]:
    """Tarifeyi `il_ozeti`'nin okuduğu fiyat satırlarına çevirir (yalnızca bellekte).

    Markanın istasyonu olmayan ilde satır çıkmaz; İstanbul'un iki yakası ayrı kalır.
    """
    satirlar = []
    for istasyon in istasyonlar:
        kod = _bolge_kodu(istasyon)
        fiyat = tarife.get((istasyon["marka"], kod)) if kod else None
        if fiyat is not None:
            satirlar.append({"istasyon_id": istasyon["id"], "yakit_tipi": "LPG", "fiyat": fiyat,
                             "price_status": "fresh", "son_dogrulama": iso_utc(simdi),
                             "degisim_izlenmez": True})
    return satirlar


def okuma_gerekli(onceki: Mapping[str, Mapping[str, list[dict[str, Any]]]], simdi: datetime) -> bool:
    """Önceki yayında bir markanın fiyatı hiç yoksa ya da OKUMA_ARALIGI'ndan eskiyse True."""
    zamanlar: dict[str, list[datetime | None]] = {}
    for yakitlar in onceki.values():
        for kayit in yakitlar.get("LPG", []):
            if kayit.get("degisim_izlenmez"):
                zamanlar.setdefault(kayit["marka"], []).append(parse_timestamp(kayit.get("son_dogrulama")))
    return any(marka not in zamanlar or None in zamanlar[marka] or simdi - min(zamanlar[marka]) >= OKUMA_ARALIGI
               for marka in UNVANLAR.values())


def eksikleri_tasi(
    iller: Mapping[str, dict[str, list[dict[str, Any]]]],
    onceki: Mapping[str, Mapping[str, list[dict[str, Any]]]],
    simdi: datetime,
) -> int:
    """Bu yayında LPG'si olmayan marka × ile önceki yayının kaydını ekler; eklenen sayısı döner.

    Yalnızca buradan gelen kayıtlar (`degisim_izlenmez`) taşınır; istasyona yazılan
    fiyatların tazeliğini veritabanı yönetir. Doğrulama zamanı değişmez, bu yüzden
    kayıt aynı eşiklerle önce bayatlar, sonra düşer.
    """
    tasinan = 0
    for il, yakitlar in iller.items():
        kayitlar = yakitlar.get("LPG", [])
        var = {kayit["marka"] for kayit in kayitlar}
        eklenen = []
        for kayit in onceki.get(il, {}).get("LPG", []):
            dogrulama = parse_timestamp(kayit.get("son_dogrulama"))
            if not kayit.get("degisim_izlenmez") or kayit["marka"] in var or dogrulama is None:
                continue
            yas = simdi - dogrulama
            if yas <= timedelta(hours=STALE_MAX_HOURS):
                durum = "fresh" if yas <= timedelta(hours=FRESH_MAX_HOURS) else "stale"
                eklenen.append({**kayit, "durum": durum})
        if eklenen:
            yakitlar["LPG"] = sorted(kayitlar + eklenen, key=lambda kayit: kayit["marka"])
            tasinan += len(eklenen)
    return tasinan


def po_lpgsini_denetle(
    iller: Mapping[str, Mapping[str, list[dict[str, Any]]]],
    alarm_ac: Callable[..., None],
    alarm_kapat: Callable[..., None],
) -> None:
    """Petrol Ofisi'nin LPG'si öbür dağıtıcıların EPDK tarifesinden kopuksa uyarı açar."""
    kayitlar = [k for yakitlar in iller.values() for k in yakitlar.get("LPG", []) if k["durum"] == "fresh"]
    po = [k["fiyat"] for k in kayitlar if k["marka"] == "Petrol Ofisi"]
    oburleri = [k["fiyat"] for k in kayitlar if k.get("degisim_izlenmez")]
    if not po or not oburleri:
        return  # karşılaştırılamadı: açık uyarı olduğu gibi kalır
    po_orta, obur_orta = statistics.median(po), statistics.median(oburleri)
    baslik = "Petrol Ofisi LPG fiyatı EPDK tarifelerinden kopuk"
    if abs(po_orta - obur_orta) <= PO_LPG_MAX_SAPMA * obur_orta:
        alarm_kapat(source="epdk_lpg", title=baslik)
        return
    alarm_ac(severity="warning", source="epdk_lpg", title=baslik,
             message=f"Petrol Ofisi LPG'si ortanca {po_orta:.2f} TL, öbür dağıtıcılar {obur_orta:.2f} TL. Otogaz zammı "
                     "ya da indirimi yoksa Petrol Ofisi sayfasında sütun değişmiş olabilir. Zam varsa öbür "
                     "dağıtıcılar geçince uyarı kendiliğinden kapanır.")


def alarmlari_guncelle(
    sorunlu: Iterable[str],
    iller: Mapping[str, Mapping[str, list[dict[str, Any]]]],
    alarm_ac: Callable[..., None],
    alarm_kapat: Callable[..., None],
) -> None:
    """Tarifesi okunan markanın alarmını kapatır; okunamayanınkini yayında taze fiyatı kalmayınca açar.

    Servisin birkaç saatlik gece kesintisi taşınan fiyatla atlatılır, haber verilecek bir şey yoktur.
    """
    taze = {kayit["marka"] for yakitlar in iller.values() for kayit in yakitlar.get("LPG", [])
            if kayit.get("degisim_izlenmez") and kayit["durum"] == "fresh"}
    for marka in UNVANLAR.values():
        baslik = f"{marka}: EPDK'dan LPG fiyatı gelmedi"
        if marka in sorunlu:
            if marka in taze:
                continue
            alarm_ac(severity="warning", source="epdk_lpg", title=baslik,
                     message=f"{marka} LPG'si yenilenemedi (en az {MIN_BOLGE} bölge gerekli). Son bilinen fiyat en çok "
                             f"{STALE_MAX_HOURS} saat gösterilir. Dağıtıcının sitesi de EPDK da okunamadı "
                             "(lpg_siteleri.py, epdk_lpg.UNVANLAR).")
        else:
            alarm_kapat(source="epdk_lpg", title=baslik)
