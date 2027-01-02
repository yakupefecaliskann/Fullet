"""Shell, Aytemiz ve TotalEnergies istasyonlarının il LPG fiyatı, dağıtıcıların kendi sitelerinden.

epdk_lpg bunları önce okur, okunamayan markayı EPDK'dan tamamlar. 2 Ocak 2027 ölçümü, EPDK
tarifesiyle: Aytemiz 79/79, Milangaz 79/79 il birebir; Shell 80 ilin 77'si birebir, en büyük
fark 27 kuruş. Üçü de GitHub sunucularından açılıyor.

- Shell: fiyat botunun okuduğu listede LPG de var (tek istek).
- Aytemiz: fiyat arşivi (aytemiz_arsiv.py, il başına bir istek). Sitenin "LPG Fiyatları" sayfası
  KULLANILMAZ: aynı gün Adana için 32,33 TL gösteriyordu, geçerli fiyat 46,98'di.
- TotalEnergies istasyonlarında Milangaz satılır (bkz. epdk_lpg): Milangaz'ın "LPG ve Otogaz
  İl Tavan Fiyatları" sayfasının sorgusu (il başına bir istek).

Her okuyucu bölge kodu (epdk_bot.BOLGE_KODLARI) → TL/litre döndürür; hata çağırana çıkar.
"""
from __future__ import annotations

import statistics
from typing import Any, Callable, Iterable

import aytemiz_arsiv
import shell_bot
from aytemiz_arsiv import hepsini_sor, secenekler
from config import ISTANBUL_REGION_DISTRICTS
from http_utils import build_session, yaniti_denetle
from il_adlari import IL_KODLARI
from normalization import normalize_city

MILANGAZ_SAYFA = "https://milangaz.com.tr/otogaz/lpg-ve-otogaz-il-tavan-fiyatlari/"
MILANGAZ_SORGU = "https://milangaz.com.tr/wp-admin/admin-ajax.php"
MILANGAZ_URUN = "OTOGAZ LPG"
ISTANBUL_KODLARI = {"ANADOLU": "341", "AVRUPA": "342"}

_OTURUM = build_session(total_retries=1)


def bolge_kodu(il: str | None, ilce: str | None) -> str | None:
    """İlin plakası; İstanbul'da ilçenin yakası. Yakası bilinmeyen ilçe None."""
    il, ilce = normalize_city(il), normalize_city(ilce)
    if il != "ISTANBUL":
        return IL_KODLARI.get(il or "")
    return next((ISTANBUL_KODLARI[yaka] for yaka, ilceler in ISTANBUL_REGION_DISTRICTS.items() if ilce in ilceler),
                None)


def _bolge_ortancalari(satirlar: Iterable[tuple[str | None, str | None, float | None]]) -> dict[str, float]:
    bolgeler: dict[str, list[float]] = {}
    for il, ilce, fiyat in satirlar:
        kod = bolge_kodu(il, ilce)
        if kod and fiyat:
            bolgeler.setdefault(kod, []).append(float(fiyat))
    return {kod: round(statistics.median_low(fiyatlar), 2) for kod, fiyatlar in bolgeler.items()}


def _yanit(istek: Callable[..., Any], adres: str, **secenekler: Any) -> Any:
    yanit = istek(adres, timeout=aytemiz_arsiv.ZAMAN_ASIMI, **secenekler)
    yaniti_denetle(yanit)
    return yanit


def shell() -> dict[str, float]:
    return _bolge_ortancalari((s["il"], s["ilce"], s["fiyatlar"].get("LPG")) for s in shell_bot.listeyi_oku())


def aytemiz() -> dict[str, float]:
    return _bolge_ortancalari((satir["City"], satir["County"], satir.get(aytemiz_arsiv.LPG))
                              for satir in aytemiz_arsiv.oku(liste="ddlLpg"))


def milangaz() -> dict[str, float]:
    iller = dict(secenekler(_yanit(_OTURUM.get, MILANGAZ_SAYFA).text, "il"))

    def sor(kod: str) -> tuple[str | None, float | None]:
        urunler = _yanit(_OTURUM.post, MILANGAZ_SORGU,
                         data={"action": "get_city_code", "city_code": kod, "city_type": "AUTOGAS"}).json()
        fiyat = next((urun["price"]["value"] for urun in urunler if urun["productName"] == MILANGAZ_URUN), None)
        il, _, yaka = iller[kod].partition("-")  # "İSTANBUL-ANADOLU"
        return (ISTANBUL_KODLARI.get(normalize_city(yaka)) if yaka else IL_KODLARI.get(normalize_city(il))), fiyat

    return {kod: round(float(fiyat), 2) for kod, fiyat in hepsini_sor(sor, iller) if kod and fiyat}


SITELER: dict[str, Callable[[], dict[str, float]]] = {
    "Shell": shell, "Aytemiz": aytemiz, "TotalEnergies": milangaz}


def oku(siteler: dict[str, Callable[[], dict[str, float]]] = SITELER) -> dict[str, dict[str, float]]:
    """Bölge kodu → {marka: fiyat}. Okunamayan marka uyarıyla atlanır, öbürlerini durdurmaz."""
    bolgeler: dict[str, dict[str, float]] = {}
    for marka, sor in siteler.items():
        try:
            fiyatlar = sor()
        except Exception as exc:  # ağ, ret ya da değişen sayfa: marka EPDK'dan tamamlanır
            print(f"[WARN] {marka} LPG'si dağıtıcının sitesinden okunamadı: {exc}")
            continue
        print(f"[INFO] {marka} LPG'si dağıtıcının sitesinden: {len(fiyatlar)} bölge.")
        for kod, fiyat in fiyatlar.items():
            bolgeler.setdefault(kod, {})[marka] = fiyat
    return bolgeler
