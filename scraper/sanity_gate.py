"""Yazma öncesi çapraz doğrulama kapısı.

Shell LPG hatası (yol haritası S1-1) aylarca fark edilmedi çünkü hiçbir katman
"bu sayı diğer markalara göre makul mü?" diye sormuyordu. `parse_price` yalnızca
0 < fiyat < 300 kontrolü yapıyor; kilogram başına fuel oil fiyatı (38,51) bu
aralığa rahatça giriyor ve litre başına LPG diye yazılıyordu.

Bu modül beş kural ve bir referans düzeltmesi uygular. Ana kural:

    Bir markanın bir yakıttaki MEDYANI, aynı yakıtta diğer markaların
    medyanından %10'dan fazla sapıyorsa -> o yakıt YAZILMAZ, critical alarm.

Kural neden medyan? Tek tek istasyon fiyatları meşru biçimde dalgalanır
(bölgesel farklar), ama bir markanın ülke geneli medyanı diğerlerinden %10
sapıyorsa bu coğrafya değil **birim/kolon hatasıdır**. Shell LPG'de sapma
%20 idi — bu kural onu ilk gün yakalardı.

Kapı yakıt bazında çalışır: LPG reddedilse bile aynı koşudaki Motorin ve
Kurşunsuz 95 yazılmaya devam eder. Kısmi veri, sahte veriden iyidir.

İkinci kural KAYNAK BÜTÜNLÜĞÜdür (4 Ağustos 2026, Aytemiz vakası):

    Bir yakıt reddedildiyse, aynı koşudaki KARDEŞ yakıtlar da şüphe
    eşiğini (SIBLING_SUSPICION_DEVIATION) aşıyorsa onlar da yazılmaz.

Çünkü hepsi aynı HTML tablosundan, aynı ayrıştırıcıyla gelir. Aytemiz'de
Motorin %18,9 sapıp reddedilirken Benzin %5,6 ile eşiği geçti — ve geçen o
fiyat 81 ilin 79'unda "en ucuz" çıkarak kullanıcıyı yanlış istasyona
yönlendirdi.

Kural kasten dar tutuldu: Shell LPG hatasında Motorin %0,3 ile tertemizdi ve
yazılmaya devam etmeliydi. Sorun tek kolondaysa kardeşine dokunulmaz; kardeşi
de sapıyorsa tablonun bütünü şüphelidir.

Üçüncü kural SATIR İÇİ ORANdır (Aralık 2026, TotalEnergies LPG vakası):

    Aynı kaynak satırında LPG, benzin fiyatının makul bir oranında
    değilse o satırın LPG'si yazılmaz. Bant dışı satır sayısı
    MIN_SAMPLES_FOR_GATE'e ulaşırsa sorun tek satır değil sistematiktir:
    o markanın LPG'si bu koşuda tamamen reddedilir, mevcut fiyatlar korunur.

TotalEnergies'in fiyat API'si 81 il / 955 ilçe satırının yalnızca BİRİNDE
otogaz verdi: İstanbul MERKEZ-ANADOLU = 69,64 TL. Piyasa 45,90 TL'ydi (PO
aynı gün 45,90-46,59). Ülke medyanı kuralı bunu göremez çünkü TEK satırdır
(MIN_SAMPLES_FOR_GATE altında). Ama aynı satırdaki benzin 74,80 TL'ydi:
LPG/benzin = 0,93, otogazın hiçbir zaman görmediği bir oran.

Dördüncü kural KOLON KARIŞMASIdır (2 Ocak 2027, arıza provası):

    Markanın motorin-benzin farkı piyasadakinin çeyreğinden azsa ya da tersse, öbür
    markalardan SIBLING_SUSPICION_DEVIATION'dan fazla sapan yakıt yazılmaz.

Benzinle motorin arasında %9 fark var: sütunlar yer değiştirse ya da aynı sütun iki kez
okunsa her iki yakıt da %10'luk ana eşiğin altında kalıyor, 81 ilde yanlış fiyat yazılıyordu.

Beşinci kural TEK İLDE BOZUK FİYATtır (aynı prova):

    Markanın kendi iller medyanından AYKIRI_IL_ORANI'ndan fazla sapan ya da iki yakıtı
    karışmış kaynak satırı yazılmaz, uyarı açılır; o ilin kayıtlı fiyatına dokunulmaz.

Ülke medyanı tek ili göremez: benzini 57,50 gelen bir il "en ucuz" diye yayına giriyordu.

Referans düzeltmesi BAĞIMSIZ GÖZLEMdir (aynı vaka): 69,64 ilk kez 11 Aralık
2026'da yazıldı; il yedeği (db_utils._apply_province_fallback_prices) onu
İstanbul'da fiyatı eksik istasyonlara da taşıdı ve değer 90 istasyonda durdu.
Referans medyan istasyon satırlarını saydığı için bu "90 örnek" oldu ve
Petrol Ofisi'nin DOĞRU LPG'sini (46,80) %32,8 sapma ile 12 Aralık'tan
itibaren reddetti; 15 Aralık'tan sonra hiç geçemedi, ülke genelinde LPG
haritası 90 istasyona düştü. Referans artık istasyonları değil, bağımsız
gözlemleri (marka + il + fiyat) sayıyor.

Ana kuralın istisnası PİYASA TEYİDİdir (13 Ağustos 2026):

    Reddedilen medyanı bağımsız kaynaktan bir başka marka da görüyorsa sorun
    kolon değil piyasadır; yakıt yazılır. (İki ayrı sitenin aynı gün aynı hatayı
    yapması bu kuraldan geçer; kabul edilen risk.)

O gün motorin bütün ülkede 81,8'den 72,7 TL'ye indi. Her marka öbürlerinin henüz
eski olan kayıtlı fiyatıyla kıyaslandığı için altısı da %11 sapmayla reddedildi;
kimse yazamadığından referans da yenilenmedi ve eski fiyat 12 saat yayında kaldı.
"""

