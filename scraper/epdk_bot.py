"""Shell il fiyatları, EPDK'nın açık web servisinden (B9).

Shell'in kendi fiyat sayfası (turkiyeshell.com/pompatest) 9 Eylül 2026'da
kapandı. EPDK, dağıtıcıların bildirdiği akaryakıt fiyatlarını il il ve marka
marka, makinece okunur bir SOAP servisiyle yayımlıyor ("İllere Göre Akaryakıt
Bayi Fiyatlarına İlişkin XML Web Servisi", sorgu 72). Bir il sorulunca o ildeki
her markanın her yakıt için son bildirimi döner.

Neden güvenilir (20 Aralık 2026 ölçümü): aynı servisin PO, TotalEnergies,
Opet ve Aytemiz değerleri, bu markaların kendi sitelerinden çektiğimiz canlı
fiyatlarla 8 ilde ve iki yakıtta 0–4 kuruş içinde aynı. Servis, markanın
kendi beyanıdır.

Sınırlar:
- Fiyat il düzeyindedir; İstanbul iki yakadır (341 Anadolu, 342 Avrupa).
- Artık fiyat bildirmeyen markaların eski satırları da döner (BP'nin son
  bildirimi 26 Şubat 2025). Bu yüzden MAX_BILDIRIM_YASI'ndan eski satır alınmaz.
- LPG bu serviste yok (ayrı servis: sorgu 54, dağıtıcı unvanıyla). Hangi Shell
  istasyonunun LPG sattığı envanterde bilinmediği için LPG henüz yazılmaz; il
  fiyatı bütün istasyonlara yayılırsa LPG satmayan istasyon LPG'li görünür.
"""
from __future__ import annotations

import sys
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Iterable
from xml.etree import ElementTree

from http_utils import HTTP

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass

UC_NOKTA = (
    "https://lisansws.epdk.gov.tr/services/bildirimPetrolAkaryakitFiyatlari"
    ".bildirimPetrolAkaryakitFiyatlariHttpSoap11Endpoint"
)
SORGU_NO = 72

# config.OFFICIAL_REGIONAL_SOURCES içinde olmalı. Yayındaki uygulama (1.0.7)
# kaynak etiketini bu metinden çıkarır: "shell" geçtiği için "Shell resmi fiyat
# listesi" yazar; bu, Shell'in EPDK'ya bildirdiği resmî fiyattır.
KAYNAK = "epdk.gov.tr/bildirim/shell"

# EPDK'daki marka adı → Fullet marka adı.
MARKALAR = {"SHELL": "Shell"}

# EPDK yakıt adı → Fullet yakıt adı. Etanollü, E10 ve "(Diğer)" türleri
# pompadaki standart ürün değildir, alınmaz.
YAKITLAR = {
    "Kurşunsuz Benzin 95 Oktan": "Kursunsuz 95",
    "Motorin": "Motorin",
}

# Plaka kodları; İstanbul'un yerine iki yakası (EPDK belgesi: 341 Anadolu,
# 342 Avrupa). Toplam 82 bölge.
BOLGE_KODLARI = tuple(
    [f"{kod:02d}" for kod in range(1, 82) if kod != 34] + ["341", "342"]
)

# Bir dağıtıcı fiyatı her değiştiğinde bildirir. Aralık 2026'da Shell İstanbul
# Avrupa için 20 günde 9 bildirim yaptı, en uzun ara 5 gündü. Üç haftadır
# bildirim yoksa fiyat güncel sayılmaz (marka bırakmış ya da servis bozulmuş
# olabilir); o il yazılmaz ve fiyatı tazelik kuralıyla bayatlar.
MAX_BILDIRIM_YASI = timedelta(days=21)

# Servis yanıtı bir il için ~3 sn sürüyor. Aradaki kısa bekleme, 82 isteği
# kamu servisine art arda yığmamak için.
ISTEK_ARASI_SN = 0.5
ZAMAN_ASIMI = (5, 30)

# Üst üste bu kadar bölge okunamazsa servis erişilemez sayılır ve kalan bölgeler
# sorulmaz. Ulaşılamayan bir servise bölge başına ~30 sn (bağlantı zaman aşımı +
# oturumun yeniden denemeleri) harcamak, 82 bölge ve botun ikinci denemesiyle
# her koşuya ~40 dk boş bekleme eklerdi. Tek tük bölge hatası sınıra ulaşmaz.
ARDISIK_HATA_SINIRI = 5


@dataclass(frozen=True)
class Bildirim:
    il: str
    marka: str
    yakit: str
    fiyat: float
    tarih: date


def istek_govdesi(bolge_kodu: str) -> str:
    return (
        '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" '
        'xmlns:gen="http://genel.service.ws.epvys.g222.tubitak.gov.tr/">'
        "<soapenv:Header/><soapenv:Body><gen:genelSorgu>"
        f"<sorguNo>{SORGU_NO}</sorguNo><parametreler>{bolge_kodu}</parametreler>"
        "</gen:genelSorgu></soapenv:Body></soapenv:Envelope>"
    )


