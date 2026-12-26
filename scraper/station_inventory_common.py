"""Alti istasyon botunun ortak son adimi: suz, yaz, listeyi denetle.

Dort suzgecin her biri canli veride olculmus bir arizaya karsidir:

1. KARANTINA BANDI — envanter yazma yolu 75 m icindekini "ayni istasyon"
   sayip GUNCELLER, disindakini EKLER. Bu ikili karar yetmiyor: canlida
   75 m - 1 km bandinda, eski kaydin koordinati kaba oldugu icin eslesmeyen
   ama aslinda AYNI olan istasyonlar var (82 m'de 'Opet Isparta Merkez').
   Korlemesine eklemek kopya uretir. 75 m yaricapini buyutmek ise
   ProximityIdentityTest'in korudugu ayrimi bozar ("YAGLI BATI"/"YAGLI DOGU"
   gibi yol ayriminin iki yanindaki AYRI istasyonlar). Cozum: belirsiz bandi
   hic yazmamak.

2. IL DOGRULAMASI — kaynagin il alani her zaman il degil. Opet API'sinde
   3 kayitta cadde/ilce adi vardi ("TAYAKADIN YASSIOREN CADDE"). Boyle bir
   kayit hicbir il eslesmesine giremez, fiyat alamaz ve sonsuza kadar
   `hidden` kalir — sessiz cop kayit.

3. ISTANBUL ILCE DOGRULAMASI — fiyat yolu Istanbul'u ANADOLU/AVRUPA
   bolgelerine ayirir. Bu iki listenin disinda kalan ilce (canlida "MERKEZ")
   hicbir bolgeye giremez ve dogrudan eslesmeyle fiyat almaz (bolgesel yolda
   yalnizca il yedeginden iki yakanin medyanini alir). (21 Ara 2026'ya kadar
   fiyat yolu boyle kayitlari her kosuda pasife de cekiyordu; o adim kaldirildi,
   bkz. test_regional_save_integration.FiyatYoluIstasyonKapatmazTest.)

4. KONUM DOGRULAMASI (27 Aralik 2026) — kaynagin koordinati baska ile dusebiliyor
   (canlida 6 kayit; ör. Tunceli Valilik istasyonu Elazig'da). Boyle kayit haritada
   yanlis yerde, yanlis ilin fiyatiyla durur; yazilmaz.

Ayrica `listeyi_denetle` markanin listesinden dusen istasyonu izler: iki hafta
ust uste listede yoksa kapanmis sayilir ve gizlenir. Hicbir kayit silinmez;
listeye donen istasyon kendiliginden acilir. Elle gizlenende yalnizca
`kapanma_tarihi` doludur; ona bu kural dokunmaz.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable

from config import ISTANBUL_REGION_DISTRICTS, is_dry_run, is_write_allowed, supabase
from db_utils import finish_bot_run, save_station_inventory_to_supabase
from freshness import parse_timestamp
from matching import StationProximityIndex, _haversine, station_coordinates
from normalization import PROVINCES, clean_text, normalize_city, normalize_province, parse_coordinate
from sayfalama import tum_satirlar
from telemetry import create_system_alert, resolve_system_alerts

# Karantina bandinin ALT siniri envanter yazma yolunun yaricapiyla AYNI
# olmali (matching.STATION_MATCH_RADIUS_METERS = 75 m). Ayrisirlarsa arada
# yazilmayan bir bosluk kalir ve supheli kayit sessizce eklenir.
KARANTINA_ALT_KM = 0.075
KARANTINA_UST_KM = 1.0

# Kendi ilindeki en yakin istasyon bu kadar uzakta VE baska ildeki en yakin
# istasyondan bu kat uzaksa koordinat yanlistir. Olculdu (26 Aralik 2026, 7.168
# kayit): yanlis 6 kayitta oran 6 ve uzeri, dogru kayitlarda en cok 3,8.
IL_DISI_KM = 40.0
IL_DISI_KAT = 5.0

# Liste her pazar okunur; ayni gun ikinci kosu ikinci hafta sayilmaz.
KAPANMA_SURESI = timedelta(days=6)
# Markanin istasyonlarinin bundan azi listede bulunursa liste eksik sayilir.
EN_AZ_LISTE_ORANI = 0.9
# Bir kosuda bundan cok istasyon kapanirsa alarm acilir; gizleme durmaz, geri alinabilir.
OLAGAN_KAPANMA = 15

ALARM_KAYNAGI = "istasyon_listesi"
ALARM_BASLIGI = "{}: istasyon listesi beklenenden farklı"

ISTANBUL_ILCELERI = frozenset(
    ilce for bolge in ISTANBUL_REGION_DISTRICTS.values() for ilce in bolge
)


def gecerli_konum(il_ham: Any, ilce_ham: Any) -> bool:
    """Il 81 il listesinde mi? Istanbul ise ilce taniniyor mu?"""
    il = normalize_province(il_ham)
    if il not in PROVINCES:
        return False
    if il == "ISTANBUL" and normalize_city(ilce_ham) not in ISTANBUL_ILCELERI:
        return False
    return True


def yakinlik_indeksleri(
    live_points: Iterable[tuple[float, float]], brand: str
) -> tuple[StationProximityIndex, StationProximityIndex]:
    """(75 m indeksi, 1 km indeksi)."""
    near = StationProximityIndex(radius_meters=KARANTINA_ALT_KM * 1000)
    far = StationProximityIndex(radius_meters=KARANTINA_UST_KM * 1000)
    for latitude, longitude in live_points:
        near.add(brand, latitude, longitude, "x")
        far.add(brand, latitude, longitude, "x")
    return near, far


def karantinada_mi(
    near: StationProximityIndex,
    far: StationProximityIndex,
    brand: str,
    latitude: float,
    longitude: float,
) -> bool:
    """Kayit belirsiz bantta mi? True ise YAZILMAMALI.

    <75 m  -> False (ayni istasyon, yazma yolu gunceller)
    75m-1km -> True  (belirsiz, karantina)
    >1 km  -> False (kesinlikle yeni istasyon)
    """
    if near.find(brand, latitude, longitude):
        return False
    return far.find(brand, latitude, longitude) is not None


def en_yakin_metre(
    live_points: list[tuple[float, float]], latitude: float, longitude: float
) -> float:
    """Raporlama icin en yakin canli kayda mesafe (metre)."""
    if not live_points:
        return float("inf")
    return min(
        _haversine(latitude, longitude, lat, lon) * 1000 for lat, lon in live_points
    )


def _en_yakin_km(nokta: tuple[float, float], satirlar: Iterable[dict[str, Any]]) -> float:
    return min((_haversine(*nokta, *station_coordinates(satir)) for satir in satirlar), default=float("inf"))


def konumu_tutanlar(
    kayitlar: list[dict[str, Any]], marka: str, canli: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Koordinati baska ilin icine dusen kayitlari ayiklar.

    Ayiklanan kayit listede yokmus gibi islenir: yazilmaz ve bizdeki kopyasi da
    `listeyi_denetle` ile gizlenir. Marka konumu duzeltince kendiliginden acilir.
    """
    ile_gore: dict[str, list[dict[str, Any]]] = {}
    for satir in canli:
        ile_gore.setdefault(normalize_province(satir["il"]), []).append(satir)

    tutan, tutmayan = [], []
    for kayit in kayitlar:
        nokta, il = station_coordinates(kayit), normalize_province(kayit.get("il"))
        yanlis_ilde = False
        if nokta is not None:
            # Kaydin bizdeki kopyasi (ayni marka, 1 km icinde) kendine komsu sayilmaz.
            komsular = [satir for satir in ile_gore.get(il, ())
                        if satir["marka"] != marka or _en_yakin_km(nokta, [satir]) > KARANTINA_UST_KM]
            kendi_ilinde = _en_yakin_km(nokta, komsular)
            if komsular and kendi_ilinde > IL_DISI_KM:
                baska_ilde = min(_en_yakin_km(nokta, satirlar) for diger, satirlar in ile_gore.items() if diger != il)
                yanlis_ilde = kendi_ilinde > IL_DISI_KAT * baska_ilde
        (tutmayan if yanlis_ilde else tutan).append(kayit)

    if tutmayan:
        print(f"[KONUM] {len(tutmayan)} kayit YAZILMADI (koordinati baska ilde):")
        for kayit in tutmayan[:8]:
            print(f"           {str(kayit.get('istasyon_adi'))[:42]!r} ({kayit.get('il')}) "
                  f"{kayit.get('enlem')},{kayit.get('boylam')}")
    return tutan