from __future__ import annotations

import statistics
import time
from datetime import timedelta
from typing import Any, Iterable, Mapping

from config import supabase
from freshness import iso_utc, now_utc, parse_timestamp
from sayfalama import tum_satirlar
from telemetry import create_system_alert, resolve_system_alerts
from zam_tespiti import ORTAK_KAYNAK

# Medyan sapma toleransı. %10, bölgesel fiyat farklarının çok üstünde
# (canlı ölçüm: iller arası medyan fark %0,1) ama birim hatalarının
# (kg<->lt, ~%20) çok altında.
MAX_MEDIAN_DEVIATION = 0.10

# Bu sayının altında örnek varsa medyan anlamlı değil; kapı uygulanmaz.
MIN_SAMPLES_FOR_GATE = 5

# Kardeş yakıt şüphe eşiği (bkz. KAYNAK BÜTÜNLÜĞÜ kuralı).
#
# Yalnızca aynı koşuda BAŞKA bir yakıt reddedilmişse uygulanır; tek başına
# bu kadar sapan bir yakıt normal yolla yazılır. Değer canlı veriyle
# kalibre edildi:
#
#     Shell  Motorin (sağlam, LPG bozukken)  -> %0,3   yazılmalı
#     Aytemiz Benzin (bozuk, Motorin bozuk)  -> %4,9   yazılmamalı
#
# Markalar arası gerçek fark kuruş mertebesinde (canlı ölçüm: iller arası
# medyan fark %0,1), dolayısıyla %3 zaten anormaldir. Eşik bu iki gözlemin
# ortasında değil, sağlam tarafa yakın seçildi: amaç sağlam veriyi korumak.
SIBLING_SUSPICION_DEVIATION = 0.03

# Satır içi LPG/benzin oranı bandı (bkz. SATIR İÇİ ORAN kuralı).
#
# Ölçülen gerçek oranlar (fiyat_gecmisi, Haziran-Aralık 2026, PO ve Total,
# iki yakıtın aynı andaki istasyon fiyatları):
#     en düşük  0,388  (Total, Ekim)
#     en yüksek 0,742  (PO, Kasım: 52,19 / 70,30)
#     aylık medyan Ekim 0,48 -> Kasım 0,69: benzin düşerken LPG yükseldi,
#     oran bir ayda %44 oynadı.
# Bozuk satır:
#     TotalEnergies İstanbul Anadolu, Aralık 2026  69,64 / 74,80 -> 0,93
#
# Bant, gerçek aralığın iki yanına pay bırakır (üstte ~%15, altta ~%23).
# Amaç yalnızca birim/kolon hatası düzeyindeki saçmalığı durdurmak; piyasa
# bandı aşacak kadar oynarsa sistematik kural devreye girer ve sağlam veri
# silinmez, korunur (bkz. apply_sanity_gate).
LPG_TO_GASOLINE_MIN_RATIO = 0.30
LPG_TO_GASOLINE_MAX_RATIO = 0.85

