"""Zam ve indirim bildirimleri (B8): karar ve Firebase konu gönderimi.

İki adım, iki ayrı iş:

1. `karar` (otopilot, yayın verisinden hemen sonra): yayın klasöründeki
   ozet.json ile il dosyalarına ve bir önceki yayının bildirimler.json'una
   bakar, yeni bildirimleri seçer. Bildirim akışını yayının içine
   (`<klasör>/v1/bildirimler.json`), gönderilecek mesajları yayının dışına
   (`<klasör>/gonderilecek.json`) yazar.
2. `gonder` (Pages yayını ve önbellek kaydı başarılı olduktan sonra, ayrı
   işte): gonderilecek.json'daki mesajları Firebase Cloud Messaging HTTP v1
   ile konulara gönderir.

Bir önceki yayının akışı Actions önbelleğinden okunur (`--onceki-dosya`;
Pages iş akışı her yayından sonra kaydeder). Canlı siteden okunmaz: Pages
CDN'i 10 dakika önbelleğe alır ve sorgu dizesini yok sayar (22 Aralık 2026
ölçümü); arka arkaya iki koşuda eski akış okunup aynı bildirim ikinci kez
gidebilirdi. Yerelde denemek için canlı akış `curl -o` ile indirilip
`--onceki-dosya` ile verilir.

Sıra bilerek böyledir: önce karar yayınlanıp kaydedilir, sonra gönderilir.
Yayın ya da kayıt başarısız olursa hiçbir şey gönderilmez ve sonraki koşu aynı
kararı yeniden verir. Aynı dosya ikinci kez gönderilmez:
- gonderilecek.json kararın verildiği denemenin numarasını taşır. Actions'ta
  yalnızca Pages işi yeniden çalıştırılırsa (deneme numarası artar, karar
  eskisidir) gönderim reddedilir: ilk denemede giden konulara ikinci kez
  giderdi.
- Karardan GONDERIM_GECIKME_SINIRI'ndan uzun süre sonra gönderilmez (eski bir
  koşunun yeniden çalıştırılması).
- Gönderim GONDERIM_SURESI'ni aşarsa kalan mesajlar gönderilmez; iş, Actions
  zaman aşımıyla yarıda ölmeden kırmızıya döner.

Yarım kalan gönderimi sonraki karar tamamlar. `gonder`, telefona gitmediği kesin
olan mesajların konularını kalan.json'a yazar (Pages iş akışı önbelleğe kaydeder);
`karar` onları güncel fiyatla yeniden kurup yeni mesajlara ekler:
- Yanıtı gelmeyen istek kalan sayılmaz: Firebase mesajı almış olabilir, ikinci
  kez giderdi.
- kalan.json yalnızca kendi kararının hemen ardından okunur (`karar` alanı, önceki
  akışın `guncelleme`sine eşit olmalı). Arada başka bir karar yayınlandıysa
  kalanları o devralmıştır.
- Bildirim artık doğru değilse (ör. beklenen zam bu arada geldi ya da olay
  pencereden çıktı) gönderilmez.
- İş gönderim adımından önce düşerse, koşucu gönderirken ölürse ya da önbellek kaydı
  yazılamazsa kalan kaydı oluşmaz; o bildirimler kaybolur.

Konular, uygulamanın abone olacağı adlardır. Sözleşmedir: değişirse eski
uygulamalar bildirim alamaz.
- `il_<il>_<yakıt>`: o ilde gerçekleşen zam ya da indirim, ilin yeni
  fiyatıyla (`il_istanbul_motorin`). <il>, il kimliğinin küçük harflisidir.
- `beklenti_<yakıt>`: haberden beklenen zam ya da indirim (ülke geneli).
- <yakıt>: benzin, motorin, lpg.
Android bildirim kanalı `KANAL`; mesajın `data` alanında `tur`, `kimlik` ve
`yakit` gelir.

Kurallar:
- Sessiz saatler (SESSIZ_BASLANGIC–SESSIZ_BITIS, Türkiye saati): karar verilmez,
  önceki akış olduğu gibi yayınlanır. Sabahın ilk koşusu (08:50 haber koşusu,
  yaklaşık 08:54) o anki fiyat ve beklentilerle karar verir; gece gelip geçen bir
  beklenti böylece hiç gitmez. Zamlar çoğunlukla gece yarısı uygulanır, 00:20
  koşusunda görülür.
- Gerçekleşen: zam akışındaki şüpheli olmayan bir olay. Olay ya teyitlidir
  (en az iki bağımsız kaynak) ya da yakıtın tek kaynağı olan markanındır (bugün LPG'nin
  zammı yalnızca Petrol Ofisi'nden izlenir). Olay son GERCEKLESEN_PENCERESI içinde
  başlamış olmalı. Aynı yakıt ve yönde, olay zamanları GERCEKLESEN_SOGUMA'dan
  yakın ikinci bir bildirim gitmez: aynı zammın, tutarı farklı olduğu için
  ayrı olay sayılan geç markasıdır.
- Beklenen: durumu "beklenen" ve bildirime_uygun olan beklenti (en az üç
  kaynak, karşı kaynağın on katı; ölçümü zam_beklentisi'nde). Son haber son
  BEKLENEN_PENCERESI içinde olmalı. Aynı yakıt ve yönde BEKLENEN_SOGUMA
  içinde ikinci bir beklenen bildirimi gitmez.
- Önceki akış yoksa (önbellekte dosya yok) ilk kurulumdur: o anki olaylar
  akışa gönderilmeden yazılır, böylece eski olaylar toplu bildirim olarak
  gitmez. Dosya okunamazsa ya da biçimi bozuksa (her kayıt denetlenir) karar
  verilmez ve adım kırmızıya döner; otopilot veriyi yine yayınlar, akışı
  yayınlamaz (bkz. docs/BACKEND_RUNBOOK.md B8).
- Bilinen sınır: ikinci marka olaya GERCEKLESEN_PENCERESI'nden sonra katılırsa
  olay teyitli hâle geldiğinde artık bildirilmez. 90 günde (28 olay) çok
  markalı benzin ve motorin olaylarının hepsinde teyit aynı koşuda geldi.

bildirimler.json (sürüm SURUM; değişirse otopilot ve Pages iş akışlarındaki
önbellek anahtarı `yayin-v1-s<SURUM>-` de değişmeli, test_bildirim denetler):
`surum`, `guncelleme`, `bildirimler` (en yeni
önce, en çok AKIS_UZUNLUGU kayıt ve AKIS_SURESI). Her kayıtta `kimlik`, `tur`
(gerceklesti | beklenen), `yakit`, `yon`, `tutar` (TL, işaretsiz; bilinmiyorsa
boş), `baslik`, `metin`, `olay_zamani`, `karar`, `konu_sayisi` ve `gonderim`
alanları bulunur. `gonderim` şu değerleri alır: "planlandi" (gönderilecek),
"kuru" (Firebase anahtarı yoktu) ya da "ilk_kurulum". `guncelleme` son kararın
anıdır; sessiz saatlerde ilerlemez.
Tespit ile bildirim arasındaki gecikme `karar - olay_zamani` olarak okunur.

gonderilecek.json: `olusturma` (karar zamanı), `deneme` (kararın Actions
deneme numarası) ve `mesajlar`.

kalan.json: `karar` (gonderilecek.json'daki `olusturma`) ve `mesajlar`
(KALAN_ALANLARI).
"""
from __future__ import annotations

