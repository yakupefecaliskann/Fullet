"""Kendi kaynağı düşen markanın benzin ve motorin fiyatını EPDK bildiriminden sürdürür.

Petrol Ofisi, TotalEnergies, Aytemiz, Türkiye Petrolleri ve Shell kendi sitelerinden
okunur. Biri engellerse ya da kapanırsa fiyatı 48 saat sonra gizlenirdi (Opet, 24
Aralık 2026). EPDK servisi her yanıtında bu markaların bildirimlerini de verir, epdk_bot
dosyaya yazar; run_all_bots, botu düşen markaları bu betiğe verir. Servis kapalıysa dosyada
yalnızca Opet vardır: düşen marka EPDK'nın sorgu sayfasından okunur
(`sayfadan_tamamla`). Bot düzelince sonraki koşu yine markanın kendi kaynağından yazar.

Bildirim körlemesine yazılmaz (25 Aralık 2026, 82 bölge ölçümü):
- Marka × ilin fiyatı Shell ve Opet'in aynı ildeki bildirimine MAX_KIYAS_FARKI_TL'den
  uzaksa o il atlanır. EPDK, il için tek fiyat verir ve bazı markalarda bu, ada
  ilçesinin fiyatıdır (PO Çanakkale 93,10; ana karada 90,90). Olağan fark en çok
  0,24 TL, ada fiyatı taşıyan illerde 0,28-2,12 TL'ydi.
- Kayıtlı fiyata AYNI_FIYAT_TL'den yakınsa kayıtlı fiyat korunur ve doğrulanır:
  kaynak değişimi, zam gibi görünen kuruşluk değişimler üretmez.
- Uzaksa yalnızca bildirim, kayıtlı fiyatın son değiştiği günden yeniyse yazılır.
  Site yeni fiyatı EPDK'dan önce göstermiş olabilir; eski bildirim onu geri alırdı.

Petrol Ofisi'nin LPG'si (istasyona LPG yazılan tek marka) ayrı yoldan sürer: kendi
sitesinden ESKIYEN_SAAT'tir doğrulanamadıysa EPDK'nın LPG tarifesinden
(`po_lpgsini_surdur`). Site düşmüş de olabilir, LPG'si kapıdan geçememiş de.

Sınır: TP'nin EPDK'da yalnızca 29 bölgesi, istasyonlarının yarısı vardır.

Botu çalışan markada aynı bildirim ikinci kaynaktır: kayıtlı fiyatlarla
karşılaştırılır (`farklari_say`). Bot hatasız çalışıp yanlış ya da eski fiyat getirirse
bunu bu denetim görür. Bot bazı illeri getiremediyse yalnızca o illerin ESKIYEN_SAAT'tir
doğrulanmayan fiyatları EPDK'dan sürdürülür (`eskiyenleri_yaz`).
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Iterable, Mapping

import epdk_lpg
from epdk_bot import TSI, YEDEK_KAYNAKLAR, YEDEK_MARKALAR, kayitlari_kur, sayfadan_oku
from epdk_lpg import PETROL_OFISI
from freshness import STALE_MAX_HOURS, age_hours, now_utc, parse_timestamp
from il_adlari import IL_KODLARI

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass

# run_all_bots.PRICE_BOTS içindeki bot → markası.
YEDEKLI_BOTLAR = {
    "shell_bot.py": "Shell",
    "po_bot.py": "Petrol Ofisi",
    "total_bot.py": "TotalEnergies",
    "aytemiz_bot.py": "Aytemiz",
    "tp_bot.py": "Türkiye Petrolleri",
}

# Yedek bildirim bunların EPDK'daki bildirimiyle kıyaslanır (marka kendisiyle kıyaslanmaz).
KIYAS_MARKALARI = ("Shell", "Opet")
MAX_KIYAS_FARKI_TL = 0.30
AYNI_FIYAT_TL = 0.30

# İkinci kaynak: fark bu kadar gün sürmeden sayılmaz (zam gününde iki kaynak aynı anda
# değişmez) ve markanın o yakıttaki satırlarının bu oranını aşmadan alarm açılmaz.
# Olağan günde satırların %96-100'ü AYNI_FIYAT_TL içindeydi (25 Aralık 2026).
FARK_GUNU = 1
MAX_FARKLI_ORAN = 0.20

# Sorgu sayfası marka başına ~30-60 sn sürer; beş marka birden düşse de koşuyu uzatamaz.
SAYFA_SURESI_SN = 300

# Botu çalışan markada bu kadar saattir doğrulanmayan fiyat yedekten sürdürülür: iki koşu
# kaçmıştır ve 18. saatte bayat işaretlenecektir. 48 saati geçip gizlenmiş fiyat diriltilmez.
ESKIYEN_SAAT = 11

# Petrol Ofisi LPG'si bu kadar saat içinde doğrulandıysa botu çalışıyordur: uyarı kapanır.
# Koşular 6 saat arayla; bu betik botlardan en çok ~20 dakika sonra başlar.
PO_LPG_TAZE_SAAT = 2

ALARM_KAYNAGI = "yedek_fiyat"
PO_LPG_BASLIGI = "Petrol Ofisi LPG fiyatı yedek kaynaktan (EPDK)"
PO_LPG_YAZILAMADI = "Petrol Ofisi LPG: yedek fiyat yazılamadı"


def yedekte_basligi(marka: str) -> str:
    return f"{marka} fiyatı yedek kaynaktan (EPDK)"


def yazilamadi_basligi(marka: str) -> str:
    return f"{marka}: yedek fiyat yazılamadı"


def farkli_basligi(marka: str) -> str:
    return f"{marka} fiyatı EPDK bildirimiyle uyuşmuyor"


def ada_fiyatlarini_ayikla(kayitlar: Iterable[Mapping[str, Any]], marka: str) -> list[dict[str, Any]]:
    """Markanın, Shell ve Opet'in aynı ildeki bildirimiyle uyuşan il kayıtları.

    Kıyas fiyatı olmayan il de atlanır: denetlenemeyen fiyat yazılmaz.
    """
    kayitlar = list(kayitlar)
    kiyas: dict[tuple[str, str], list[float]] = {}
    for kayit in kayitlar:
        if kayit["marka"] in KIYAS_MARKALARI and kayit["marka"] != marka:
            for yakit, fiyat in kayit["fiyatlar"].items():
                kiyas.setdefault((kayit["il"], yakit), []).append(fiyat)
    uygun = []
    for kayit in kayitlar:
        if kayit["marka"] != marka:
            continue
        farklar = {
            yakit: fiyat - statistics.mean(kiyas[(kayit["il"], yakit)])
            for yakit, fiyat in kayit["fiyatlar"].items() if (kayit["il"], yakit) in kiyas
        }
        if len(farklar) < len(kayit["fiyatlar"]):
            print(f"[WARN] Yedek {marka} {kayit['il']}: Shell ve Opet bildirimi yok, denetlenemedi; atlandı.")
        elif any(abs(fark) > MAX_KIYAS_FARKI_TL for fark in farklar.values()):
            ayrinti = ", ".join(f"{yakit} {fark:+.2f} TL" for yakit, fark in farklar.items())
            print(f"[WARN] Yedek {marka} {kayit['il']}: Shell/Opet'ten uzak ({ayrinti}); atlandı.")
        else:
            uygun.append(dict(kayit))
    return uygun


def yazilacak_fiyat(mevcut: Mapping[str, Any] | None, epdk_fiyati: float, bildirim: date) -> float | None:
    """İstasyon satırına yazılacak fiyat; dokunulmayacaksa None (kurallar modülün başında)."""
    if mevcut is None or mevcut.get("fiyat") is None:
        return epdk_fiyati
    kayitli = float(mevcut["fiyat"])
    if abs(kayitli - epdk_fiyati) <= AYNI_FIYAT_TL + 1e-9:
        return kayitli
    son_degisim = parse_timestamp(mevcut.get("son_guncelleme"))
    if son_degisim is None or bildirim > son_degisim.astimezone(TSI).date():
        return epdk_fiyati
    return None


def _mevcut_fiyatlar(istasyon_idleri: Iterable[str]) -> dict[tuple[str, str], dict[str, Any]]:
    from config import supabase
    from database_writes import _chunks

    mevcut = {}
    for parca in _chunks(sorted(set(istasyon_idleri)), 200):
        satirlar = (
            supabase.table("fiyatlar").select("istasyon_id,yakit_tipi,fiyat,son_guncelleme,son_dogrulama")
            .in_("istasyon_id", parca).execute().data or []
        )
        mevcut.update({(s["istasyon_id"], s["yakit_tipi"]): s for s in satirlar})
    return mevcut


def _eslesmeler(
    ogeler: Iterable[Mapping[str, Any]], marka: str, kayitlar: Iterable[Mapping[str, Any]],
) -> list[tuple[str, str, float, date, dict[str, Any] | None]]:
    """(istasyon id, yakıt, EPDK fiyatı, bildirim günü, kayıtlı satır ya da None) dizisi."""
    from database_writes import _load_brand_stations
    from db_utils import normalize_scraped_item
    from matching import _regional_targets_from_loaded

    tarihler = {}
    for kayit in kayitlar:
        oge = normalize_scraped_item(kayit)
        if oge:
            tarihler[(oge["il"], oge["ilce"])] = kayit["tarihler"]
    istasyonlar = _load_brand_stations([marka])
    hedefler = [(oge, hedef["id"]) for oge in ogeler
                for hedef in _regional_targets_from_loaded(oge, istasyonlar)]
    mevcut = _mevcut_fiyatlar(istasyon_id for _, istasyon_id in hedefler)
    return [
        (istasyon_id, yakit, fiyat, date.fromisoformat(tarihler[(oge["il"], oge["ilce"])][yakit]),
         mevcut.get((istasyon_id, yakit)))
        for oge, istasyon_id in hedefler for yakit, fiyat in oge["fiyatlar"].items()
    ]


def uyusmuyor_mu(satir: Mapping[str, Any], epdk_fiyati: float, bildirim: date, bugun: date) -> bool:
    """Kayıtlı fiyat EPDK'dan uzak ve iki kaynağın da değişimi FARK_GUNU'nden eski mi."""
    if abs(float(satir["fiyat"]) - epdk_fiyati) <= AYNI_FIYAT_TL + 1e-9:
        return False
    son_degisim = parse_timestamp(satir.get("son_guncelleme"))
    son = max(bildirim, son_degisim.astimezone(TSI).date()) if son_degisim else bildirim
    return bugun - son > timedelta(days=FARK_GUNU)


def farklari_say(marka: str, kayitlar: list[dict[str, Any]]) -> dict[str, tuple[int, int]]:
    """Yakıt → (uyuşmayan, karşılaştırılan) kayıtlı fiyat sayısı. Salt okuma."""
    from db_utils import normalize_scraped_item

    bugun = datetime.now(TSI).date()
    ogeler = [oge for oge in map(normalize_scraped_item, kayitlar) if oge]
    toplam: Counter = Counter()
    farkli: Counter = Counter()
    for _, yakit, epdk_fiyati, bildirim, satir in _eslesmeler(ogeler, marka, kayitlar):
        if satir is not None and satir.get("fiyat") is not None:
            toplam[yakit] += 1
            farkli[yakit] += uyusmuyor_mu(satir, epdk_fiyati, bildirim, bugun)
    return {yakit: (farkli[yakit], toplam[yakit]) for yakit in toplam}


def eskiyor_mu(satir: Mapping[str, Any] | None) -> bool:
    yas = age_hours(satir.get("son_dogrulama") or satir.get("son_guncelleme")) if satir else None
    return yas is not None and ESKIYEN_SAAT <= yas < STALE_MAX_HOURS


def eskiyenleri_yaz(marka: str, kayitlar: list[dict[str, Any]]) -> Counter:
    """Botu çalışan markanın, botun getiremediği illerdeki fiyatlarını EPDK'dan sürdürür."""
    from db_utils import normalize_scraped_item

    ogeler = [oge for oge in map(normalize_scraped_item, kayitlar) if oge]
    if not any(eskiyor_mu(satir) for *_, satir in _eslesmeler(ogeler, marka, kayitlar)):
        return Counter()
    return markayi_yaz(marka, kayitlar, sec=eskiyor_mu)