# Kolon karışması: piyasada iki yakıtın arası bundan azsa fark bir şey söylemez, kural uygulanmaz.
KARISMA_EN_AZ_FARK = 0.04
# Markanın farkı piyasadakinin bu oranının altındaysa (ters fark eksidir) sütunlar karışmıştır.
KARISMA_ORANI = 0.25

# Bir ilin fiyatı, markanın iller medyanından en çok bu kadar sapabilir. 2 Ocak 2027'de altı markanın
# en büyük gerçek sapması benzin ve motorinde %2,6, istasyona yazılan LPG'de %3,6'ydı; pay, zam gecesi
# illerin yarısı yeni fiyata geçmişken okunan sayfa içindir.
AYKIRI_IL_ORANI = 0.10

# Piyasa teyidi: iki markanın yeni medyanı en çok bu oranda ayrışabilir (markalar
# arası olağan fark kuruş düzeyindedir) ve reddedilen fiyat bu süre sonra teyit sayılmaz.
TEYIT_ORANI = 0.03
TEYIT_SURESI = timedelta(hours=24)
# Botlar aynı anda çalışır: ilk reddedilen marka öbürlerinin okumasını bir kez bekler.
TEYIT_BEKLEMESI_SN = 90


class ReferansOkunamadi(Exception):
    """Diğer markaların fiyatları okunamadı: gelen fiyat denetlenemez, yazılmaz."""


def _reference_medians(exclude_brand: str) -> dict[str, float]:
    """Diğer markaların yakıt bazlı medyan fiyatları (yalnızca taze/bayat).

    Boş sözlük "karşılaştırılacak marka yok" demektir ve kapıyı devre dışı bırakır.
    Okuma hatası bununla karışmamalı: bir kez daha denenir, yine olmazsa
    ReferansOkunamadi yükselir.
    """
    if supabase is None:
        return {}

    for son_deneme in (False, True):
        try:
            rows = tum_satirlar(
                lambda: supabase.table("fiyatlar")
                .select("yakit_tipi, fiyat, price_status, istasyonlar!inner(marka, il)")
                .neq("price_status", "unknown")
            )
        except Exception as exc:
            if son_deneme:
                raise ReferansOkunamadi(str(exc)) from exc
            print(f"[WARN] Çapraz doğrulama referansı okunamadı, yeniden deneniyor: {exc}")
        else:
            return _medians_from_rows(rows, exclude_brand)


def _medians_from_rows(
    rows: Iterable[dict[str, Any]],
    exclude_brand: str,
) -> dict[str, float]:
    """Referans medyanları BAĞIMSIZ kaynak satırlarından hesaplar.

    `fiyatlar` istasyon başına bir satır tutar, ama bölgesel botlar bir ilçe
    fiyatını o ilçedeki bütün istasyonlara yazar. Satırları olduğu gibi
    saymak, tek bir kaynak değerini istasyon sayısı kadar "örnek" yapar:
    19 Aralık 2026'da TotalEnergies'in tek bozuk LPG satırı (69,64) 90
    istasyona yazılmıştı ve referansın TAMAMI oydu.

    Anahtar (marka, il, fiyat): ilçe DEĞİL. Bölgesel yazıcı bir satırı eşleşen
    istasyonlara, il yedeği de ilin medyanını o ilde fiyatı eksik bütün
    istasyonlara yazar; canlı ölçümde aynı 69,64 değeri 34 farklı ilçe adı
    altındaydı ve (marka, il, ilçe) anahtarı onu yine 34 "örnek" sayıyordu.
    Aynı markanın aynı ildeki aynı fiyatı tek gözlemdir; MIN_SAMPLES_FOR_GATE
    bu gözlemlere uygulanır.
    """
    seen: dict[str, dict[tuple[str, str, float], float]] = {}
    for row in rows:
        station = row.get("istasyonlar") or {}
        if not isinstance(station, dict):
            continue
        brand = station.get("marka")
        if not brand or brand == exclude_brand:
            continue
        price = row.get("fiyat")
        fuel = row.get("yakit_tipi")
        if fuel is None or price is None:
            continue
        try:
            value = float(price)
        except (TypeError, ValueError):
            continue
        source_key = (str(brand), str(station.get("il") or ""), round(value, 2))
        seen.setdefault(fuel, {})[source_key] = value

    return {
        fuel: statistics.median(by_source.values())
        for fuel, by_source in seen.items()
        if len(by_source) >= MIN_SAMPLES_FOR_GATE
    }