import argparse
import functools
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Iterable, Mapping, NamedTuple

import requests
from requests.adapters import HTTPAdapter
from urllib3.exceptions import MaxRetryError, NewConnectionError
from urllib3.util.retry import Retry

from freshness import iso_utc, parse_timestamp
from il_adlari import il_adi
from il_sayfalari import beklenti_kaynagi
from zam_beklentisi import GERCEKLESME_SURESI
from zam_tespiti import PIYASA_PENCERESI

SURUM = 1
KANAL = "zam_bildirimleri"

TSI = timezone(timedelta(hours=3))
# TSİ. Bitiş 08:50 haber koşusundan önce olmalı: bekleyenleri o gönderir.
SESSIZ_BASLANGIC = 22
SESSIZ_BITIS = 8
SESSIZ_SURE = timedelta(hours=(SESSIZ_BITIS - SESSIZ_BASLANGIC) % 24)

# Bir gün ve sessiz saatler: teyidi gece gelen olay sabahı beklerken pencereden çıkmasın.
GERCEKLESEN_PENCERESI = timedelta(hours=24) + SESSIZ_SURE
# Art arda iki gece gelen değişim iki ayrı bildirimdir; 24 saat, 1 Ocak 2027 motorin
# indirimini bir saniyeyle elemişti. Fiyat koşuları 6 saat arayla olduğundan süre 6'nın
# katı olmamalı. 120 günde aynı yakıt ve yönde bundan kısa aralıklı iki olay yok.
GERCEKLESEN_SOGUMA = timedelta(hours=15)
BEKLENEN_PENCERESI = timedelta(hours=24)
# zam_beklentisi: beklenen değişim bu süre içinde gerçekleşir ya da yansımadı sayılır.
BEKLENEN_SOGUMA = GERCEKLESME_SURESI
# Bildirim bu süreden geç ulaşırsa telefona hiç düşmez; eski zam haberi işe yaramaz.
BILDIRIM_OMRU = timedelta(hours=12)

