"""Shell ve Aytemiz'in il LPG (otogaz) fiyatı, EPDK'nın açık LPG tarife servisinden.

Yalnızca yayın verisinin il özetine girer (zam_tespiti.il_ozeti: uygulamanın
Fiyatlar ekranı ve il sayfaları), veritabanına yazılmaz: hangi istasyonun LPG
sattığı bilinmiyor, istasyona yazılsaydı satmayan istasyon da LPG'li görünürdü.

Servis (sorgu 54: gün gg/aa/yyyy, il kodu) o gün geçerli tarifeyi dağıtıcı
unvanıyla döndürür. Doğrulama: Petrol Ofisi'nin buradaki fiyatı kendi sitesiyle
aynıydı (25 Aralık 2026, Ankara 46,59); Shell'inki, kapanan kendi sitesiyle İzmir,
Antalya ve Van'da birebirdi (3 Eylül 2026). Opet, TotalEnergies ve Türkiye
Petrolleri'nin 82 bölgenin hiçbirinde kendi adına otogaz tarifesi yok.

Servis bazı geceler yanıt vermiyor (24-26 Aralık 2026, 00:20 koşuları). Okunamayan
fiyatın yerine önceki yayındaki, kendi doğrulama zamanıyla taşınır (`eksikleri_tasi`).
"""
from __future__ import annotations

import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from typing import Any, Callable, Iterable, Mapping
from xml.etree import ElementTree

from config import ISTANBUL_REGION_DISTRICTS
from epdk_bot import AYKIRI_ORAN, BOLGE_KODLARI, TSI
from freshness import FRESH_MAX_HOURS, STALE_MAX_HOURS, iso_utc, parse_timestamp
from http_utils import build_session
from il_adlari import IL_KODLARI
from normalization import normalize_city

UC_NOKTA = "https://lisansws.epdk.gov.tr/services/bildirimLPGTarife.bildirimLPGTarifeHttpSoap11Endpoint"
SORGU_NO = 54
URUN = "Otogaz"
# Dağıtıcı unvanı → Fullet marka adı. Güzel Enerji (TotalEnergies) bir bölgede
# tarife veriyor; tek bölge marka fiyatı sayılmaz, alınmaz.
UNVANLAR = {
    "SHELL & TURCAS PETROL ANONİM ŞİRKETİ": "Shell",
    "AYTEMİZ AKARYAKIT DAĞITIM ANONİM ŞİRKETİ": "Aytemiz",
}
# Kamu servisine aynı anda en çok bu kadar istek. İstek ~5 sn sürüyor; 5 istekle yanıt
# yavaşlamadı, 82 bölge ~90 sn (25 Aralık 2026 ölçümü).
ES_ZAMANLI = 5
# LPG yan veridir, fiyat yayınını bekletemez: bu süreden sonra yeni bölge sorulmaz.
SURE_SINIRI_SN = 240
ZAMAN_ASIMI = (5, 15)
_OTURUM = build_session(total_retries=1)
# Shell 81, Aytemiz 82 bölgede tarife veriyor (25 Aralık 2026). Bunun altında okuma
# yarım kalmıştır ya da unvan değişmiştir: markanın yeni tarifesi alınmaz, alarm açılır.
MIN_BOLGE = 70

Tarife = dict[tuple[str, str], float]  # (marka, bölge kodu) → TL/litre


def istek_govdesi(bolge_kodu: str, gun: date) -> str:
    return (
        '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" '
        'xmlns:gen="http://genel.service.ws.epvys.g222.tubitak.gov.tr/">'
        "<soapenv:Header/><soapenv:Body><gen:genelSorgu>"
        f"<sorguNo>{SORGU_NO}</sorguNo><parametreler>{gun:%d/%m/%Y}</parametreler>"
        f"<parametreler>{int(bolge_kodu)}</parametreler>"
        "</gen:genelSorgu></soapenv:Body></soapenv:Envelope>"
    )


