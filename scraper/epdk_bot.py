"""Shell ve Opet il fiyatları, EPDK'nın açık web servisinden (B9).

Shell'in kendi fiyat sayfası (turkiyeshell.com/pompatest) 9 Eylül 2026'da
kapandı. Opet'in fiyat API'si 24 Aralık 2026'da GitHub sunucularını reddetmeye
başladı (403). Red dolanılmaz; iki markanın fiyatı da resmî beyandan alınır.

EPDK, dağıtıcıların bildirdiği akaryakıt fiyatlarını il il ve marka marka,
makinece okunur bir SOAP servisiyle yayımlıyor ("İllere Göre Akaryakıt Bayi
Fiyatlarına İlişkin XML Web Servisi", sorgu 72). Bir il sorulunca o ildeki her
markanın her yakıt için son bildirimi döner.

Neden güvenilir: servis, markanın kendi beyanıdır. 20 Aralık 2026'da PO,
TotalEnergies ve Aytemiz değerleri markaların kendi sitelerindeki fiyatlarla 8
ilde 0–4 kuruş içinde aynıydı. 25 Aralık'ta Opet 82 bölgenin tamamında ölçüldü:
164 değerin 158'i 0–5 kuruş içinde, en büyük fark 26 kuruş (Muğla benzin;
döküm BACKEND_RUNBOOK §10.3).

Servis okunamayan bölge bırakırsa Shell ve Opet'in bildirimleri EPDK'nın herkese açık
sorgu sayfasından tamamlanır (epdk_sayfa.py); servis dönünce yine servisten okunur.

Sınırlar:
- Fiyat il düzeyindedir; İstanbul iki yakadır (341 Anadolu, 342 Avrupa).
- Artık fiyat bildirmeyen markaların eski satırları da döner (BP'nin son
  bildirimi 26 Şubat 2025). Bu yüzden MAX_BILDIRIM_YASI'ndan eski satır alınmaz.
- LPG bu serviste yok (ayrı servis: sorgu 54, dağıtıcı unvanıyla). Hangi Shell ya
  da Opet istasyonunun LPG sattığı envanterde bilinmediği için LPG henüz yazılmaz; il
  fiyatı bütün istasyonlara yayılırsa LPG satmayan istasyon LPG'li görünür.
"""
from __future__ import annotations

import json
import os
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

import epdk_sayfa
import epdk_soap
from http_utils import HTTP, ErisimReddi

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass

UC_NOKTA = (
    "https://lisansws.epdk.gov.tr/services/bildirimPetrolAkaryakitFiyatlari"
    ".bildirimPetrolAkaryakitFiyatlariHttpSoap11Endpoint"
)
SORGU_NO = 72
SATIR_ETIKETI = "PetrolPiyasasiIllereGoreAkaryakitFiyatlari"

# EPDK'daki marka adı → Fullet marka adı.
MARKALAR = {"SHELL": "Shell", "OPET": "Opet"}

# Hepsi config.OFFICIAL_REGIONAL_SOURCES içinde olmalı. Yayındaki uygulama (1.0.7)
# kaynak etiketini bu metinden çıkarır: "opet" geçtiği için "Opet resmi fiyat
# listesi" yazar; bu, markanın EPDK'ya bildirdiği resmî fiyattır.
KAYNAKLAR = {
    "Shell": "epdk.gov.tr/bildirim/shell",
    "Opet": "epdk.gov.tr/bildirim/opet",
}