AKIS_UZUNLUGU = 200
AKIS_SURESI = timedelta(days=30)

GONDERIM_GECIKME_SINIRI = timedelta(hours=2)
# Normal günde 81 mesaj 10-25 sn sürer; bu süre aşılırsa kalanlar gönderilmez.
GONDERIM_SURESI = timedelta(minutes=8)
ISTEK_ZAMAN_ASIMI = (5, 10)  # (bağlantı, okuma) sn
KAYIT_ALANLARI = ("kimlik", "tur", "yakit", "yon", "olay_zamani", "karar")
# Kalan mesajı sonraki kararda tanıtan alanlar. Kimlik yok: beklentininki yeni
# haberle değişebilir (_beklenen_kaydi).
KALAN_ALANLARI = ("tur", "yakit", "yon", "konu")
# Kalan sayılmayan yanıtlar: Firebase 400 ve 404'ü her denemede verir (bozuk mesaj ya da
# konu), 504'te mesajı almış olabilir.
TEKRARSIZ_YANITLAR = frozenset({400, 404, 504})

# yakıt → (konu eki, metindeki adı, yönelme hâli)
YAKITLAR: dict[str, tuple[str, str, str]] = {
    "Kursunsuz 95": ("benzin", "benzin", "Benzine"),
    "Motorin": ("motorin", "motorin", "Motorine"),
    "LPG": ("lpg", "LPG", "LPG'ye"),
}

FCM_KAPSAMI = "https://www.googleapis.com/auth/firebase.messaging"


def _tl(deger: float) -> str:
    return f"{abs(deger):.2f}".replace(".", ",")


def il_konusu(il: str, yakit: str) -> str:
    return f"il_{il.lower()}_{YAKITLAR[yakit][0]}"


def beklenti_konusu(yakit: str) -> str:
    return f"beklenti_{YAKITLAR[yakit][0]}"


def _tek_kaynak_markalari(iller: Mapping[str, Mapping[str, list]]) -> dict[str, str]:
    """Zammı bugün tek markadan izlenen yakıtlar: yakıt → marka.

    `degisim_izlenmez` kayıtlar sayılmaz: Shell, Aytemiz ve TotalEnergies'in LPG'si yalnızca il
    fiyatıdır, zam akışına girmez. Sayılsaydı PO'nun LPG zammı teyit bekler ve
    hiçbir LPG bildirimi gitmezdi.
    """
    markalar: dict[str, set[str]] = {}
    for yakitlar in iller.values():
        for yakit, kayitlar in yakitlar.items():
            markalar.setdefault(yakit, set()).update(
                k["marka"] for k in kayitlar if not k.get("degisim_izlenmez"))
    return {yakit: next(iter(kume)) for yakit, kume in markalar.items() if len(kume) == 1}


def bildirilebilir_mi(olay: Mapping[str, Any], tek_kaynak: Mapping[str, str]) -> bool:
    if olay["supheli"] or olay["yakit"] not in YAKITLAR:
        return False
    return bool(olay["teyitli"]) or list(olay["markalar"]) == [tek_kaynak.get(olay["yakit"])]


def il_mesajlari(olay: Mapping[str, Any], iller: Mapping[str, Mapping[str, list]]) -> list[tuple[str, str]]:
    """Olayın göründüğü iller ve o ilin yeni fiyat metni: [(il, metin)].

    Bir ilde olay, olayın markalarından birinin o ildeki son değişimi olayın
    penceresinde ve aynı yöndeyse görünür. Fiyat aralığı o markaların ildeki en
    düşük ve en yüksek güncel fiyatıdır (ilçe ilçe fiyat veren markalar var).
    """
    yakit = olay["yakit"]
    basla = parse_timestamp(olay["zaman"])
    bitis = basla + PIYASA_PENCERESI
    isaret = 1 if olay["yon"] == "zam" else -1
    sonuc = []
    for il in sorted(iller):
        fiyatlar: list[float] = []
        for kayit in iller[il].get(yakit, []):
            degisim = kayit["son_degisim"]
            if kayit["marka"] not in olay["markalar"] or not degisim:
                continue
            tarih = parse_timestamp(degisim["tarih"])
            if tarih is not None and basla <= tarih <= bitis and degisim["fark"] * isaret > 0:
                fiyatlar += (kayit.get("en_dusuk", kayit["fiyat"]), kayit.get("en_yuksek", kayit["fiyat"]))
        if fiyatlar:
            alt, ust = min(fiyatlar), max(fiyatlar)
            aralik = _tl(alt) if alt == ust else f"{_tl(alt)}–{_tl(ust)}"
            sonuc.append((il, f"{il_adi(il)}: {YAKITLAR[yakit][1]} artık {aralik} TL"))
    return sonuc