def rapor_yaz(bozuk_il: list, karantina: list) -> None:
    """Iki suzgecin sonucunu tek bicimde bastirir."""
    if bozuk_il:
        print(f"[BOZUK IL] {len(bozuk_il)} kayit YAZILMADI (il alani 81 il "
              f"listesinde degil veya Istanbul ilcesi taninmiyor; fiyat "
              f"eslesmesine giremez, cop kayit olurdu):")
        for il, ilce, isim in bozuk_il[:5]:
            print(f"           il={str(il)[:30]!r} ilce={str(ilce)[:18]!r} "
                  f"{str(isim)[:32]!r}")
        if len(bozuk_il) > 5:
            print(f"           ... ve {len(bozuk_il) - 5} kayit daha")

    if karantina:
        print(f"[KARANTINA] {len(karantina)} supheli kayit YAZILMADI "
              f"({KARANTINA_ALT_KM * 1000:.0f}-{KARANTINA_UST_KM * 1000:.0f} m "
              f"bandinda mevcut bir kayda yakin). Zenginlestirme adayi.")
        for mesafe, isim, il in sorted(karantina)[:8]:
            print(f"             {mesafe:6.0f} m  {str(isim)[:42]!r} ({il})")
        if len(karantina) > 8:
            print(f"             ... ve {len(karantina) - 8} kayit daha")