# Fiyatı kendi sitesinden okunan markalar. Servisin yanıtında bu markalar da vardır;
# YEDEK_DOSYASI_DEGISKENI'ndeki dosyaya yazılır, markanın kendi botu düşerse
# yedek_fiyat.py kullanır. Servis kapalıyken sorgu sayfasına yalnızca botu düşen marka
# sorulur (yedek_fiyat.sayfadan_tamamla). "T", Türkiye Petrolleri'dir: 25 Aralık 2026'da 29 bölgenin
# hepsinde tppd.com.tr fiyatlarıyla kuruşu kuruşuna aynıydı.
YEDEK_MARKALAR = {
    "PO": "Petrol Ofisi",
    "TOTALENERGİES": "TotalEnergies",
    "AYTEMİZ": "Aytemiz",
    "T": "Türkiye Petrolleri",
}
# Metinler 1.0.7'nin kaynak etiketiyle uyumludur (yukarıdaki not).
YEDEK_KAYNAKLAR = {
    "Petrol Ofisi": "epdk.gov.tr/bildirim/petrolofisi",
    "TotalEnergies": "epdk.gov.tr/bildirim/totalenergies",
    "Aytemiz": "epdk.gov.tr/bildirim/aytemiz",
    "Türkiye Petrolleri": "epdk.gov.tr/bildirim/tppd",
}
YEDEK_DOSYASI_DEGISKENI = "FULLET_EPDK_YEDEK"

SERVIS_ALARMI = "EPDK servisi kapalı, fiyatlar yedekten geliyor"
KESINTI_ALARMI = "EPDK'nın iki yolu da kapalı, Shell ve Opet yenilenemiyor"

# EPDK yakıt adı → Fullet yakıt adı. Etanollü, E10 ve "(Diğer)" türleri
# pompadaki standart ürün değildir, alınmaz.
YAKITLAR = {
    "Kurşunsuz Benzin 95 Oktan": "Kursunsuz 95",
    "Motorin": "Motorin",
}

# Plaka kodları; İstanbul'un yerine iki yakası (EPDK belgesi: 341 Anadolu,
# 342 Avrupa). Toplam 82 bölge. İstanbul önce sorulur: Shell'in en büyük bölgesi
# (1.326 istasyonun 190'ı, Aralık 2026); süre bütçesi dolarsa kesilen, sondaki
# küçük iller olur.
BOLGE_KODLARI = tuple(
    ["341", "342"] + [f"{kod:02d}" for kod in range(1, 82) if kod != 34]
)

# Bir dağıtıcı fiyatı her değiştiğinde bildirir. Aralık 2026'da Shell İstanbul
# Avrupa için 20 günde 9 bildirim yaptı, en uzun ara 5 gündü. Üç haftadır
# bildirim yoksa fiyat güncel sayılmaz (marka bırakmış ya da servis bozulmuş
# olabilir). Yakıtlardan biri bile eskiyse o il bu koşuda hiç yazılmaz
# (tam_kayitlar). Aralık 2026'da bir markanın bütün yakıtları hep aynı tarihle
# geliyordu.
MAX_BILDIRIM_YASI = timedelta(days=21)

# Servis yanıtı bir il için ~5 sn sürüyor. EPDK 24-27 Aralık 2026 gecelerinin dördünde de
# en geç 00:25:30 (TSİ) sularında kesildi; bölgeler tek tek sorulurken 00:20 koşusu son
# 7-11 bölgeyi okuyamıyordu. Kamu servisine aynı anda en çok bu kadar istek gider (LPG
# okuması da kullanır); 82 bölge yerelde tek tek 273 sn, beşerli 92 sn sürdü ve yanıtlar
# yavaşlamadı. Gruplar arasındaki kısa bekleme istekleri art arda yığmamak için.
ES_ZAMANLI = 5
ISTEK_ARASI_SN = 0.5
ZAMAN_ASIMI = (5, 30)

# Bildirim tarihleri Türkiye günüdür; fiyatlar gece yarısı (TSİ) değişir ve
# 21:20 UTC koşusu TSİ'de ertesi gündür. Türkiye 2016'dan beri sürekli UTC+3.
TSI = timezone(timedelta(hours=3))