def _gerceklesen_kaydi(olay: Mapping[str, Any], konu_sayisi: int) -> dict[str, Any]:
    marka_sayisi = len(olay["markalar"])
    return {
        "kimlik": f"gerceklesti:{olay['yakit']}:{olay['yon']}:{olay['zaman']}",
        "tur": "gerceklesti",
        "yakit": olay["yakit"],
        "yon": olay["yon"],
        "tutar": round(abs(olay["fark"]), 2),
        "baslik": f"{YAKITLAR[olay['yakit']][2]} {_tl(olay['fark'])} TL {olay['yon']} geldi",
        "metin": f"{marka_sayisi} marka uyguladı.",
        "olay_zamani": olay["zaman"],
        "konu_sayisi": konu_sayisi,
    }


def _beklenen_kaydi(beklenti: Mapping[str, Any]) -> dict[str, Any]:
    """Beklenen bildirimin kaydı.

    zam_beklentisi'nin uyardığı gibi ilk_haber kararlı değildir (yeni haberle
    değişir). Burada kimlik yalnızca kaydın adıdır; aynı beklentinin ikinci kez
    gitmesini (tür, yakıt, yön) soğuması önler (BEKLENEN_SOGUMA = zam_beklentisi
    GERCEKLESME_SURESI), kimlik değil.
    """
    yakit, yon, tutar = beklenti["yakit"], beklenti["yon"], beklenti.get("tutar")
    miktar = f" {_tl(tutar)} TL" if tutar is not None else ""
    return {
        "kimlik": f"beklenti:{yakit}:{yon}:{beklenti['ilk_haber']}",
        "tur": "beklenen",
        "yakit": yakit,
        "yon": yon,
        "tutar": round(abs(tutar), 2) if tutar is not None else None,
        "baslik": f"{YAKITLAR[yakit][2]}{miktar} {yon} bekleniyor",
        "metin": beklenti_kaynagi(beklenti),
        "olay_zamani": beklenti["son_haber"],
        "konu_sayisi": 1,
    }


def _soguk_mu(kayit: Mapping[str, Any], onceki: Iterable[Mapping[str, Any]], simdi: datetime) -> bool:
    """Aynı tür, yakıt ve yönde yakın zamanda bildirim verildiyse True."""
    for eski in onceki:
        if (eski["tur"], eski["yakit"], eski["yon"]) != (kayit["tur"], kayit["yakit"], kayit["yon"]):
            continue
        if kayit["tur"] == "gerceklesti":
            fark = abs(parse_timestamp(kayit["olay_zamani"]) - parse_timestamp(eski["olay_zamani"]))
            if fark < GERCEKLESEN_SOGUMA:
                return True
        elif simdi - parse_timestamp(eski["karar"]) < BEKLENEN_SOGUMA:
            return True
    return False


def sessiz_mi(an: datetime) -> bool:
    saat = an.astimezone(TSI).hour
    return saat >= SESSIZ_BASLANGIC or saat < SESSIZ_BITIS