def _canli_istasyonlar() -> list[dict[str, Any]]:
    """Butun markalarin aktif ve konumu olan istasyonlari."""
    if supabase is None:
        return []
    satirlar = tum_satirlar(
        lambda: supabase.table("istasyonlar")
        .select("id,marka,isim,il,enlem,boylam,listede_yok_ilk,kapanma_tarihi")
        .eq("aktif", True)
    )
    return [satir for satir in satirlar if station_coordinates(satir) is not None]


def suzgecten_gecir(
    kayitlar: Iterable[dict[str, Any]], marka: str, canli: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], int]:
    """Kaynaktan gelen kayitlara il ve karantina suzgecini uygular; (yazilacaklar, elenen) doner.

    Kaynagin kendi tam kopyalari sessizce elenir: ayni (isim, il, ilce, adres)
    dortlusunu `unique_isim_ilce_adres` kisiti reddeder ve TUM parti yazilmaz.
    """
    marka_noktalari = [station_coordinates(satir) for satir in canli if satir["marka"] == marka]
    yakin, uzak = yakinlik_indeksleri(marka_noktalari, marka)
    yazilacak, karantina, bozuk_il = [], [], []
    gorulen = set()
    for kayit in kayitlar:
        enlem = parse_coordinate(kayit.get("enlem"), latitude=True)
        boylam = parse_coordinate(kayit.get("boylam"), latitude=False)
        if enlem is None or boylam is None:
            continue

        isim, il, ilce = kayit.get("istasyon_adi"), kayit.get("il"), kayit.get("ilce")
        kimlik = tuple(str(alan or "").strip().casefold() for alan in (isim, il, ilce, kayit.get("adres")))
        if kimlik in gorulen:
            continue
        gorulen.add(kimlik)

        if not gecerli_konum(il, ilce):
            bozuk_il.append((il, ilce, isim))
        elif karantinada_mi(yakin, uzak, marka, enlem, boylam):
            karantina.append((en_yakin_metre(marka_noktalari, enlem, boylam), isim, il))
        else:
            yazilacak.append({**kayit, "enlem": enlem, "boylam": boylam})

    rapor_yaz(bozuk_il, karantina)
    return yazilacak, len(karantina) + len(bozuk_il)


def _ad_anahtari(il: Any, isim: Any) -> tuple[str, str]:
    return normalize_province(il), clean_text(isim).casefold()


def _liste_alarmi(yazilir: bool, marka: str, mesaj: str) -> None:
    print(f"[WARN] {marka}: {mesaj}")
    if yazilir:
        create_system_alert(severity="warning", source=ALARM_KAYNAGI, title=ALARM_BASLIGI.format(marka), message=mesaj)