def markayi_yaz(marka: str, kayitlar: list[dict[str, Any]], sec=lambda satir: True) -> Counter:
    """Markanın yedek fiyatlarını yazar; satırların sayımını döndürür. `sec`in elediği satıra dokunulmaz.

    dogrulanan: kayıtlı fiyat korundu; degisen: EPDK fiyatı yazıldı; bekleyen:
    bildirim kayıtlı fiyattan eski, satıra dokunulmadı.
    """
    from database_writes import _bulk_upsert_prices
    from db_utils import _prepare_prices

    # Çapraz doğrulama kapısı burada da geçerli; reddedilen yakıt yazılmaz.
    ogeler, _, _ = _prepare_prices(kayitlar, marka, None)
    if not ogeler:
        return Counter()

    an = now_utc().isoformat()
    sayim: Counter = Counter()
    satirlar = []
    for istasyon_id, yakit, epdk_fiyati, bildirim, satir in _eslesmeler(ogeler, marka, kayitlar):
        if not sec(satir):
            continue
        fiyat = yazilacak_fiyat(satir, epdk_fiyati, bildirim)
        if fiyat is None:
            sayim["bekleyen"] += 1
            continue
        korundu = satir is not None and satir.get("fiyat") is not None and fiyat == float(satir["fiyat"])
        sayim["dogrulanan" if korundu else "degisen"] += 1
        satirlar.append({
            "istasyon_id": istasyon_id,
            "yakit_tipi": yakit,
            "fiyat": fiyat,
            "son_guncelleme": an,
            "veri_kaynagi": YEDEK_KAYNAKLAR[marka],
        })
    # Fiyatı değişmeyen satırda yalnızca doğrulama zamanı yenilenir.
    _bulk_upsert_prices(satirlar)
    return sayim