def karar_ver(
    ozet: Mapping[str, Any],
    iller: Mapping[str, Mapping[str, list]],
    onceki: Mapping[str, Any] | None,
    simdi: datetime,
    gonder: bool,
    kalan: Iterable[tuple[str, ...]] = (),
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Yeni bildirimleri seçer: (bildirim akışı, gönderilecek mesajlar).

    `onceki` bir önceki yayının bildirimler.json'udur; None ilk kurulumdur.
    `gonder` False ise (Firebase anahtarı yok) kararlar akışa "kuru" yazılır,
    mesaj üretilmez. `kalan`, önceki kararın gönderilemeyen mesajlarıdır
    (KALAN_ALANLARI değerleri).
    """
    eski_kayitlar = list(onceki["bildirimler"]) if onceki else []
    bilinen = {k["kimlik"] for k in eski_kayitlar}
    durum = "planlandi" if gonder else "kuru"
    if onceki is None:
        durum = "ilk_kurulum"
    tek_kaynak = _tek_kaynak_markalari(iller)

    adaylar: list[tuple[dict[str, Any], list[dict[str, str]]]] = []
    for olay in ozet["zam_akisi"]:
        eski = simdi - parse_timestamp(olay["zaman"]) > GERCEKLESEN_PENCERESI
        if eski or not bildirilebilir_mi(olay, tek_kaynak):
            continue
        mesajlar = il_mesajlari(olay, iller)
        kayit = _gerceklesen_kaydi(olay, len(mesajlar))
        adaylar.append((kayit, [{"konu": il_konusu(il, olay["yakit"]), "metin": metin} for il, metin in mesajlar]))
    for beklenti in ozet["beklentiler"]:
        if (beklenti["durum"] != "beklenen" or not beklenti["bildirime_uygun"]
                or beklenti["yakit"] not in YAKITLAR
                or simdi - parse_timestamp(beklenti["son_haber"]) > BEKLENEN_PENCERESI):
            continue
        kayit = _beklenen_kaydi(beklenti)
        adaylar.append((kayit, [{"konu": beklenti_konusu(beklenti["yakit"]), "metin": kayit["metin"]}]))

    yeniler: list[dict[str, Any]] = []
    gonderilecek: list[dict[str, Any]] = []
    bekleyen = set(kalan)
    for kayit, mesajlar in adaylar:
        ortak = {alan: kayit[alan] for alan in ("kimlik", "tur", "yakit", "yon", "baslik")}
        tam_mesajlar = [{**ortak, **m} for m in mesajlar]
        if kayit["kimlik"] in bilinen or _soguk_mu(kayit, eski_kayitlar + yeniler, simdi):
            tam_mesajlar = [m for m in tam_mesajlar if _kalan_anahtari(m) in bekleyen]
        else:
            yeniler.append({**kayit, "karar": iso_utc(simdi), "gonderim": durum})
        if durum == "planlandi":
            gonderilecek.extend(tam_mesajlar)
            # Aynı konuya bu kararda ikinci mesaj gitmesin.
            bekleyen.difference_update(map(_kalan_anahtari, tam_mesajlar))

    sinir = simdi - AKIS_SURESI
    saklanan = [k for k in eski_kayitlar if parse_timestamp(k["karar"]) >= sinir]
    akis = sorted(yeniler + saklanan, key=lambda k: (k["karar"], k["olay_zamani"]), reverse=True)
    return {"surum": SURUM, "guncelleme": iso_utc(simdi), "bildirimler": akis[:AKIS_UZUNLUGU]}, gonderilecek


def _kalan_anahtari(mesaj: Mapping[str, str]) -> tuple[str, ...]:
    return tuple(mesaj[alan] for alan in KALAN_ALANLARI)


def _oturum() -> requests.Session:
    """FCM gönderimi için geçici hatalarda yeniden deneyen oturum.

    http_utils.build_session'dan ayrı, çünkü istek gönderildikten sonraki okuma
    hatası yeniden denenmez: FCM mesajı almış olabilir ve ikinci deneme aynı
    bildirimi iki kez düşürür. 429/5xx yanıtında FCM mesajı teslim etmemiştir;
    onlar yeniden denenir. Retry-After'a uyulmaz (urllib3'te üst sınırı yok,
    saatlerce bekleyebilir); kendi bekleme süremiz ve GONDERIM_SURESI yeter.
    """
    oturum = requests.Session()
    oturum.mount("https://", HTTPAdapter(max_retries=Retry(
        total=4, read=0, backoff_factor=2,
        status_forcelist=(429, 500, 502, 503, 504), allowed_methods=frozenset({"POST"}),
        respect_retry_after_header=False, raise_on_status=False,
    )))
    return oturum


def _akis_denetle(akis: Any) -> dict[str, Any]:
    """Önceki akış bu sürümün biçiminde mi; her kaydın karar için gereken alanları var mı.

    Bozuk bir kayıt kararın ortasında KeyError ya da TypeError atardı; burada
    ValueError'a döner ve karar hiç başlamaz.
    """
    if not isinstance(akis, dict) or akis.get("surum") != SURUM or not isinstance(akis.get("bildirimler"), list):
        surum = akis.get("surum") if isinstance(akis, dict) else None
        raise ValueError(f"beklenmeyen bildirim akışı biçimi (surum={surum!r})")
    for sira, kayit in enumerate(akis["bildirimler"]):
        if not isinstance(kayit, dict) or any(not isinstance(kayit.get(alan), str) for alan in KAYIT_ALANLARI):
            raise ValueError(f"bildirim akışının {sira}. kaydı eksik ya da bozuk")
        if parse_timestamp(kayit["olay_zamani"]) is None or parse_timestamp(kayit["karar"]) is None:
            raise ValueError(f"bildirim akışının {sira}. kaydında zaman okunamadı")
    return akis


def onceki_akisi_oku(yol: str) -> dict[str, Any] | None:
    """Önceki yayının bildirimler.json'u (Actions önbelleğinden); dosya yoksa None."""
    if not os.path.exists(yol):
        return None
    return _akis_denetle(_json_oku(yol))