def _lpg_to_gasoline_ratio(prices: dict[str, Any]) -> float | None:
    """Aynı satırdaki LPG/benzin oranı; ikisinden biri yoksa ya da okunamıyorsa None."""
    lpg, gasoline = prices.get("LPG"), prices.get("Kursunsuz 95")
    if lpg is None or gasoline is None:
        return None
    try:
        lpg_value, gasoline_value = float(lpg), float(gasoline)
    except (TypeError, ValueError):
        return None
    return lpg_value / gasoline_value if gasoline_value > 0 else None


def drop_implausible_lpg(
    items: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[str]]:
    """LPG'si aynı satırdaki benzine göre imkânsız olan satırlardan LPG'yi atar.

    Döner: (öğeler, atılan satırların kısa açıklamaları).

    Saf fonksiyondur: alarm açmaz, veritabanına dokunmaz. Atılan LPG'nin
    süpürgeyle ilişkisini çağıran belirler (bkz. apply_sanity_gate).
    Benzini olmayan satırda oran kurulamaz; o satıra dokunulmaz.
    """
    kept: list[dict[str, Any]] = []
    dropped: list[str] = []
    for item in items:
        prices = item.get("fiyatlar") or {}
        ratio = _lpg_to_gasoline_ratio(prices)
        if ratio is None or (
            LPG_TO_GASOLINE_MIN_RATIO <= ratio <= LPG_TO_GASOLINE_MAX_RATIO
        ):
            kept.append(item)
            continue
        where = " / ".join(
            part for part in (item.get("il"), item.get("ilce")) if part
        ) or "?"
        dropped.append(
            f"{where}: LPG {prices['LPG']} / benzin {prices['Kursunsuz 95']} = {ratio:.3f}"
        )
        # Oran kurulabildiyse satırda benzin vardır; LPG çıkınca öğe boş kalmaz.
        kept.append({
            **item,
            "fiyatlar": {fuel: price for fuel, price in prices.items() if fuel != "LPG"},
        })
    return kept, dropped


def _gate_lpg_ratio(
    items: list[dict[str, Any]],
    brand: str,
) -> tuple[list[dict[str, Any]], bool]:
    """SATIR İÇİ ORAN kuralını uygular, alarmı açar ya da kapatır.

    Döner: (öğeler, sistematik mi). İki durum bilerek farklı ele alınır:

    - Tek tük bant dışı satır (< MIN_SAMPLES_FOR_GATE): yalnızca o satırların
      LPG'si atılır ve "reddedildi" SAYILMAZ, "raporlanmadı" sayılır. Böylece
      yazıcının süpürgesi, daha önce yazılmış bozuk değeri (Total'de 90
      istasyon) unknown'a çeker. Warning alarmı.
    - Sistematik (>= MIN_SAMPLES_FOR_GATE satır): sorun tek satırda değil;
      kolon/birim değişmiş ya da piyasa bandı aşmış olabilir. Satırları
      "raporlanmadı" saymak, markanın BÜTÜN sağlam LPG'sini süpürgeye
      silerdi. Bu yüzden markanın LPG'si bu koşuda tamamen çıkarılır ve
      çağıran onu reddedilen kümeye ekler; mevcut fiyatlar korunur.
      Critical alarm (yeni başlıkla açılır ki bildirim gitsin).
    """
    items, dropped = drop_implausible_lpg(items)
    source = f"sanity_gate_lpg_orani:{brand}"
    title_warning = f"{brand} LPG satır oranı tutarsız"
    title_critical = f"{brand} LPG oranı sistematik olarak bant dışında"

    if not dropped:
        resolve_system_alerts(source=source)
        return items, False

    band = f"{LPG_TO_GASOLINE_MIN_RATIO:.2f}-{LPG_TO_GASOLINE_MAX_RATIO:.2f}"
    examples = "; ".join(dropped[:3])
    metadata = {"brand": brand, "rows": dropped[:20]}

    if len(dropped) < MIN_SAMPLES_FOR_GATE:
        message = (
            f"{brand}: {len(dropped)} kaynak satırında LPG, aynı satırdaki benzine "
            f"göre imkânsız (oran bandı {band}). Bu satırların LPG'si YAZILMADI. "
            f"Eşleşen istasyonlardaki eski LPG süpürgeye bırakıldı: LPG aynı koşuda "
            f"başka bir kuralla reddedilmediyse unknown'a çekilir. Örnek: {examples}"
        )
        print(f"[WARN] {message}")
        create_system_alert(
            severity="warning", source=source, title=title_warning,
            message=message, metadata=metadata,
        )
        resolve_system_alerts(source=source, title=title_critical)
        return items, False

    message = (
        f"{brand}: {len(dropped)} kaynak satırında LPG oran bandının ({band}) "
        f"dışında. Bu tek tük bir bozuk satır değil, sistematik bir sorun: kaynakta "
        f"kolon/birim değişmiş ya da piyasa oranı bandı aşmış olabilir. Bu koşuda "
        f"{brand} LPG'sinin TAMAMI reddedildi, mevcut fiyatlar korundu. Piyasa "
        f"gerçekten bu orandaysa LPG_TO_GASOLINE_*_RATIO gözden geçirilmeli. "
        f"Örnek: {examples}"
    )
    print(f"[CRITICAL] {message}")
    create_system_alert(
        severity="critical", source=source, title=title_critical,
        message=message, metadata=metadata,
    )
    resolve_system_alerts(source=source, title=title_warning)
    without_lpg = [
        {**item, "fiyatlar": {f: p for f, p in (item.get("fiyatlar") or {}).items() if f != "LPG"}}
        for item in items
    ]
    return [item for item in without_lpg if item["fiyatlar"]], True