def listeyi_denetle(kayitlar: Iterable[dict[str, Any]], marka: str, canli: list[dict[str, Any]]) -> None:
    """Markanin listesinde olmayan istasyonlari isaretler, ikinci haftada kapanmis sayar.

    Eslesme 1 km ile yapilir: eski kayitlarin koordinati kaba olabilir. Kaynakta
    konumu bos gelen kayit il ve adiyla eslesir. Kapanma
    karari `kapanma_tarihi`dir; gorunurlugu veritabanindaki saatlik is degistirir
    (database/auto_price_staleness.sql, JOB 5).
    """
    noktalar, konumsuz = [], set()
    for kayit in kayitlar:
        if (nokta := station_coordinates(kayit)) is not None:
            noktalar.append(nokta)
        else:
            konumsuz.add(_ad_anahtari(kayit.get("il"), kayit.get("istasyon_adi")))
    _, liste = yakinlik_indeksleri(noktalar, marka)
    istasyonlar = [satir for satir in canli if satir["marka"] == marka]
    var = [satir for satir in istasyonlar if liste.find(marka, *station_coordinates(satir))
           or _ad_anahtari(satir["il"], satir["isim"]) in konumsuz]
    var_idleri = {satir["id"] for satir in var}
    yok = [satir for satir in istasyonlar if satir["id"] not in var_idleri]
    acik_yok = [satir for satir in yok if not satir["kapanma_tarihi"]]
    yazilir = is_write_allowed() and not is_dry_run()
    if len(var) < EN_AZ_LISTE_ORANI * (len(var) + len(acik_yok)):
        _liste_alarmi(yazilir, marka, f"İstasyonların yalnızca {len(var)}/{len(var) + len(acik_yok)} kadarı markanın listesinde. "
                             "Liste eksik sayıldı, hiçbir istasyon işaretlenmedi.")
        return

    simdi = datetime.now(timezone.utc)
    donen = [satir["id"] for satir in var if satir["listede_yok_ilk"]]
    yeni_yok = [satir["id"] for satir in acik_yok if not satir["listede_yok_ilk"]]
    kapanan = [satir["id"] for satir in acik_yok if satir["listede_yok_ilk"]
               and simdi - parse_timestamp(satir["listede_yok_ilk"]) >= KAPANMA_SURESI]
    print(f"[LISTE] {marka}: {len(var)} istasyon listede, {len(yeni_yok)} istasyon ilk kez yok, "
          f"{len(kapanan)} istasyon kapandi, {len(donen)} istasyon geri dondu.")
    if not yazilir:
        return
    if len(kapanan) > OLAGAN_KAPANMA:
        _liste_alarmi(yazilir, marka, f"Tek koşuda {len(kapanan)} istasyon kapanmış sayılıp gizlendi. "
                             "Marka listesi eksikse geri alma: BACKEND_RUNBOOK 7.1.2.")
    else:
        resolve_system_alerts(source=ALARM_KAYNAGI, title=ALARM_BASLIGI.format(marka))
    for idler, degisen in ((donen, {"listede_yok_ilk": None, "kapanma_tarihi": None}),
                           (yeni_yok, {"listede_yok_ilk": simdi.isoformat()}),
                           (kapanan, {"kapanma_tarihi": simdi.isoformat()})):
        for bas in range(0, len(idler), 100):
            supabase.table("istasyonlar").update(degisen).in_("id", idler[bas:bas + 100]).execute()


def envanteri_isle(kayitlar: list[dict[str, Any]], marka: str, betik: str) -> int:
    """Istasyon botlarinin ortak son adimi: suz, yaz, listeyi denetle; cikis kodunu doner."""
    canli = _canli_istasyonlar()
    kayitlar = konumu_tutanlar(kayitlar, marka, canli)
    yazilacak, elenen = suzgecten_gecir(kayitlar, marka, canli)
    print(f"[INFO] {marka}: kaynakta {len(kayitlar)} istasyon, yazilacak {len(yazilacak)}, elenen {elenen}.")
    ozet = save_station_inventory_to_supabase(yazilacak, default_brand=marka)
    if kayitlar:
        try:
            listeyi_denetle(kayitlar, marka, canli)
        except Exception as exc:
            print(f"[WARN] {marka}: liste denetimi yazilamadi: {exc}")
            ozet = replace(ozet, write_errors=ozet.write_errors + 1)
    return finish_bot_run(betik, scraped=len(kayitlar), summary=ozet)