def kalani_oku(yol: str, onceki: Mapping[str, Any] | None) -> set[tuple[str, ...]]:
    """Önceki kararın gönderilemeyen mesajları; dosya yoksa, bozuksa ya da başka karardansa boş.

    Bozuk dosya kararı durdurmaz: yeni bildirimler eski kalanlardan önemlidir.
    """
    if onceki is None or not os.path.exists(yol):
        return set()
    try:
        dosya = _json_oku(yol)
        kalan = {_kalan_anahtari(m) for m in dosya["mesajlar"]}
        karar = dosya["karar"]
    except (OSError, ValueError, KeyError, TypeError) as hata:
        print(f"[WARN] Gönderilemeyen bildirimler okunamadı ({type(hata).__name__}: {hata}); atlandı.")
        return set()
    return kalan if karar == onceki.get("guncelleme") else set()


def fcm_mesaji(mesaj: Mapping[str, str]) -> dict[str, Any]:
    return {"message": {
        "topic": mesaj["konu"],
        "notification": {"title": mesaj["baslik"], "body": mesaj["metin"]},
        "data": {"tur": mesaj["tur"], "kimlik": mesaj["kimlik"], "yakit": mesaj["yakit"]},
        "android": {
            "priority": "high",
            "ttl": f"{int(BILDIRIM_OMRU.total_seconds())}s",
            # Aynı yakıtın aynı türdeki yeni bildirimi eskisinin yerini alır.
            "notification": {"channel_id": KANAL, "tag": f"{mesaj['tur']}_{YAKITLAR[mesaj['yakit']][0]}"},
        },
    }}


def erisim_belirteci(hesap: Mapping[str, Any]) -> str:
    """Servis hesabından FCM erişim belirteci (google-auth yalnızca burada gerekir).

    google-auth belirteç isteğine zaman aşımı vermez (varsayılan 120 sn, 3
    deneme); asılı bir uç nokta gonder işinin süresini tek başına doldururdu.
    """
    from google.auth.transport.requests import Request
    from google.oauth2 import service_account

    kimlik = service_account.Credentials.from_service_account_info(hesap, scopes=[FCM_KAPSAMI])
    kimlik.refresh(functools.partial(Request(), timeout=ISTEK_ZAMAN_ASIMI))
    return kimlik.token


def _baglanamadi(hata: requests.RequestException) -> bool:
    """Bağlantı hiç kurulmadı mı: yalnızca o zaman mesajın gitmediği kesindir."""
    if isinstance(hata, requests.ConnectTimeout):
        return True
    neden = hata.args[0] if hata.args else None
    return isinstance(neden, MaxRetryError) and isinstance(neden.reason, NewConnectionError)


class GonderimHatasi(NamedTuple):
    mesaj: Mapping[str, str]
    neden: str
    # Mesajın telefona gitmediği kesin ve yeniden denemek işe yarayabilir.
    tekrar: bool


def gonder(
    mesajlar: Iterable[Mapping[str, str]],
    proje: str,
    belirtec: str,
    oturum: requests.Session | None = None,
    saat: Callable[[], float] = time.monotonic,
    son: float | None = None,
) -> list[GonderimHatasi]:
    """Mesajları sırayla gönderir; başarısızları döner.

    `son` (saat() cinsinden) geçince kalan mesajlar gönderilmez, başarısız
    sayılır; verilmezse şimdiden GONDERIM_SURESI sonrasıdır.
    """
    oturum = oturum or _oturum()
    adres = f"https://fcm.googleapis.com/v1/projects/{proje}/messages:send"
    basliklar = {"Authorization": f"Bearer {belirtec}", "Content-Type": "application/json; charset=UTF-8"}
    if son is None:
        son = saat() + GONDERIM_SURESI.total_seconds()
    hatalar = []
    for mesaj in mesajlar:
        if saat() > son:
            hatalar.append(GonderimHatasi(mesaj, "gönderim süresi doldu, gönderilmedi", tekrar=True))
            continue
        try:
            yanit = oturum.post(adres, headers=basliklar, json=fcm_mesaji(mesaj), timeout=ISTEK_ZAMAN_ASIMI)
        except requests.RequestException as hata:
            hatalar.append(GonderimHatasi(mesaj, type(hata).__name__, tekrar=_baglanamadi(hata)))
            continue
        if yanit.status_code != 200:
            hatalar.append(GonderimHatasi(mesaj, f"HTTP {yanit.status_code}: {yanit.text[:200]}",
                                          tekrar=yanit.status_code not in TEKRARSIZ_YANITLAR))
    return hatalar


def _json_oku(yol: str) -> Any:
    with open(yol, encoding="utf-8") as dosya:
        return json.load(dosya)


def _json_yaz(yol: str, icerik: Any) -> None:
    gecici = f"{yol}.tmp"
    with open(gecici, "w", encoding="utf-8") as dosya:
        json.dump(icerik, dosya, ensure_ascii=False, separators=(",", ":"))
    os.replace(gecici, yol)


