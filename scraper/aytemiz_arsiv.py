"""Aytemiz'in kendi sitesindeki fiyat arşivi: ilçe ilçe benzin, motorin ve LPG.

Site 2 Ocak 2027'de "Benzin Fiyatları" ve "LPG Fiyatları" sayfalarında aylar öncesinin
fiyatını gösterdi (benzin 64,79 TL; geçerli fiyat 79 TL civarıydı), arşivi ise günceldi.
LPG hep buradan okunur (lpg_siteleri), akaryakıt sayfa bayatken (aytemiz_bot).
"""
from __future__ import annotations

import html
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Iterable

from http_utils import build_session, yaniti_denetle

SAYFA = "https://www.aytemiz.com.tr/akaryakit-fiyatlari/arsiv-fiyat-listesi"
SORGU = "https://www.aytemiz.com.tr/api/archive/prices"
# Sayfanın kendi kodunun gösterdiği alanlar.
BENZIN, MOTORIN, LPG = "Price1", "Price3", "Price10"
ANKARA = "6"  # sitenin kendi il numarası; plakayla her ilde aynı değil
# Arşive fiyat değiştikçe gün ekleniyor; Aralık 2026'da en uzun ara 7 gündü.
MAX_LISTE_YASI = timedelta(days=35)
ZAMAN_ASIMI = (5, 20)
ES_ZAMANLI = 3
TSI = timezone(timedelta(hours=3))

OTURUM = build_session(total_retries=1)


def secenekler(sayfa: str, secim: str) -> list[tuple[str, str]]:
    """`secim` adlı/kimlikli listenin (değer, ad) seçenekleri; liste yoksa ValueError."""
    kutu = re.search(rf'<select[^>]*\b(?:id|name)="?{secim}\b.*?</select>', sayfa, re.S)
    if not kutu:
        raise ValueError(f"sayfada {secim} listesi yok")
    return [(deger, html.unescape(ad).strip())
            for deger, ad in re.findall(r'<option value="?([\w-]+)"?[^>]*>([^<]*)', kutu.group(0))]


def hepsini_sor(sor: Callable[[str], Any], kodlar: Iterable[str]) -> list[Any]:
    """İlk hatada kalanlar sorulmaz: çağıranın yedeği var."""
    with ThreadPoolExecutor(ES_ZAMANLI) as havuz:
        isler = [havuz.submit(sor, kod) for kod in kodlar]
        try:
            return [is_.result() for is_ in isler]
        except Exception:
            havuz.shutdown(cancel_futures=True)
            raise


def _al(adres: str, **secenekler_: Any) -> Any:
    yanit = OTURUM.get(adres, timeout=ZAMAN_ASIMI, **secenekler_)
    yaniti_denetle(yanit)
    return yanit


def oku(iller: Iterable[str] = (), liste: str = "ddlDatePompa") -> list[dict[str, Any]]:
    """En yeni günün ilçe satırları; `iller` boşsa bütün iller. Arşiv bayatsa ValueError."""
    sayfa = _al(SAYFA).text
    bugun = datetime.now(TSI).date()
    gunler = [date.fromisoformat(deger) for deger, _ in secenekler(sayfa, rf"ContentPlaceHolder1_\w*{liste}")]
    gun = max((gun for gun in gunler if gun <= bugun), default=date.min)
    if bugun - gun > MAX_LISTE_YASI:
        raise ValueError(f"Aytemiz arşivinin en yeni günü {gun}, güncel sayılmadı")
    kodlar = iller or [kod for kod, _ in secenekler(sayfa, r"ContentPlaceHolder1_\w*selCities")]
    return [satir for satirlar in hepsini_sor(
        lambda kod: _al(SORGU, params={"date": gun.isoformat(), "cityId": kod}).json(), kodlar) for satir in satirlar]