def yaniti_coz(soap_metni: str) -> dict[str, float]:
    """Tanınan markaların otogaz fiyatı. Satır: c1 ürün, c2 dağıtıcı unvanı, c3 fiyat."""
    zarf = ElementTree.fromstring(soap_metni)
    donus = next((e for e in zarf.iter() if e.tag.rsplit("}", 1)[-1] == "return"), None)
    if donus is None or not (donus.text or "").strip():
        return {}
    fiyatlar = {}
    for satir in ElementTree.fromstring(donus.text.strip()).iter("Row"):
        alan = {c.tag: (c.text or "").strip() for c in satir}
        marka = UNVANLAR.get(alan.get("c2", ""))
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
    yanit = _OTURUM.post(
        UC_NOKTA,
        data=istek_govdesi(bolge_kodu, gun).encode("utf-8"),
        headers={"Content-Type": "text/xml; charset=utf-8", "SOAPAction": "genelSorgu"},
        timeout=ZAMAN_ASIMI,
    )
    yanit.raise_for_status()
    return yaniti_coz(yanit.text)


def tarifeyi_oku(
    gun: date | None = None,
    sor: Callable[[str, date], dict[str, float]] = bolgeyi_sor,
    bolgeler: Iterable[str] = BOLGE_KODLARI,
    saat: Callable[[], float] = time.monotonic,
) -> tuple[Tarife, list[str]]:
    """(tarife, sorunlu markalar). Bölge hatası okumayı durdurmaz, SURE_SINIRI_SN durdurur.

    Markanın iller medyanından AYKIRI_ORAN'dan fazla sapan bölge atılır; MIN_BOLGE'den
    az bölgesi kalan markanın tarifesi hiç alınmaz ve marka sorunlu sayılır.
    """
    gun = gun or datetime.now(TSI).date()
    bitis = saat() + SURE_SINIRI_SN

    def dene(kod: str) -> tuple[str, dict[str, float]]:
        if saat() > bitis:
            return kod, {}
        try:
            return kod, sor(kod, gun)
        except Exception as exc:  # ağ, HTTP ya da bozuk XML: yalnızca bu bölge düşer
            print(f"[WARN] EPDK LPG bölge {kod} okunamadı: {exc}")
            return kod, {}

    with ThreadPoolExecutor(ES_ZAMANLI) as havuz:
        yanitlar = list(havuz.map(dene, bolgeler))
    tarife: Tarife = {}
    sorunlu = []
    for marka in UNVANLAR.values():
        fiyatlar = {kod: yanit[marka] for kod, yanit in yanitlar if marka in yanit}
        orta = statistics.median(fiyatlar.values()) if fiyatlar else 0.0
        saglam = {kod: f for kod, f in fiyatlar.items() if abs(f - orta) <= AYKIRI_ORAN * orta}
        if len(saglam) < MIN_BOLGE:
            print(f"[WARN] EPDK LPG {marka}: {len(saglam)} bölge (en az {MIN_BOLGE}); yeni tarife alınmadı.")
            sorunlu.append(marka)
            continue
        tarife.update({(marka, kod): f for kod, f in saglam.items()})
    return tarife, sorunlu


def _bolge_kodu(istasyon: Mapping[str, Any]) -> str | None:
    if istasyon.get("il") != "ISTANBUL":
        return IL_KODLARI.get(istasyon.get("il") or "")
    ilce = normalize_city(istasyon.get("ilce"))
    for kod, yaka in (("341", "ANADOLU"), ("342", "AVRUPA")):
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


def alarmlari_guncelle(sorunlu: Iterable[str], alarm_ac: Callable[..., None],
                       alarm_kapat: Callable[..., None]) -> None:
    for marka in UNVANLAR.values():
        baslik = f"{marka}: EPDK'dan LPG fiyatı gelmedi"
        if marka in sorunlu:
            alarm_ac(severity="warning", source="epdk_lpg", title=baslik,
                     message=f"{marka} LPG'si yenilenemedi (en az {MIN_BOLGE} bölge gerekli). Son bilinen fiyat en çok "
                             f"{STALE_MAX_HOURS} saat gösterilir. Servis yanıt vermiyor ya da dağıtıcı unvanı "
                             "değişmiş olabilir (epdk_lpg.UNVANLAR).")
        else:
            alarm_kapat(source="epdk_lpg", title=baslik)