def _po_lpg_eskisi_var_mi(saat: float) -> bool:
    """Görünür bir Petrol Ofisi istasyonunun LPG'si bu kadar saattir doğrulanmamış mı?"""
    from config import supabase

    istasyonlar = (supabase.table("fiyatlar").select("id,istasyonlar!inner(marka,visibility_status)")
                   .eq("istasyonlar.marka", PETROL_OFISI).eq("istasyonlar.visibility_status", "visible")
                   .eq("yakit_tipi", "LPG").lt("son_dogrulama", (now_utc() - timedelta(hours=saat)).isoformat())
                   .limit(1).execute().data)
    return bool(istasyonlar)


def _po_lpg_kayitlari(tarife: Mapping[tuple[str, str], float], bildirim: date) -> list[dict[str, Any]]:
    iller = {kod: il for il, kod in IL_KODLARI.items()} | {
        kod: f"İSTANBUL ({yaka})" for kod, yaka in epdk_lpg.ISTANBUL_YAKALARI.items()}
    return [{"marka": marka, "il": iller[kod], "ilce": "", "fiyatlar": {"LPG": fiyat},
             "tarihler": {"LPG": bildirim.isoformat()}, "veri_kaynagi": YEDEK_KAYNAKLAR[marka]}
            for (marka, kod), fiyat in tarife.items()]


