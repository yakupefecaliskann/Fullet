from __future__ import annotations

import statistics
import sys
from collections import Counter, defaultdict
from typing import NamedTuple

from db_utils import (
    OFFICIAL_REGIONAL_SOURCES,
    OFFICIAL_STATION_SOURCES,
    create_system_alert,
    normalize_brand,
    resolve_system_alerts,
    supabase,
)
from freshness import STALE_MAX_HOURS, age_hours
from known_outages import active_outage_for_brand
from models import USER_VISIBLE_STATUSES, is_shown_price
from sayfalama import tum_satirlar

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass

BRANDS = [
    "Shell",
    "TotalEnergies",
    normalize_brand("TP"),
    "Opet",
    "Petrol Ofisi",
    "Aytemiz",
]

# Resmi fiyat kaynağı olmayan, yalnızca konum olarak gösterilen markalar. Fiyat
# satırı ve tazelik kontrolleri bunlara uygulanmaz; istasyon sayısı ve görünürlük
# kontrolleri AYNEN uygulanır (bkz. denetim §G-K4). Shell 10 Kasım 2026'dan B9'a
# (Aralık 2026) kadar buradaydı; fiyatı artık EPDK'dan geliyor (epdk_bot.py). Bir markanın
# kaynağı kapanırsa yeniden buraya eklenir.
LOCATION_ONLY_BRANDS: set[str] = set()

# Aktif istasyon tabanları, canlı sayıların yaklaşık %85'i (20 Aralık 2026
# ölçümü: Shell 1326, TotalEnergies 829, TP 212, Opet 1286, PO 2589, Aytemiz
# 926). Envanter haftada bir yenilenir ve olağan oynaması birkaç istasyondur;
# %15'lik düşüş kırık bir parser ya da yarım kalmış bir koşudur. Eski tabanlar
# (PO 50, Aytemiz 25) gerçek sayının %2-3'üydü ve hiçbir çöküşü yakalamazdı.
MIN_ACTIVE_STATIONS = {
    "Shell": 1100,
    "TotalEnergies": 700,
    normalize_brand("TP"): 180,
    "Opet": 1100,
    "Petrol Ofisi": 2200,
    "Aytemiz": 780,
}

# Her markanın kaynağının gerçekten verdiği yakıtlar. Kapsam kontrolü yalnızca
# bunlara bakar: TotalEnergies, Opet, TP ve Aytemiz kaynakları LPG vermiyor;
# onların LPG'sizliği arıza değildir. Shell'in LPG'si EPDK'da var ama hangi
# istasyonun LPG sattığı bilinmediği için yazılmıyor (bkz. epdk_bot.py).
EXPECTED_FUELS = {
    "Shell": ("Kursunsuz 95", "Motorin"),
    "TotalEnergies": ("Kursunsuz 95", "Motorin"),
    normalize_brand("TP"): ("Kursunsuz 95", "Motorin"),
    "Opet": ("Kursunsuz 95", "Motorin"),
    "Petrol Ofisi": ("Kursunsuz 95", "Motorin", "LPG"),
    "Aytemiz": ("Kursunsuz 95", "Motorin"),
}

# Beklenen her yakıt, aktif istasyonların en az bu payında gösterilebilir
# olmalı. Sağlıklı durumda kapsam %99,9-100 (il fiyatı tüm istasyonlara
# yayılıyor), yani %90'ın altı gürültü değil, gerçek bir kayıptır.
#
# Neden satır sayısı değil kapsam: 12-20 Aralık 2026'da PO'nun 2.586 LPG
# fiyatının tamamı `unknown`daydı ve rapor her koşuda "temiz" dedi. Eski
# MIN_PRICE_ROWS satırları durumuna bakmadan sayıyordu; gösterilmeyen
# satır da eşiği dolduruyordu.
MIN_FUEL_COVERAGE = 0.90

# Bir markanın ülke medyanı, bütün markaların ortancasından bu kadar uzaksa kaynağı
# donmuş ya da bozuk olabilir. Kaynak yanıt verip eski fiyatı döndürürse satırlar
# "fresh" kalır ve tazelik kontrolü bunu görmez. Olağan fark 0,13 TL (19 Aralık
# 2026), en küçük gerçek zam 0,80 TL'dir.
MAX_SEVIYE_FARKI_TL = 1.0
# Karşılaştırma için gereken en az marka: EPDK'nın iki markası birlikte donsa da
# ortanca sağlam markalarda kalmalı. LPG'yi yalnızca PO veriyor.
MIN_KIYAS_MARKASI = 5