def karar_komutu(args: argparse.Namespace, simdi: datetime | None = None) -> int:
    yayin = os.path.join(args.klasor, "v1")
    ozet = _json_oku(os.path.join(yayin, "ozet.json"))
    iller = {il: _json_oku(os.path.join(yayin, *bilgi["dosya"].split("/")))["yakitlar"]
             for il, bilgi in ozet["iller"].items()}
    try:
        onceki = onceki_akisi_oku(args.onceki_dosya)
    except (OSError, ValueError) as hata:
        print(f"[FAIL] Önceki bildirim akışı okunamadı ({type(hata).__name__}: {hata}); karar verilmedi.")
        return 1
    if onceki is None:
        print(f"[WARN] Önceki bildirim akışı yok ({args.onceki_dosya}): ilk kurulum, "
              "bugünkü olaylar gönderilmeden yazılır.")
    simdi = simdi or datetime.now(timezone.utc)
    kalan: set[tuple[str, ...]] = set()
    if onceki is not None and sessiz_mi(simdi):
        print(f"[OK] Sessiz saatler ({SESSIZ_BASLANGIC:02}:00–{SESSIZ_BITIS:02}:00): karar sabaha bırakıldı.")
        akis, gonderilecek = onceki, []
    else:
        kalan = kalani_oku(args.kalan_dosya, onceki)
        akis, gonderilecek = karar_ver(ozet, iller, onceki, simdi, args.gonder, kalan)
    _json_yaz(os.path.join(yayin, "bildirimler.json"), akis)
    _json_yaz(os.path.join(args.klasor, "gonderilecek.json"),
              {"olusturma": iso_utc(simdi), "deneme": args.deneme, "mesajlar": gonderilecek})
    bilinen = {k["kimlik"] for k in onceki["bildirimler"]} if onceki else set()
    yeni = [k for k in akis["bildirimler"] if k["kimlik"] not in bilinen]
    for kayit in yeni:
        gecikme = parse_timestamp(kayit["karar"]) - parse_timestamp(kayit["olay_zamani"])
        print(f"[OK] {kayit['gonderim']}: {kayit['baslik']} ({kayit['konu_sayisi']} konu, "
              f"olaydan {gecikme.total_seconds() / 3600:.1f} sa sonra)")
        if kayit["tur"] == "gerceklesti" and kayit["konu_sayisi"] == 0:
            # Akışta görünür ama telefona gitmez: il özetinde olayın markalarının
            # son değişimi bu olay değil (ör. olaydan sonra yeniden değişti).
            print(f"[WARN] {kayit['kimlik']}: hiçbir ilde eşleşen değişim yok, mesaj üretilmedi.")
    if kalan:
        yeni_kimlikler = {k["kimlik"] for k in yeni}
        tamamlanan = sum(m["kimlik"] not in yeni_kimlikler for m in gonderilecek)
        print(f"[OK] Önceki gönderimden {len(kalan)} mesaj kalmıştı, {tamamlanan} tanesi bu koşuda gidiyor.")
    print(f"[OK] {len(yeni)} yeni bildirim, {len(gonderilecek)} mesaj; akışta {len(akis['bildirimler'])} kayıt.")
    return 0


# `kabul` çıktısı: yeniden çalıştırma reddedildi. İlk denemenin kaydı bot_runs'ta
# duruyor, yayin_alarmi üstüne yanlış bir 0 yazmaz.
YENIDEN = "yeniden"


def _denetle_ve_gonder(mesajlar: list[dict[str, Any]], karar_ani: str,
                       belirtec_al: Callable[[Mapping[str, Any]], str], oturum: requests.Session | None,
                       simdi: datetime | None, saat: Callable[[], float]) -> list[GonderimHatasi]:
    """Gönderilemeyen mesajlar; nedenleri günlüğe yazılır."""
    def hicbiri(neden: str) -> list[GonderimHatasi]:
        print(f"[FAIL] {neden}; {len(mesajlar)} mesaj gönderilemedi.")
        return [GonderimHatasi(m, neden, tekrar=True) for m in mesajlar]

    # Süre belirteç isteğini de kapsar: ikisi birlikte gonder işinin sınırına sığmalı.
    son = saat() + GONDERIM_SURESI.total_seconds()
    yas = (simdi or datetime.now(timezone.utc)) - parse_timestamp(karar_ani)
    if yas > GONDERIM_GECIKME_SINIRI:
        return hicbiri(f"Karar {yas.total_seconds() / 3600:.1f} saat önce verilmiş (sınır "
                       f"{GONDERIM_GECIKME_SINIRI.total_seconds() / 3600:.0f} sa)")
    ham = os.environ.get("FIREBASE_SERVICE_ACCOUNT", "").strip()
    if not ham:
        return hicbiri("FIREBASE_SERVICE_ACCOUNT yok")
    try:
        hesap = json.loads(ham)
        proje = hesap["project_id"]
    except (ValueError, TypeError, KeyError):
        # Biçim: docs/BACKEND_RUNBOOK.md §6.
        return hicbiri("FIREBASE_SERVICE_ACCOUNT servis hesabı JSON'u değil ya da project_id yok")
    try:
        belirtec = belirtec_al(hesap)
    except Exception as hata:  # noqa: BLE001 - google-auth'un hata türleri çok; hepsinde sonuç aynı
        return hicbiri(f"Firebase erişim belirteci alınamadı ({type(hata).__name__}: {str(hata)[:200]})")
    hatalar = gonder(mesajlar, proje, belirtec, oturum, saat, son)
    for hata in hatalar:
        print(f"[FAIL] {hata.mesaj['konu']}: {hata.neden}")
    print(f"[{'FAIL' if hatalar else 'OK'}] {len(mesajlar) - len(hatalar)}/{len(mesajlar)} mesaj gönderildi.")
    return hatalar