def po_lpgsini_yaz(tarife: Mapping[tuple[str, str], float]) -> Counter:
    """Petrol Ofisi'nin eskiyen LPG satırlarını EPDK tarifesinden yazar; sayım markayi_yaz'daki gibidir.

    Tarife bugün geçerlidir ama ne zaman bildirildiğini servis söylemez. Bu yüzden dünden
    beri değişmiş kayıtlı fiyat ezilmez: site zammı EPDK'dan önce göstermiş olabilir.
    """
    from database_writes import _bulk_upsert_prices
    from db_utils import normalize_scraped_item
    from sanity_gate import LPG_TO_GASOLINE_MAX_RATIO, LPG_TO_GASOLINE_MIN_RATIO

    kayitlar = _po_lpg_kayitlari(tarife, datetime.now(TSI).date() - timedelta(days=FARK_GUNU))
    eslesmeler = _eslesmeler([oge for oge in map(normalize_scraped_item, kayitlar) if oge], PETROL_OFISI, kayitlar)
    benzinler = [float(satir["fiyat"]) for (_, yakit), satir in _mevcut_fiyatlar(e[0] for e in eslesmeler).items()
                 if yakit == "Kursunsuz 95" and satir.get("fiyat") is not None]
    if benzinler:
        oran = statistics.median(tarife.values()) / statistics.median(benzinler)
        if not LPG_TO_GASOLINE_MIN_RATIO <= oran <= LPG_TO_GASOLINE_MAX_RATIO:
            raise ValueError(f"EPDK'daki LPG, benzinin {oran:.2f} katı; olağan bandın dışında")

    an, sayim, satirlar = now_utc().isoformat(), Counter(), []
    for istasyon_id, yakit, epdk_fiyati, bildirim, satir in eslesmeler:
        yas = age_hours(satir.get("son_dogrulama") or satir.get("son_guncelleme")) if satir else None
        if yas is None or yas < ESKIYEN_SAAT:
            continue  # hiç LPG'si yazılmamış istasyon LPG satmıyor olabilir
        fiyat = yazilacak_fiyat(satir, epdk_fiyati, bildirim)
        if fiyat is None:
            sayim["bekleyen"] += 1
            continue
        sayim["dogrulanan" if satir["fiyat"] is not None and fiyat == float(satir["fiyat"]) else "degisen"] += 1
        satirlar.append({"istasyon_id": istasyon_id, "yakit_tipi": yakit, "fiyat": fiyat, "son_guncelleme": an,
                         "veri_kaynagi": YEDEK_KAYNAKLAR[PETROL_OFISI]})
    _bulk_upsert_prices(satirlar)
    return sayim