def _karismis(benzin: float | None, motorin: float | None, ref_benzin: float | None, ref_motorin: float | None) -> bool:
    """İki yakıtın arası, beklenen farka göre ters mi ya da kapanmış mı (KOLON KARIŞMASI)."""
    if not (benzin and motorin and ref_benzin and ref_motorin):
        return False
    beklenen = ref_motorin - ref_benzin
    return abs(beklenen) >= KARISMA_EN_AZ_FARK * ref_benzin and (motorin - benzin) / beklenen < KARISMA_ORANI


def _aykiri_illeri_ayikla(items: list[dict[str, Any]], brand: str) -> list[dict[str, Any]]:
    """TEK İLDE BOZUK FİYAT kuralı: aykırı satırı bütünüyle atar, uyarıyı açar ya da kapatır.

    Yalnız bozuk yakıt atılsaydı süpürge onu "raporlanmadı" sayıp kayıtlı doğru fiyatı gizlerdi.
    """
    medyan = {fuel: statistics.median(values) for fuel, values in _incoming_medians(items).items()
              if len(values) >= MIN_SAMPLES_FOR_GATE}
    kept, dropped = [], []
    for item in items:
        prices = item["fiyatlar"]
        aykiri = [f"{fuel} {price} (medyan {medyan[fuel]:.2f})" for fuel, price in prices.items()
                  if fuel in medyan and abs(price - medyan[fuel]) > AYKIRI_IL_ORANI * medyan[fuel]]
        if not aykiri and _karismis(prices.get("Kursunsuz 95"), prices.get("Motorin"),
                                    medyan.get("Kursunsuz 95"), medyan.get("Motorin")):
            aykiri = [f"benzin {prices['Kursunsuz 95']} ve motorin {prices['Motorin']} karışmış"]
        if aykiri:
            dropped.append(" / ".join(p for p in (item.get("il"), item.get("ilce")) if p) + ": " + ", ".join(aykiri))
        else:
            kept.append(item)
    source, title = f"sanity_gate_il:{brand}", f"{brand}: bazı illerde bozuk fiyat geldi, yazılmadı"
    if not dropped:
        resolve_system_alerts(source=source)
        return items
    message = (f"{brand}: {len(dropped)} kaynak satırının fiyatı markanın öbür illerinden kopuk. Bu satırlar "
               f"yazılmadı, kayıtlı fiyatları 18 saat sonra eski, 48 saat sonra gizli olur. "
               f"Örnek: {'; '.join(dropped[:3])}")
    print(f"[WARN] {message}")
    create_system_alert(severity="warning", source=source, title=title, message=message,
                        metadata={"brand": brand, "rows": dropped[:20]})
    return kept


def _incoming_medians(items: Iterable[dict[str, Any]]) -> dict[str, list[float]]:
    by_fuel: dict[str, list[float]] = {}
    for item in items:
        for fuel, price in (item.get("fiyatlar") or {}).items():
            try:
                by_fuel.setdefault(fuel, []).append(float(price))
            except (TypeError, ValueError):
                continue
    return by_fuel