# Bir ilin fiyatı markanın iller arası medyanından bu orandan fazla saparsa o il
# bu koşuda yazılmaz: veri giriş hatasıdır (ondalık kayması: 7,68 ya da 768).
# Yazma yolunun 0 < fiyat < 300 kontrolü bunu yakalamaz. 20 Aralık 2026'da iller
# arası en büyük sapma benzinde %2,6, motorinde %2,3'tü.
AYKIRI_ORAN = 0.10

# Üst üste bu kadar bölge (iki grup) okunamazsa servis erişilemez sayılır ve kalan
# bölgeler sorulmaz; tek grubu düşüren kısa kesinti koşuyu bitirmez. Ulaşılamayan
# servise bölge başına ~30 sn (bağlantı zaman aşımı + oturumun yeniden denemeleri)
# harcanır; sınır olmasa bot her denemede süre bütçesini boşa harcardı. Tek tük bölge hatası sınıra ulaşmaz.
ARDISIK_HATA_SINIRI = 2 * ES_ZAMANLI

# Yavaş ama ayakta bir serviste kalan bölgeler bu süre dolunca sorulmaz ve elde
# olan yazılır; eksik bölgeler kapsamda görünür. run_all_bots botu 1100 sn'de
# öldürür ve yazma en sonda olduğu için o durumda hiçbir şey yazılmazdı. Pay:
# bütçe dolmadan hemen önce başlayan bölge, asılı bir serviste 4 deneme × 30 sn
# okuma + 0/3/6 sn bekleme ≈ 129 sn sürebilir; yazma marka başına ~110 sn (PO ve
# Aytemiz'in tam koşuları en çok 114 sn) ve fiyatı reddedilen marka teyit için
# 90 sn bekler (sanity_gate). 540 + 129 + 2 × (114 + 90) = 1077 sn: pay dar, ama
# bütün en kötü durumların aynı koşuya denk gelmesi içindir. 82 bölge yerelde 273 sn
# (20 Aralık 2026), GitHub sunucusundan 300 sn sürdü (21 Aralık 2026): bütçe
# olağan sürenin ~1,8 katı. Bunlar bölgeler tek tek sorulurkenki ölçümlerdir; gruplarla
# süre kısalır, pay büyür.
SURE_BUTCESI_SN = 540


@dataclass(frozen=True)
class Bildirim:
    il: str
    marka: str
    yakit: str
    fiyat: float
    tarih: date


def yaniti_coz(soap_metni: str) -> list[Bildirim]:
    return satirlari_coz(epdk_soap.satirlar(soap_metni, SATIR_ETIKETI))