def po_lpgsini_surdur(*, eskisi_var_mi=_po_lpg_eskisi_var_mi, oku=epdk_lpg.epdkden_oku, yaz=po_lpgsini_yaz) -> bool:
    """Petrol Ofisi'nin kendi sitesinden doğrulanamayan LPG'sini EPDK'dan sürdürür; yazılamadıysa False."""
    from telemetry import create_system_alert, resolve_system_alerts

    sayim, neden = Counter(), "EPDK'dan Petrol Ofisi LPG tarifesi okunamadı"
    try:
        if not eskisi_var_mi(ESKIYEN_SAAT):
            if not eskisi_var_mi(PO_LPG_TAZE_SAAT):
                for baslik in (PO_LPG_BASLIGI, PO_LPG_YAZILAMADI):
                    resolve_system_alerts(source=ALARM_KAYNAGI, title=baslik)
            return True
        tarife, _ = oku(markalar=[PETROL_OFISI])
        if tarife:
            sayim, neden = yaz(tarife), "kayıtlı fiyat EPDK'dakinden yeni, üzerine yazılmadı"
    except Exception as exc:
        neden = f"{type(exc).__name__}: {exc}"
    if sayim["dogrulanan"] + sayim["degisen"]:
        mesaj = (f"Petrol Ofisi'nin sitesinden LPG {ESKIYEN_SAAT} saattir alınamıyor. LPG EPDK tarifesinden sürüyor: "
                 f"{sayim['dogrulanan']} fiyat doğrulandı, {sayim['degisen']} fiyat değişti, {sayim['bekleyen']} "
                 "satıra dokunulmadı. Site düzelince kendiliğinden kendi kaynağına döner.")
        print(f"[YEDEK] {mesaj}")
        create_system_alert(severity="warning", source=ALARM_KAYNAGI, title=PO_LPG_BASLIGI, message=mesaj,
                            metadata=dict(sayim))
        resolve_system_alerts(source=ALARM_KAYNAGI, title=PO_LPG_YAZILAMADI)
        return True
    mesaj = f"Petrol Ofisi LPG'si sitesinden de EPDK'dan da yenilenemedi ({neden}). Fiyat 48 saat sonra gizlenir."
    print(f"[FAIL] {mesaj}")
    create_system_alert(severity="error", source=ALARM_KAYNAGI, title=PO_LPG_YAZILAMADI, message=mesaj)
    return False