def _kaynak(marka: str, veri_kaynagi: Any) -> str:
    """Fiyatın bağımsız kaynağı; aynı kaynaktan okunan markalar birbirini teyit etmez."""
    return "EPDK" if str(veri_kaynagi or "").startswith("epdk.gov.tr") else ORTAK_KAYNAK.get(marka, marka)


def _teyit_eden(yakit: str, medyan: float, kaynak: str) -> str | None:
    """`medyan`ı bağımsız kaynaktan gören marka; yoksa None.

    İki yerde aranır: kapının son TEYIT_SURESI içinde reddettiği medyanlar (alarm
    kayıtları) ve yeni seviyeye çoktan geçmiş markaların kayıtlı taze fiyatları.
    """
    def ayni_seviye(deger: float) -> bool:
        return abs(deger - medyan) <= TEYIT_ORANI * medyan

    esik = now_utc() - TEYIT_SURESI
    alarmlar = (
        supabase.table("system_alerts").select("metadata").like("source", "sanity_gate:%")
        .order("id", desc=True).limit(50).execute().data or []
    )
    for alarm in alarmlar:
        red = alarm.get("metadata") or {}
        an = parse_timestamp(red.get("an"))
        if (red.get("fuel") == yakit and red.get("kaynak") not in (None, kaynak)
                and an is not None and an >= esik and ayni_seviye(float(red["gelen_medyan"]))):
            return red["brand"]

    satirlar = tum_satirlar(
        lambda: supabase.table("fiyatlar")
        .select("fiyat, veri_kaynagi, istasyonlar!inner(marka, il)")
        .eq("yakit_tipi", yakit).eq("price_status", "fresh")
    )
    gozlemler: dict[str, set[tuple[str, float]]] = {}
    for satir in satirlar:
        marka = satir["istasyonlar"]["marka"]
        if _kaynak(marka, satir["veri_kaynagi"]) != kaynak:
            gozlemler.setdefault(marka, set()).add((satir["istasyonlar"]["il"], round(float(satir["fiyat"]), 2)))
    for marka, gozlem in gozlemler.items():
        if len(gozlem) >= MIN_SAMPLES_FOR_GATE and ayni_seviye(statistics.median(f for _, f in gozlem)):
            return marka
    return None


def _piyasa_teyidi(medyanlar: Mapping[str, float], kaynak: str) -> dict[str, str]:
    """Reddedilen yakıt -> onu teyit eden marka. Okunamazsa ret geçerli kalır."""
    if supabase is None:
        return {}
    try:
        bulunan = {yakit: _teyit_eden(yakit, medyan, kaynak) for yakit, medyan in medyanlar.items()}
    except Exception as exc:
        print(f"[WARN] Piyasa teyidi okunamadı, ret geçerli: {exc}")
        return {}
    return {yakit: marka for yakit, marka in bulunan.items() if marka}