def satirlari_coz(satirlar: Iterable[dict[str, str]]) -> list[Bildirim]:
    """Servisin ya da sorgu sayfasının satırlarından tanınan marka ve yakıtlar.

    Fiyatı ya da tarihi okunamayan satır atlanır.
    """
    bildirimler = []
    for alan in satirlar:
        firma = alan.get("FirmaMarkasi", "")
        marka = MARKALAR.get(firma) or YEDEK_MARKALAR.get(firma)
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
    Tarih yalnızca gündür: aynı gün iki farklı fiyat bildirilmişse hangisinin
    sonra geldiği bilinmez. O durumda yüksek olan alınır (marka yanlışlıkla en
    ucuz görünmesin) ve uyarı basılır. MAX_BILDIRIM_YASI'ndan eski ve `bugun`den
    (Türkiye günü) yeni bildirim atlanır: ileri tarihli fiyat henüz pompada değildir.
    """
    en_yeni: dict[tuple[str, str, str], Bildirim] = {}
    cakisan: set[tuple[str, str, str]] = set()
    for b in bildirimler:
        if b.tarih > bugun or bugun - b.tarih > MAX_BILDIRIM_YASI:
            continue
        anahtar = (b.marka, b.il, b.yakit)
        onceki = en_yeni.get(anahtar)
        if onceki is None or b.tarih > onceki.tarih:
            en_yeni[anahtar] = b
            cakisan.discard(anahtar)
        elif b.tarih == onceki.tarih and b.fiyat != onceki.fiyat:
            cakisan.add(anahtar)
            if b.fiyat > onceki.fiyat:
                en_yeni[anahtar] = b
    for marka, il, yakit in sorted(cakisan):
        b = en_yeni[(marka, il, yakit)]
        print(f"[WARN] EPDK {marka} {il} {yakit}: {b.tarih} için birden çok fiyat; "
              f"yüksek olan ({b.fiyat}) alındı.")
    kayitlar: dict[tuple[str, str], dict[str, Any]] = {}
    for (marka, il, yakit), b in sorted(en_yeni.items()):
        kayit = kayitlar.setdefault((marka, il), {
            "marka": marka,
            "il": il,
            "ilce": "",
            "fiyatlar": {},
            "tarihler": {},
            "veri_kaynagi": KAYNAKLAR.get(marka) or YEDEK_KAYNAKLAR[marka],
        })
        kayit["fiyatlar"][yakit] = b.fiyat
        kayit["tarihler"][yakit] = b.tarih.isoformat()
    return list(kayitlar.values())


def aykirilari_ayikla(kayitlar: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Markanın iller arası medyanından AYKIRI_ORAN'dan fazla sapan fiyatı atar.

    Atılan fiyat uyarıyla basılır; fiyatı kalmayan il kaydı düşer ve kapsamda
    eksik görünür.
    """
    degerler: dict[tuple[str, str], list[float]] = {}
    for kayit in kayitlar:
        for yakit, fiyat in kayit["fiyatlar"].items():
            degerler.setdefault((kayit["marka"], yakit), []).append(fiyat)
    medyan = {anahtar: statistics.median(liste) for anahtar, liste in degerler.items()}
    temiz = []
    for kayit in kayitlar:
        fiyatlar = {}
        for yakit, fiyat in kayit["fiyatlar"].items():
            orta = medyan[(kayit["marka"], yakit)]
            if abs(fiyat - orta) > AYKIRI_ORAN * orta:
                print(f"[WARN] EPDK {kayit['marka']} {kayit['il']} {yakit}: {fiyat} TL, iller "
                      f"medyanı {orta:.2f} TL; aykırı, alınmadı.")
            else:
                fiyatlar[yakit] = fiyat
        if fiyatlar:
            temiz.append({**kayit, "fiyatlar": fiyatlar})
    return temiz