def _dosyayi_oku(dosya: Path | None) -> list[dict[str, Any]]:
    if dosya is None or not dosya.is_file():
        return []
    return json.loads(dosya.read_text(encoding="utf-8"))


def sayfadan_tamamla(dusen_botlar: Iterable[str], kayitlar: list[dict[str, Any]], *,
                     oku=sayfadan_oku) -> list[dict[str, Any]]:
    """Botu düşen ve EPDK servisinden de gelmeyen markaların sorgu sayfasındaki il kayıtları.

    Çalışan marka sorulmaz. Shell ya da Opet kaydı yoksa hiç sorulmaz: kıyas olmadan
    yazılamazlardı (`ada_fiyatlarini_ayikla`).
    """
    gelen = {kayit["marka"] for kayit in kayitlar}
    dusen = {YEDEKLI_BOTLAR[bot] for bot in dusen_botlar if bot in YEDEKLI_BOTLAR}
    eksik = [firma for firma, marka in YEDEK_MARKALAR.items() if marka in dusen - gelen]
    if not eksik or gelen.isdisjoint(KIYAS_MARKALARI):
        return []
    bugun, son = datetime.now(TSI).date(), time.monotonic() + SAYFA_SURESI_SN
    return kayitlari_kur(oku(bugun, lambda: time.monotonic() > son, eksik), bugun)


def ikinci_kaynakla_denetle(marka: str, kayitlar: list[dict[str, Any]], *, say=farklari_say,
                            surdur=eskiyenleri_yaz) -> bool:
    """Botu çalışan markanın fiyatını EPDK ile karşılaştırır; denetim çalışmadıysa False."""
    from telemetry import create_system_alert, resolve_system_alerts

    uygun = ada_fiyatlarini_ayikla(kayitlar, marka)
    if not uygun:
        # Servis kapalıysa ya da marka kayıpsa epdk_bot haber verir; buradaki alarm olduğu gibi kalır.
        print(f"[WARN] {marka}: karşılaştırılabilir EPDK bildirimi yok, ikinci kaynak denetimi yapılmadı.")
        return True
    try:
        surdurulen = surdur(marka, uygun)
        sayimlar = say(marka, uygun)
    except Exception as exc:  # bir markanın hatası öbürlerinin denetimini durdurmaz
        print(f"[FAIL] {marka}: ikinci kaynak denetimi yapılamadı ({type(exc).__name__}: {exc}).")
        return False
    ozet = ", ".join(f"{yakit} {farkli}/{toplam}" for yakit, (farkli, toplam) in sorted(sayimlar.items()))
    if surdurulen:
        print(f"[YEDEK] {marka}: botun getiremediği illerde {surdurulen['dogrulanan']} fiyat EPDK'dan doğrulandı, "
              f"{surdurulen['degisen']} fiyat değişti, {surdurulen['bekleyen']} satıra dokunulmadı.")
    print(f"[IKINCI-KAYNAK] {marka}: EPDK'dan farklı fiyat {ozet}")
    if any(farkli > MAX_FARKLI_ORAN * toplam for farkli, toplam in sayimlar.values()):
        create_system_alert(
            severity="error", source=ALARM_KAYNAGI, title=farkli_basligi(marka),
            message=(f"{marka} botu çalışıyor ama fiyatı {FARK_GUNU} günden uzun süredir EPDK bildiriminden "
                     f"{AYNI_FIYAT_TL:.2f} TL'den fazla farklı (farklı/karşılaştırılan istasyon: {ozet}). "
                     "Bot yanlış ya da eski fiyat okuyor olabilir."),
            metadata={yakit: list(sayi) for yakit, sayi in sayimlar.items()})
    elif sayimlar:
        resolve_system_alerts(source=ALARM_KAYNAGI, title=farkli_basligi(marka))
    return True