def check_fuel_sanity(
    items: list[dict[str, Any]],
    brand: str,
    teyitli: Iterable[str] = (),
) -> tuple[set[str], dict[str, str]]:
    """Yazılmaması gereken yakıtları belirler.

    `teyitli` yakıtın ana eşiği aşması ne kendisi ne kardeşleri için şüphedir. Eşiğin
    altındaki yakıtı ise teyit kurtarmaz: kaynağı bozuksa kardeş kuralı yine reddeder.

    Döner: (reddedilen yakıtlar, yakıt -> gerekçe metni)
    """
    rejected: set[str] = set()
    reasons: dict[str, str] = {}

    incoming = _incoming_medians(items)
    if not incoming:
        return rejected, reasons

    reference = _reference_medians(brand)
    if not reference:
        # Karşılaştırılacak marka yok (ilk kurulum / tek marka) — kapı sessizce
        # devre dışı. Veri yokluğunda yazmayı engellemek daha zararlı olurdu.
        return rejected, reasons

    sapmalar: dict[str, float] = {}
    for fuel, values in incoming.items():
        if len(values) < MIN_SAMPLES_FOR_GATE:
            continue
        reference_median = reference.get(fuel)
        if not reference_median:
            continue
        incoming_median = statistics.median(values)
        deviation = abs(incoming_median - reference_median) / reference_median
        if deviation > MAX_MEDIAN_DEVIATION and fuel in teyitli:
            continue
        sapmalar[fuel] = deviation
        if deviation > MAX_MEDIAN_DEVIATION:
            rejected.add(fuel)
            reasons[fuel] = (
                f"{brand} {fuel} medyanı {incoming_median:.2f} TL; diğer markaların "
                f"medyanı {reference_median:.2f} TL (sapma %{deviation * 100:.1f} > "
                f"%{MAX_MEDIAN_DEVIATION * 100:.0f}). Kolon/birim hatası şüphesi — "
                f"bu yakıt YAZILMADI."
            )

    # KAYNAK BÜTÜNLÜĞÜ (4 Ağustos 2026, Aytemiz vakası).
    #
    # Ana kural yakıt bazındadır ve bu bilinçliydi: Shell LPG hatasında LPG
    # %20 sapmıştı ama Motorin %0,3 ile tertemizdi — onu da atmak, sağlam
    # veriyi çöpe atmak olurdu.
    #
    # Aytemiz o ilkenin sınırını gösterdi. Aynı HTML tablosundan gelen iki
    # fiyatın İKİSİ de sapıyordu, ama yalnızca biri eşiği aşabildi:
    #
    #     Motorin  67,17 TL  (piyasa 82,14)  -> sapma %18,9  REDDEDİLDİ
    #     Benzin   64,86 TL  (piyasa 68,20)  -> sapma  %5,6  GEÇTİ
    #
    # Geçen benzin fiyatı 81 ilin 79'unda "en ucuz" çıkıp kullanıcıyı yanlış
    # istasyona yönlendirdi.
    #
    # Ayrım şudur: kardeş yakıt TEMİZSE (Shell Motorin %0,3) kaynak sağlamdır,
    # sorun tek kolondadır. Kardeş yakıt da ANLAMLI ölçüde sapıyorsa
    # (Aytemiz Benzin %5,6) tablonun bütünü şüphelidir. Eşik için bkz.
    # SIBLING_SUSPICION_DEVIATION: tek başına kabul edilebilir bir sapma, ama
    # kardeşi bozukken güvenilmez.
    supheli_esik = SIBLING_SUSPICION_DEVIATION
    if rejected:
        for fuel, sapma in sapmalar.items():
            if fuel in rejected or sapma <= supheli_esik:
                continue
            reasons[fuel] = (
                f"{brand} {fuel} tek başına eşiği geçiyordu (sapma "
                f"%{sapma * 100:.1f} < %{MAX_MEDIAN_DEVIATION * 100:.0f}) ama aynı "
                f"koşuda {', '.join(sorted(rejected))} reddedildi ve bu yakıt da "
                f"şüphe eşiğinin (%{supheli_esik * 100:.0f}) üstünde sapıyor. Hepsi "
                f"aynı kaynak tablosundan geliyor — kaynağın bütünlüğü şüpheli "
                f"olduğu için bu yakıt da YAZILMADI."
            )
            rejected.add(fuel)

    # KOLON KARIŞMASI: kendi referansını tutan ya da teyit edilen yakıt doğru sütundur, yazılır.
    cift = ("Kursunsuz 95", "Motorin")
    gelen = [statistics.median(incoming[fuel]) if len(incoming.get(fuel, ())) >= MIN_SAMPLES_FOR_GATE else None
             for fuel in cift]
    if _karismis(*gelen, *(reference.get(fuel) for fuel in cift)):
        for fuel in cift:
            if sapmalar.get(fuel, 0.0) > supheli_esik and fuel not in teyitli and fuel not in rejected:
                rejected.add(fuel)
                reasons[fuel] = (
                    f"{brand} benzin medyanı {gelen[0]:.2f}, motorin medyanı {gelen[1]:.2f} TL; öbür markalarda "
                    f"{reference[cift[0]]:.2f} ve {reference[cift[1]]:.2f} TL. İki sütun karışmış olabilir; "
                    f"{fuel} YAZILMADI."
                )

    return rejected, reasons