def tam_kayitlar(kayitlar: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Yakıtlarından biri eksik il kaydını bu koşuda bütünüyle atar.

    Yakıt eski bildirim ya da aykırı fiyat yüzünden düşmüş olabilir. Kalan yakıt
    yazılsaydı yazma yolu eksik yakıtı markanın o ildeki bütün istasyonlarında hemen
    unknown'a çekerdi (İstanbul Avrupa'da 111 Shell istasyonu): önceki doğru fiyat
    gizlenir, kapsam ise tam görünürdü. Atılan il kapsamda eksik görünür ve uyarı
    alarmı açar; önceki fiyatları tazelik kuralıyla bayatlar.
    """
    beklenen = set(YAKITLAR.values())
    tam = []
    for kayit in kayitlar:
        eksik = sorted(beklenen - set(kayit["fiyatlar"]))
        if eksik:
            print(f"[WARN] EPDK {kayit['marka']} {kayit['il']}: güncel {', '.join(eksik)} yok; "
                  "il bu koşuda alınmadı.")
        else:
            tam.append(kayit)
    return tam


def bolgeyi_sor(bolge_kodu: str, oturum=HTTP) -> list[Bildirim]:
    return yaniti_coz(epdk_soap.sor(oturum, UC_NOKTA, ZAMAN_ASIMI, SORGU_NO, bolge_kodu))


def sayfadan_oku(bugun: date, sure_doldu: Callable[[], bool],
                 markalar: Iterable[str] = tuple(MARKALAR)) -> list[Bildirim]:
    """`markalar`ın (EPDK adıyla) sorgu sayfasındaki bildirimleri.

    Öntanımlı olarak yalnızca başka kaynağı olmayan Shell ve Opet sorulur.
    """
    return satirlari_coz(epdk_sayfa.bildirimleri_oku(
        markalar, YAKITLAR, bugun - MAX_BILDIRIM_YASI, bugun, sure_doldu))


def kayitlari_kur(bildirimler: Iterable[Bildirim], bugun: date) -> list[dict[str, Any]]:
    """Yazılabilir il kayıtları: en yeni bildirim, aykırı fiyat ve eksik yakıt ayıklanmış."""
    return tam_kayitlar(aykirilari_ayikla(il_kayitlari(bildirimler, bugun)))


def kazi(
    bolgeler: Iterable[str] = BOLGE_KODLARI,
    sor: Callable[[str], list[Bildirim]] = bolgeyi_sor,
    bekle: Callable[[float], None] = time.sleep,
    bugun: date | None = None,
    saat: Callable[[], float] = time.monotonic,
    es_zamanli: int = ES_ZAMANLI,
    yedek: Callable[[date, Callable[[], bool]], list[Bildirim]] = lambda bugun, sure_doldu: [],
) -> tuple[list[dict[str, Any]], int, int]:
    """Bütün bölgeleri `es_zamanli` büyüklükte gruplarla sorar.

    Döner: (kayıtlar, yanıt veren bölge, toplam bölge).

    Bir bölgenin hatası koşuyu durdurmaz: düşen bölgeler sonda bir kez daha sorulur,
    yine okunamazsa o ilin fiyatı bu koşuda tazelenmez.
    Güncel fiyatı çıkmayan bölgeler marka marka uyarıyla listelenir ve kapsamda eksik
    görünür. Servis isteği reddederse, ARDISIK_HATA_SINIRI kadar bölge üst üste düşerse ya da
    SURE_BUTCESI_SN dolarsa kalan gruplar sorulmaz. Sonunda okunamayan bölge kaldıysa
    `yedek` kaynağın bildirimleri eklenir; aynı bütçeyi kullanır ve yanıt veren bölge
    sayısını değiştirmez (o sayı servisin durumudur).
    """
    bolgeler = list(bolgeler)
    bugun = bugun or datetime.now(TSI).date()
    baslangic = saat()
    bildirimler: list[Bildirim] = []
    bolge_illeri: dict[str, set[str]] = {}
    reddedilen: list[str] = []

    def dene(kod: str) -> list[Bildirim] | None:
        try:
            return sor(kod)
        except ErisimReddi as exc:
            reddedilen.append(kod)
            print(f"[WARN] EPDK servisi bölge {kod} isteğini reddetti: {exc}")
            return None
        except Exception as exc:  # ağ, HTTP ya da bozuk XML: yalnızca bu bölge düşer
            print(f"[WARN] EPDK bölge {kod} okunamadı: {exc}")
            return None

    def gruplari_sor(havuz: ThreadPoolExecutor, kodlar: list[str]) -> list[str]:
        """Okunamayan bölgeler; servis erişilemez sayıldıysa ya da süre dolduysa boş."""
        ardisik_hata = 0
        dusen = []
        for bas in range(0, len(kodlar), es_zamanli):
            kalan = len(kodlar) - bas
            if reddedilen:
                print(f"[FAIL] EPDK servisi isteği reddediyor; kalan {kalan} bölge sorulmadı.")
                return []
            if ardisik_hata >= ARDISIK_HATA_SINIRI:
                print(f"[FAIL] EPDK: {ardisik_hata} bölge üst üste okunamadı, servis "
                      f"erişilemez sayıldı; kalan {kalan} bölge sorulmadı.")
                return []
            if saat() - baslangic > SURE_BUTCESI_SN:
                print(f"[WARN] EPDK: {SURE_BUTCESI_SN} sn bütçe doldu; kalan {kalan} bölge sorulmadı.")
                return []
            if bas:
                bekle(ISTEK_ARASI_SN)
            grup = kodlar[bas:bas + es_zamanli]
            for kod, yanit in zip(grup, havuz.map(dene, grup)):
                if yanit is None:
                    ardisik_hata += 1
                    dusen.append(kod)
                    continue
                ardisik_hata = 0
                bildirimler.extend(yanit)
                bolge_illeri[kod] = {b.il for b in yanit}
        return dusen

    with ThreadPoolExecutor(es_zamanli) as havuz:
        dusen = gruplari_sor(havuz, bolgeler)
        if bolge_illeri and not reddedilen:  # hiçbiri okunamadıysa servis kapalıdır
            gruplari_sor(havuz, dusen)
    yedekten: list[Bildirim] = []
    if len(bolge_illeri) < len(bolgeler):
        yedekten = yedek(bugun, lambda: saat() - baslangic > SURE_BUTCESI_SN)
        bildirimler.extend(yedekten)
    kayitlar = kayitlari_kur(bildirimler, bugun)
    for marka in MARKALAR.values():
        fiyatli_iller = {kayit["il"] for kayit in kayitlar if kayit["marka"] == marka}
        if yedekten:  # sorgu sayfası bölge kodu vermez: eksikler yalnızca sayılır
            print(f"[YEDEK] EPDK {marka}: sorgu sayfasıyla {len(fiyatli_iller)}/{len(bolgeler)} bölge.")
            continue
        eksik = [kod for kod in bolgeler if not bolge_illeri.get(kod, set()) & fiyatli_iller]
        if eksik:
            print(f"[WARN] EPDK {marka}: güncel fiyatı olmayan {len(eksik)} bölge: {', '.join(eksik)}")
    return kayitlar, len(bolge_illeri), len(bolgeler)


def kayip_marka_alarmi(bildirimler: list[dict[str, Any]], alarm_ac: Callable[..., None],
                       alarm_kapat: Callable[..., None]) -> None:
    """Hiç fiyatı gelmeyen marka için kendi alarmını açar, gelince kapatır.

    Kapsam uyarısı (run_all_bots) tek eksik ille bütün bir markanın kaybını aynı
    başlıkla bildirir; o uyarı zaten açıksa Discord'a yeni mesaj gitmezdi. Yedek
    markaların kaybını ise başka hiçbir denetim görmez: fiyatları kendi sitelerinden
    gelmeye devam eder, yalnızca yedekleri ve ikinci kaynakları kalmaz.
    """
    gelen = {kayit["marka"] for kayit in bildirimler}
    for marka in [*MARKALAR.values(), *YEDEK_MARKALAR.values()]:
        baslik = f"{marka}: EPDK'dan hiç fiyat gelmedi"
        if marka in gelen:
            alarm_kapat(source="epdk", title=baslik)
            continue
        asil = marka in KAYNAKLAR
        sonuc = ("fiyatlar 48 saat sonra gizlenir" if asil else
                 "fiyatı kendi sitesinden geliyor ama yedeği ve ikinci kaynak denetimi yok")
        alarm_ac(severity="error" if asil else "warning", source="epdk", title=baslik,
                 message=f"{marka} için bir ilde bile güncel fiyat yok. EPDK'daki marka adı değişmiş ya da "
                         f"bildirim kesilmiş olabilir; {sonuc}.")


def servis_alarmi(yanit_veren: int, fiyatli: int, hedef: int, alarm_ac: Callable[..., None],
                  alarm_kapat: Callable[..., None]) -> None:
    """Servis hiç yanıt vermiyorken fiyatların yedekten sürdüğünü ya da yedeğin de kapalı olduğunu bildirir.

    Yedek çalışınca bot başarılı sayılır ve kendi alarmı kapanır; bu kayıt olmasa
    kesinti görünmez kalırdı. Yedek de boşsa "epdk_bot.py failed" ne olduğunu ve ne
    kadar süre kaldığını söylemez.
    """
    if yanit_veren or fiyatli:
        alarm_kapat(source="epdk", title=KESINTI_ALARMI)
    else:
        alarm_kapat(source="epdk", title=SERVIS_ALARMI)
        alarm_ac(severity="error", source="epdk", title=KESINTI_ALARMI,
                 message="EPDK'nın servisi de sorgu sayfası da yanıt vermedi. Shell ve Opet'te son doğrulanan fiyat "
                         "18 saat sonra \"eski\" işaretlenir, 48 saat sonra gizlenir. Öbür dört marka kendi "
                         "sitesinden geliyor. Her koşuda yeniden denenir.")
    if yanit_veren:
        alarm_kapat(source="epdk", title=SERVIS_ALARMI)
    elif fiyatli:
        alarm_ac(severity="warning", source="epdk", title=SERVIS_ALARMI,
                 message=f"Shell ve Opet fiyatları EPDK'nın sorgu sayfasından güncelleniyor ({fiyatli}/{hedef}). "
                         "Yapılacak bir şey yok; servis açılınca kendiliğinden geri döner.")


def yedegi_kaydet(kayitlar: list[dict[str, Any]]) -> None:
    """Bütün markaların bildirimlerini yedek_fiyat.py için dosyaya yazar (yol verildiyse).

    Bot başarısız olunca yeniden koşar; boş kalan ikinci okuma ilkinin dosyasını ezmez.
    """
    yol = os.environ.get(YEDEK_DOSYASI_DEGISKENI)
    if yol and kayitlar:
        Path(yol).write_text(json.dumps(kayitlar, ensure_ascii=False), encoding="utf-8")


def main() -> int:
    from db_utils import create_system_alert, finish_bot_run, resolve_system_alerts, save_to_supabase

    baslangic = datetime.now()
    print(f"[{baslangic:%H:%M:%S}] EPDK bot started ({len(BOLGE_KODLARI)} bölge).")
    bildirimler, yanit_veren, toplam = kazi(yedek=sayfadan_oku)
    yedegi_kaydet(bildirimler)
    kayitlar = [kayit for kayit in bildirimler if kayit["marka"] in KAYNAKLAR]
    # Hedef marka × bölgedir ve yanıt veren değil güncel fiyat veren sayılır: bir
    # ilde bir markanın bildirimi kesilir ya da eskirse servis yine yanıt verir,
    # ama o il yazılmaz. Bölge sayılsaydı bir markanın tamamen kaybolması öbürünün
    # arkasında görünmezdi. Bu bot için tek bir eksik hedef bile DEGRADED ve uyarı
    # alarmıdır (db_utils.MIN_TARGET_COVERAGE_BY_BOT).
    fiyatli = len({(kayit["marka"], kayit["il"]) for kayit in kayitlar})
    hedef = toplam * len(MARKALAR)
    print(f"[INFO] EPDK: {yanit_veren}/{toplam} bölge yanıt verdi, "
          f"{fiyatli}/{hedef} marka × bölgede güncel fiyat var.")
    servis_alarmi(yanit_veren, fiyatli, hedef, create_system_alert, resolve_system_alerts)
    if yanit_veren:  # servis tümden kapalıysa botun kendi alarmı yeter
        kayip_marka_alarmi(bildirimler, create_system_alert, resolve_system_alerts)
    ozet = save_to_supabase(kayitlar)
    print(f"[OK] EPDK finished in {(datetime.now() - baslangic).total_seconds():.1f}s.")
    return finish_bot_run(
        "epdk_bot.py", scraped=len(kayitlar), summary=ozet,
        targets_ok=fiyatli, targets_total=hedef,
    )


if __name__ == "__main__":
    raise SystemExit(main())