def yaniti_coz(soap_metni: str) -> list[Bildirim]:
    """SOAP yanıtındaki bildirimlerden tanınan marka ve yakıtları döndürür.

    Sonuç XML'i `<return>` öğesinin içinde metin olarak gelir (kaçışlı ya da
    CDATA); XML ayrıştırıcısı ikisini de aynı metne çevirir. Fiyatı ya da
    tarihi okunamayan satır atlanır.
    """
    zarf = ElementTree.fromstring(soap_metni)
    donus = next((e for e in zarf.iter() if e.tag.rsplit("}", 1)[-1] == "return"), None)
    if donus is None or not (donus.text or "").strip():
        return []
    bildirimler = []
    for satir in ElementTree.fromstring(donus.text.strip()):
        alan = {c.tag: (c.text or "").strip() for c in satir}
        marka = MARKALAR.get(alan.get("FirmaMarkasi", ""))
        yakit = YAKITLAR.get(alan.get("YakitTipi", ""))
        if marka is None or yakit is None:
            continue
        try:
            fiyat = float(alan["Fiyat"])
            tarih = date.fromisoformat(alan["Tarih"][:10])
        except (KeyError, ValueError):
            continue
        if fiyat > 0:
            bildirimler.append(Bildirim(alan.get("Il", ""), marka, yakit, fiyat, tarih))
    return bildirimler


def il_kayitlari(bildirimler: Iterable[Bildirim], bugun: date) -> list[dict[str, Any]]:
    """Bildirimleri marka × il başına tek bir fiyat kaydına çevirir.

    Aynı marka, il ve yakıt için birden çok bildirim varsa en yenisi alınır.
    MAX_BILDIRIM_YASI'ndan eski bildirim atlanır.
    """
    en_yeni: dict[tuple[str, str, str], Bildirim] = {}
    for b in bildirimler:
        if bugun - b.tarih > MAX_BILDIRIM_YASI:
            continue
        anahtar = (b.marka, b.il, b.yakit)
        if anahtar not in en_yeni or b.tarih > en_yeni[anahtar].tarih:
            en_yeni[anahtar] = b
    kayitlar: dict[tuple[str, str], dict[str, Any]] = {}
    for (marka, il, yakit), b in sorted(en_yeni.items()):
        kayit = kayitlar.setdefault((marka, il), {
            "marka": marka,
            "il": il,
            "ilce": "",
            "fiyatlar": {},
            "veri_kaynagi": KAYNAK,
        })
        kayit["fiyatlar"][yakit] = b.fiyat
    return list(kayitlar.values())


def bolgeyi_sor(bolge_kodu: str, oturum=HTTP) -> list[Bildirim]:
    yanit = oturum.post(
        UC_NOKTA,
        data=istek_govdesi(bolge_kodu).encode("utf-8"),
        headers={"Content-Type": "text/xml; charset=utf-8", "SOAPAction": "genelSorgu"},
        timeout=ZAMAN_ASIMI,
    )
    yanit.raise_for_status()
    return yaniti_coz(yanit.text)


def kazi(
    bolgeler: Iterable[str] = BOLGE_KODLARI,
    sor: Callable[[str], list[Bildirim]] = bolgeyi_sor,
    bekle: Callable[[float], None] = time.sleep,
    bugun: date | None = None,
) -> tuple[list[dict[str, Any]], int, int]:
    """Bütün bölgeleri sorar; (kayıtlar, yanıt veren bölge, toplam bölge) döndürür.

    Bir bölgenin hatası koşuyu durdurmaz: o ilin fiyatı bu koşuda tazelenmez,
    kapsam satırında ve DEGRADED uyarısında görünür. ARDISIK_HATA_SINIRI kadar
    bölge üst üste düşerse kalanlar sorulmaz.
    """
    bolgeler = list(bolgeler)
    bugun = bugun or datetime.now(timezone.utc).date()
    bildirimler: list[Bildirim] = []
    basarili = 0
    ardisik_hata = 0
    for sira, kod in enumerate(bolgeler):
        if sira:
            bekle(ISTEK_ARASI_SN)
        try:
            bildirimler.extend(sor(kod))
            basarili += 1
            ardisik_hata = 0
        except Exception as exc:  # ağ, HTTP ya da bozuk XML: yalnızca bu bölge düşer
            print(f"[WARN] EPDK bölge {kod} okunamadı: {exc}")
            ardisik_hata += 1
            if ardisik_hata >= ARDISIK_HATA_SINIRI:
                print(
                    f"[FAIL] EPDK: {ardisik_hata} bölge üst üste okunamadı, servis "
                    f"erişilemez sayıldı; kalan {len(bolgeler) - sira - 1} bölge sorulmadı."
                )
                break
    return il_kayitlari(bildirimler, bugun), basarili, len(bolgeler)


if __name__ == "__main__":
    from db_utils import finish_bot_run, save_to_supabase

    baslangic = datetime.now()
    print(f"[{baslangic:%H:%M:%S}] EPDK bot started ({len(BOLGE_KODLARI)} bölge).")
    kayitlar, basarili, toplam = kazi()
    print(f"[INFO] EPDK: {basarili}/{toplam} bölge yanıt verdi, {len(kayitlar)} marka × il kaydı.")
    ozet = save_to_supabase(kayitlar, default_brand="Shell")
    print(f"[OK] EPDK finished in {(datetime.now() - baslangic).total_seconds():.1f}s.")
    raise SystemExit(finish_bot_run(
        "epdk_bot.py", scraped=len(kayitlar), summary=ozet,
        targets_ok=basarili, targets_total=toplam,
    ))