def apply_sanity_gate(
    items: list[dict[str, Any]],
    brand: str,
) -> tuple[list[dict[str, Any]], set[str]]:
    """Şüpheli yakıtları öğelerden çıkarır, alarm açar/kapatır.

    Döner: (filtrelenmiş öğeler, reddedilen yakıtlar). Yakıtı kalmayan öğeler
    tamamen elenir.

    Reddedilen yakıt kümesini ÇAĞIRANA döndürmek şart: `save_to_supabase`
    sonrasında "bu koşuda raporlanmayan yakıtları unknown yap" süpürgesi
    çalışıyor. Kapı bir yakıtı reddettiğinde o yakıt öğelerden düştüğü için
    süpürge onu "raporlanmadı" sayıp mevcut SAĞLAM fiyatları unknown'a
    çeviriyordu — yani kapı, koruması gereken veriyi siliyordu. Çağıran bu
    kümeyi süpürgeden muaf tutar (bkz. db_utils).

    SATIR İÇİ ORAN kuralının tek tük attığı LPG bu kümeye GİRMEZ (süpürülsün
    diye); sistematik durumda ise LPG kümeye eklenir (korunsun diye). Ayrıntı
    için bkz. _gate_lpg_ratio.

    Referans okunamazsa uyarı açılır ve ReferansOkunamadi çağırana çıkar: marka bu
    koşuda yazılmaz, açık çapraz doğrulama alarmı da kapatılmaz.
    """
    # Satır içi oran kontrolü medyan kuralından ÖNCE çalışır: bozuk tek bir
    # satır hem gelen medyanı kirletmesin hem de kapıdan sızmasın.
    items, lpg_systematic = _gate_lpg_ratio(items, brand)
    items = _aykiri_illeri_ayikla(items, brand)

    reference_source = f"sanity_gate_referans:{brand}"
    try:
        rejected, reasons = check_fuel_sanity(items, brand)
    except ReferansOkunamadi as exc:
        message = (
            f"{brand}: diğer markaların fiyatları iki denemede de okunamadı, çapraz "
            f"doğrulama yapılamadı. {brand} bu koşuda YAZILMADI. Hata: {exc}"
        )
        print(f"[WARN] {message}")
        create_system_alert(
            severity="warning", source=reference_source,
            title=f"{brand} fiyatı doğrulanamadı, yazılmadı",
            message=message, metadata={"brand": brand},
        )
        raise
    resolve_system_alerts(source=reference_source)
    source = f"sanity_gate:{brand}"

    def basliklar(yakitlar: Iterable[str]) -> list[str]:
        return [f"{brand} {fuel} çapraz doğrulamayı geçemedi" for fuel in sorted(yakitlar)]

    if rejected:
        medyanlar = {fuel: statistics.median(values) for fuel, values in _incoming_medians(items).items()}
        reddedilen = {fuel: medyanlar[fuel] for fuel in rejected}
        kaynak = _kaynak(brand, items[0].get("veri_kaynagi"))

        def haber_ver(yakitlar: set[str]) -> None:
            for fuel, baslik in zip(sorted(yakitlar), basliklar(yakitlar)):
                print(f"[CRITICAL] {reasons[fuel]}")
                create_system_alert(
                    severity="critical", source=source, title=baslik, message=reasons[fuel],
                    # `_teyit_eden` öbür markaların koşusunda bu kaydı okur.
                    metadata={"brand": brand, "fuel": fuel, "kaynak": kaynak,
                              "gelen_medyan": round(medyanlar[fuel], 2), "an": iso_utc(now_utc())},
                )

        def teyitle_degerlendir() -> tuple[set[str], dict[str, str]]:
            teyitler = _piyasa_teyidi(reddedilen, kaynak)
            for fuel, marka in teyitler.items():
                print(f"[OK] {brand} {fuel} {medyanlar[fuel]:.2f} TL: {marka} de aynı seviyede, piyasa hareketi; yazılıyor.")
            return check_fuel_sanity(items, brand, teyitli=teyitler)

        rejected, reasons = teyitle_degerlendir()
        if rejected:
            # Alarmı aynı anda çalışan öbür botlar okur; onların alarmı da beklenir.
            bildirilen = rejected
            haber_ver(bildirilen)
            time.sleep(TEYIT_BEKLEMESI_SN)
            rejected, reasons = teyitle_degerlendir()
            haber_ver(rejected - bildirilen)
    # Sistematik LPG oranı reddinin alarmını _gate_lpg_ratio kendi kaynağıyla açtı.
    resolve_system_alerts(source=source, except_titles=basliklar(rejected))
    if lpg_systematic:
        rejected.add("LPG")
    if not rejected:
        return items, rejected

    filtered: list[dict[str, Any]] = []
    for item in items:
        prices = {
            fuel: price
            for fuel, price in (item.get("fiyatlar") or {}).items()
            if fuel not in rejected
        }
        if not prices:
            continue
        filtered.append({**item, "fiyatlar": prices})
    return filtered, rejected