def _kalani_yaz(yol: str, karar: str, hatalar: Iterable[GonderimHatasi]) -> int:
    """Sonraki kararın tamamlayacağı mesajları yazar ve sayar; hiç yoksa dosya yazılmaz."""
    kalan = [{alan: h.mesaj[alan] for alan in KALAN_ALANLARI} for h in hatalar if h.tekrar]
    if kalan:
        os.makedirs(os.path.dirname(yol) or ".", exist_ok=True)
        _json_yaz(yol, {"karar": karar, "mesajlar": kalan})
        print(f"[OK] {len(kalan)} mesajı sonraki karar yeniden deneyecek.")
    return len(kalan)


def gonder_komutu(args: argparse.Namespace, belirtec_al: Callable[[Mapping[str, Any]], str] = erisim_belirteci,
                  oturum: requests.Session | None = None, simdi: datetime | None = None,
                  saat: Callable[[], float] = time.monotonic) -> int:
    dosya = _json_oku(args.dosya)
    adet = len(dosya["mesajlar"])
    if not adet:
        print("[OK] Gönderilecek bildirim yok.")
        return 0
    kalan_sayisi = 0
    if dosya["deneme"] != args.deneme:
        print(f"[FAIL] Karar {dosya['deneme']}. denemede verildi, bu {args.deneme}. deneme: yeniden "
              f"çalıştırmada gönderilmez (ilk denemede giden konulara ikinci kez giderdi). {adet} mesaj "
              "gönderilmedi.")
        kabul = YENIDEN
    else:
        hatalar = _denetle_ve_gonder(dosya["mesajlar"], dosya["olusturma"], belirtec_al, oturum, simdi, saat)
        kabul = adet - len(hatalar)
        kalan_sayisi = _kalani_yaz(args.kalan_dosya, dosya["olusturma"], hatalar)
    if cikti := os.environ.get("GITHUB_OUTPUT"):
        # kabul: yayin_alarmi işi bot_runs'a yazar, Supabase anahtarı bu işe girmez.
        # kalan: sıfırdan büyükse iş akışı kalan.json'u önbelleğe kaydeder.
        with open(cikti, "a", encoding="utf-8") as adim_ciktisi:
            adim_ciktisi.write(f"kabul={kabul}\nkalan={kalan_sayisi}\n")
    return 0 if kabul == adet else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Zam ve indirim bildirimleri: karar ve gönderim.")
    alt = parser.add_subparsers(dest="komut", required=True)
    k = alt.add_parser("karar", help="yeni bildirimleri seç, akışı ve gönderilecekleri yaz")
    k.add_argument("--klasor", required=True, help="yayın kökü (içinde v1/ olan klasör)")
    k.add_argument("--onceki-dosya", required=True,
                   help="önceki yayının bildirimler.json'u (Actions önbelleği); dosya yoksa ilk kurulum")
    k.add_argument("--kalan-dosya", required=True, help="önceki gönderimin kalan.json'u; dosya yoksa boş sayılır")
    k.add_argument("--gonder", action="store_true", help="Firebase anahtarı var; mesajları planla")
    k.add_argument("--deneme", type=int, default=1, help="Actions deneme numarası (github.run_attempt)")
    g = alt.add_parser("gonder", help="gonderilecek.json'daki mesajları Firebase'e gönder")
    g.add_argument("--dosya", required=True)
    g.add_argument("--kalan-dosya", required=True, help="gönderilemeyenlerin yazılacağı kalan.json")
    g.add_argument("--deneme", type=int, default=1, help="Actions deneme numarası (github.run_attempt)")
    args = parser.parse_args(argv)
    return karar_komutu(args) if args.komut == "karar" else gonder_komutu(args)


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    sys.exit(main())