# Tek tanım kaynağı: scraper/freshness.py (yol haritası S0-4).
MAX_PRICE_AGE_HOURS = STALE_MAX_HOURS
VERIFIED_SOURCES = OFFICIAL_REGIONAL_SOURCES | OFFICIAL_STATION_SOURCES



class ReportWarning(NamedTuple):
    """Raporun bir uyarısı. Marka ve tür alarmın kimliğidir: aynı markanın ikinci,
    daha ağır sorunu açık alarmın altında kalmaz, kendi alarmını açar."""

    brand: str
    kind: str
    message: str
    # False: alarm açılır ama rapor kırmızı bitmez.
    blocks: bool = True

    @property
    def title(self) -> str:
        return f"{self.brand}: {self.kind}"


def _chunks(items, size=200):
    for index in range(0, len(items), size):
        yield items[index:index + size]


def _select_brand_stations(brand):
    assert supabase is not None
    return tum_satirlar(
        lambda: supabase.table("istasyonlar")
        .select("id,marka,il,aktif,veri_kaynagi,visibility_status")
        .eq("marka", brand)
    )


def _select_prices(station_ids):
    assert supabase is not None
    prices = []
    for batch in _chunks(station_ids):
        prices.extend(
            supabase.table("fiyatlar")
            .select(
                "istasyon_id,yakit_tipi,fiyat,son_guncelleme,son_dogrulama,"
                "price_status"
            )
            .in_("istasyon_id", batch)
            .execute()
            .data
            or []
        )
    return prices


def _fuel_coverage_warnings(brand, active, prices):
    """Beklenen yakıtı kullanıcıya gösterilen istasyon payı düşükse uyarır."""
    if not active:
        return []
    shown_stations = {}
    for row in prices:
        if is_shown_price(row):
            shown_stations.setdefault(row.get("yakit_tipi"), set()).add(row.get("istasyon_id"))
    warnings = []
    for fuel in EXPECTED_FUELS.get(brand, ()):
        covered = len(shown_stations.get(fuel, ()))
        coverage = covered / len(active)
        if coverage < MIN_FUEL_COVERAGE:
            warnings.append(ReportWarning(
                brand, f"{fuel} çoğu istasyonda gösterilmiyor",
                f"{brand}: {fuel} price shown on too few stations "
                f"({covered}/{len(active)}, {coverage:.1%} < {MIN_FUEL_COVERAGE:.0%})",
            ))
    return warnings


def _seviye_uyarilari(medyanlar):
    """`medyanlar[yakit][marka]`: fiyatı piyasa seviyesinden kopan markaları uyarır.

    Raporu kırmızıya çevirmez: markalar zammı en çok 37 saat arayla uyguluyor ve o
    arada fark gerçektir. Seviye yakınlaşınca alarm sonraki raporda kapanır.
    """
    uyarilar = []
    for yakit, markalar in medyanlar.items():
        if len(markalar) < MIN_KIYAS_MARKASI:
            continue
        alt, ust = statistics.median_low(markalar.values()), statistics.median_high(markalar.values())
        if ust - alt > MAX_SEVIYE_FARKI_TL:  # zammı markaların yarısı aldı: hangi yarının doğru olduğu belirsiz
            continue
        piyasa = (alt + ust) / 2
        for marka, fiyat in markalar.items():
            if abs(fiyat - piyasa) > MAX_SEVIYE_FARKI_TL:
                uyarilar.append(ReportWarning(
                    marka, f"{yakit} piyasadan kopuk",
                    f"{marka}: {yakit} median {fiyat:.2f} TL, market {piyasa:.2f} TL "
                    f"(> {MAX_SEVIYE_FARKI_TL:.2f} TL apart; source may be frozen)",
                    blocks=False,
                ))
    return uyarilar


def _age_text(value):
    hours = age_hours(value)
    if hours is None:
        return "-"
    whole_hours = int(hours)
    if whole_hours < 1:
        return "<1h"
    if whole_hours < 24:
        return f"{whole_hours}h"
    return f"{whole_hours // 24}d"