def calistir(dusen_botlar: Iterable[str], kayitlar: list[dict[str, Any]], *, yaz=markayi_yaz,
             denetle=ikinci_kaynakla_denetle) -> int:
    from telemetry import create_system_alert, resolve_system_alerts

    dusen = set(dusen_botlar)
    hata = False
    for bot, marka in YEDEKLI_BOTLAR.items():
        yedekte, yazilamadi = yedekte_basligi(marka), yazilamadi_basligi(marka)
        if bot not in dusen:
            for baslik in (yedekte, yazilamadi):
                resolve_system_alerts(source=ALARM_KAYNAGI, title=baslik)
            hata |= not denetle(marka, kayitlar)
            continue
        neden = "EPDK'dan bu marka için yazılabilir fiyat yok"
        try:
            sayim = yaz(marka, ada_fiyatlarini_ayikla(kayitlar, marka))
        except Exception as exc:  # bir markanın hatası öbürlerinin yedeğini durdurmaz
            sayim, neden = Counter(), f"{type(exc).__name__}: {exc}"
        yazilan = sayim["dogrulanan"] + sayim["degisen"]
        if yazilan:
            mesaj = (f"{bot} fiyat getiremedi. {marka} benzin ve motorini EPDK bildiriminden sürüyor: "
                     f"{sayim['dogrulanan']} fiyat doğrulandı, {sayim['degisen']} fiyat değişti, "
                     f"{sayim['bekleyen']} satıra dokunulmadı. Bot düzelince kendiliğinden kendi kaynağına döner.")
            print(f"[YEDEK] {mesaj}")
            create_system_alert(severity="warning", source=ALARM_KAYNAGI, title=yedekte, message=mesaj,
                                metadata={"bot": bot, **sayim})
            resolve_system_alerts(source=ALARM_KAYNAGI, title=yazilamadi)
        else:
            hata = True
            mesaj = f"{bot} fiyat getiremedi ve yedek de yazılamadı ({neden}). Fiyatlar 48 saat sonra gizlenir."
            print(f"[FAIL] {marka}: {mesaj}")
            create_system_alert(severity="error", source=ALARM_KAYNAGI, title=yazilamadi, message=mesaj,
                                metadata={"bot": bot})
            resolve_system_alerts(source=ALARM_KAYNAGI, title=yedekte)
    return 1 if hata else 0


def main() -> int:
    ayristirici = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ayristirici.add_argument("--dosya", type=Path, help="epdk_bot'un yazdığı bildirim dosyası")
    ayristirici.add_argument("--dusen", nargs="*", default=[], help="bu koşuda fiyat getiremeyen botlar")
    secenekler = ayristirici.parse_args()
    kayitlar = _dosyayi_oku(secenekler.dosya)
    kod = calistir(secenekler.dusen, kayitlar + sayfadan_tamamla(secenekler.dusen, kayitlar))
    return kod if po_lpgsini_surdur() else 1


if __name__ == "__main__":
    raise SystemExit(main())