def main() -> int:
    if supabase is None:
        print("[FAIL] Supabase env values are missing.")
        return 1

    print("Fullet live data report")
    print("=" * 85)
    # "Shown" ilk sütun ve kasıtlı: raporu okuyan kişinin güvenmesi gereken
    # sayı budur. "Active" veritabanı gerçeğini, "Shown" KULLANICI gerçeğini
    # söyler ve ikisi ayrışabilir (bkz. USER_VISIBLE_STATUSES).
    print(
        f"{'Brand':<20} {'Shown':>6} {'Active':>6} {'Total':>6} {'Prices':>7} "
        f"{'City':>4} {'Fuels':<22} {'Latest':>7}"
    )
    print("-" * 85)

    total_active = 0
    total_visible = 0
    total_prices = 0
    warnings = []
    medyanlar = defaultdict(dict)

    for brand in BRANDS:
        stations = _select_brand_stations(brand)
        active = [row for row in stations if row.get("aktif") is True]
        visible = [
            row for row in active
            if (row.get("visibility_status") or "") in USER_VISIBLE_STATUSES
        ]
        prices = _select_prices([row["id"] for row in active])

        def warn(kind, detail):
            warnings.append(ReportWarning(brand, kind, f"{brand}: {detail}"))

        # "Prices" ve "Fuels" sütunları yalnızca GÖSTERİLEN satırları sayar.
        # Tüm satırları saydıklarında PO'nun tamamı `unknown` olan LPG'si
        # tabloda "LPG:2586" görünüyordu (Aralık 2026).
        shown_prices = [row for row in prices if is_shown_price(row)]
        fuels = Counter(row.get("yakit_tipi") for row in shown_prices)
        for fuel in fuels:
            medyanlar[fuel][brand] = statistics.median(
                float(row["fiyat"]) for row in shown_prices if row.get("yakit_tipi") == fuel
            )
        # Tazelik `son_dogrulama`'ya bakar, `son_guncelleme`'ye DEĞİL:
        # birincisi her başarılı kazımada, ikincisi yalnızca fiyat
        # değiştiğinde ilerler (bkz. freshness.py). Bu ayrım S0-4'te
        # getirildi ama burası atlanmıştı; zam gelmeyen her 48 saatte
        # rapor sahte "stale price data" alarmı üretiyordu.
        # `or` geri düşüşü: doğrulama izi olmayan eski satırlar için.
        latest = max(
            [
                row.get("son_dogrulama") or row.get("son_guncelleme")
                for row in prices
                if row.get("son_dogrulama") or row.get("son_guncelleme")
            ],
            default=None,
        )
        active_cities = len({row.get("il") for row in active if row.get("il")})
        total_active += len(active)
        total_visible += len(visible)
        total_prices += len(shown_prices)

        if not active:
            warn("aktif istasyon yok", "no active stations")
        # Tam karartma: marka veritabanında duruyor ama kullanıcı TEK BİR
        # istasyonunu bile göremiyor. Shell'in 9 Eylül'den beri içinde olduğu
        # durum tam olarak bu ve hiçbir sinyal bunu söylemiyordu.
        #
        # KISMİ karartma kasıtlı olarak uyarı ÜRETMİYOR: tek tek istasyonların
        # fiyatını kaybedip gizlenmesi olağan dalgalanma: her koşuda uyarı
        # basmak S0-4'teki sahte "stale" gürültüsünü yeniden kurardı. Kısmi
        # fark "Shown" sütununda ve alttaki toplamda zaten görünüyor.
        elif not visible:
            warn(
                "hiçbir istasyon görünmüyor",
                f"no user-visible stations ({len(active)} active, all hidden by visibility_status)",
            )
        price_checked = brand not in LOCATION_ONLY_BRANDS
        if price_checked and latest is None:
            warn("fiyat zamanı yok", "no price update timestamp")
        if len(active) < MIN_ACTIVE_STATIONS.get(brand, 1):
            warn(
                "istasyon sayısı düşük",
                f"active station count too low ({len(active)} < {MIN_ACTIVE_STATIONS[brand]})",
            )
        if price_checked:
            warnings.extend(_fuel_coverage_warnings(brand, active, prices))
        latest_age = age_hours(latest)
        if price_checked and latest_age is not None and latest_age > MAX_PRICE_AGE_HOURS:
            warn("fiyatlar bayat", f"stale price data ({_age_text(latest)} > {MAX_PRICE_AGE_HOURS}h)")
        unverified_sources = sorted({
            row.get("veri_kaynagi") or ""
            for row in active
            if (row.get("veri_kaynagi") or "") not in VERIFIED_SOURCES
        })
        if unverified_sources:
            preview = ", ".join(source or "(empty)" for source in unverified_sources[:3])
            warn("istasyon kaynağı tanınmıyor", f"unverified active station source ({preview})")

        fuel_text = ", ".join(
            f"{fuel}:{count}"
            for fuel, count in sorted(fuels.items())
            if fuel
        )
        print(
            f"{brand:<20} {len(visible):>6} {len(active):>6} {len(stations):>6} "
            f"{len(shown_prices):>7} {active_cities:>4} {fuel_text[:22]:<22} "
            f"{_age_text(latest):>7}"
        )

    warnings.extend(_seviye_uyarilari(medyanlar))

    print("-" * 85)
    print(f"User-visible stations: {total_visible}")
    print(f"Total active stations: {total_active}")
    print(f"Total shown prices: {total_prices}")
    if total_active != total_visible:
        hidden_total = total_active - total_visible
        share = (hidden_total / total_active * 100) if total_active else 0.0
        share_text = f"{share:.1f}".replace(".", ",")  # TR ondalık ayracı
        print(
            f"  -> {hidden_total} aktif istasyon KULLANICIYA GÖRÜNMÜYOR "
            f"(envanterin %{share_text}'si; visibility_status != visible)"
        )

    # --- Kabul edilmiş kaynak arızaları --------------------------------------
    # Kaynağı ölmüş bir markanın verisi elbette bayatlar; bunu her 6 saatte bir
    # kırmızıya çevirmek yeni bir bilgi taşımaz, sadece raporun kırmızısını
    # anlamsızlaştırır. Uyarı BASILIR ve alarmı AÇIK KALIR — yalnızca çıkış
    # kodunu tek başına belirlemez. Kaydın süresi dolduğunda (known_outages.py)
    # bu ayrıcalık kendiliğinden biter ve marka yeniden bloklayıcı olur.
    acknowledged = []
    blocking = []
    informational = [warning for warning in warnings if not warning.blocks]
    for warning in warnings:
        if not warning.blocks:
            continue
        outage = active_outage_for_brand(warning.brand)
        (acknowledged if outage else blocking).append((warning, outage))

    # Bu koşuda verilmeyen bütün uyarıların alarmı kapanır; süren sorunların alarmı
    # açık kalır (kapanıp yeniden açılsaydı her koşuda Discord'a mesaj giderdi).
    resolve_system_alerts(
        source="ops_report", except_titles=[warning.title for warning in warnings]
    )

    if warnings:
        print("\nWarnings")
        for warning in [w for w, _ in blocking] + informational:
            print(f"[WARN] {warning.message}")
            create_system_alert(
                severity="warning",
                source="ops_report",
                title=warning.title,
                message=warning.message,
                metadata={"report": "live_data"},
            )
        for warning, outage in acknowledged:
            print(f"[BILINEN-ARIZA] {warning.message} — {outage.describe()}")
            create_system_alert(
                severity="warning",
                source="ops_report",
                title=warning.title,
                message=f"{warning.message} ({outage.describe()}; {outage.url})",
                metadata={
                    "report": "live_data",
                    "known_outage": True,
                    "review_by": outage.review_by.isoformat(),
                },
            )
        if blocking:
            return 1
        print(
            "\n[OK] Bloklayıcı uyarı yok; kalanlar known_outages.py'de kayıtlı ve gözden "
            "geçirme tarihi henüz gelmedi ya da yalnızca bilgi (piyasadan kopuk fiyat)."
        )
        return 0

    # NOT: bot:* kaynaklı alarmlar burada KAPATILMAZ. Rapor istasyon/fiyat
    # SAYILARINA bakar, botun son koşusunun gerçekten başarılı olup olmadığına
    # değil — o alarmları yalnızca botun kendi başarılı koşusu kapatır
    # (run_all_bots.run_bot_with_retries). Eski "tolere edilen Shell" döneminden
    # kalan kör resolve satırları kalıcı Shell arızasını görünmez kılıyordu
    # (yol haritası S3-1).
    print("\n[OK] Live data operations report is clean.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
