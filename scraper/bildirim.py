"""Zam ve indirim bildirimleri (B8): karar ve Firebase konu gönderimi.

İki adım, iki ayrı iş:

1. `karar` (otopilot, yayın verisinden hemen sonra): yayın klasöründeki
   ozet.json ile il dosyalarına ve bir önceki yayının bildirimler.json'una
   bakar, yeni bildirimleri seçer. Bildirim akışını yayının içine
   (`<klasör>/v1/bildirimler.json`), gönderilecek mesajları yayının dışına
   (`<klasör>/gonderilecek.json`) yazar.
2. `gonder` (Pages yayını başarılı olduktan sonra): gonderilecek.json'daki
   mesajları Firebase Cloud Messaging HTTP v1 ile konulara gönderir.

Bir önceki yayın Actions önbelleğinden okunur (`--onceki-dosya`; Pages iş
akışı her yayından sonra kaydeder). Canlı siteden okumak (`--onceki-url`,
yalnızca yerelde) güvenilir değil: Pages CDN'i 10 dakika önbelleğe alır ve
sorgu dizesini yok sayar (22 Aralık 2026 ölçümü), arka arkaya iki koşuda
eski akış okunup aynı bildirim ikinci kez gönderilebilirdi.

Sıra bilerek böyledir: önce karar yayınlanır, sonra gönderilir. Yayın
başarısız olursa hiçbir şey gönderilmez ve sonraki koşu aynı kararı yeniden
verir, yani çift bildirim olmaz. Gönderim başarısız olursa o bildirim kaybolur
ve iş kırmızıya döner.

Konular, uygulamanın abone olacağı adlardır. Sözleşmedir: değişirse eski
uygulamalar bildirim alamaz.
- `il_<il>_<yakıt>`: o ilde gerçekleşen zam ya da indirim, ilin yeni
  fiyatıyla (`il_istanbul_motorin`). <il>, il kimliğinin küçük harflisidir.
- `beklenti_<yakıt>`: haberden beklenen zam ya da indirim (ülke geneli).
- <yakıt>: benzin, motorin, lpg.
Android bildirim kanalı `KANAL`; mesajın `data` alanında `tur`, `kimlik` ve
`yakit` gelir.

Kurallar:
- Gerçekleşen: zam akışındaki şüpheli olmayan bir olay. Olay ya teyitlidir
  (en az iki marka) ya da yakıtın tek kaynağı olan markanındır (bugün LPG
  yalnızca Petrol Ofisi'nden gelir). Olay son GERCEKLESEN_PENCERESI içinde
  başlamış olmalı. Aynı yakıt ve yönde, olay zamanları GERCEKLESEN_SOGUMA'dan
  yakın ikinci bir bildirim gitmez (zam_tespiti: aynı yakıtta iki ayrı olay
  arasında en az 24 saat ölçüldü).
- Beklenen: durumu "beklenen" ve bildirime_uygun olan beklenti (en az üç
  kaynak, karşı kaynak yok; ölçümü zam_beklentisi'nde). Son haber son
  BEKLENEN_PENCERESI içinde olmalı. Aynı yakıt ve yönde BEKLENEN_SOGUMA
  içinde ikinci bir beklenen bildirimi gitmez.
- Önceki akış yoksa (önbellekte dosya yok ya da adres 404) ilk kurulumdur: o
  anki olaylar akışa gönderilmeden yazılır, böylece eski olaylar toplu
  bildirim olarak gitmez. Başka bir okuma hatasında ya da biçim bozuksa karar
  verilmez ve iş kırmızıya döner.

bildirimler.json (sürüm 1): `surum`, `guncelleme`, `bildirimler` (en yeni
önce, en çok AKIS_UZUNLUGU kayıt ve AKIS_SURESI). Her kayıtta `kimlik`, `tur`
(gerceklesti | beklenen), `yakit`, `yon`, `tutar` (TL, işaretsiz; bilinmiyorsa
boş), `baslik`, `metin`, `olay_zamani`, `karar`, `konu_sayisi` ve `gonderim`
alanları bulunur. `gonderim` şu değerleri alır: "planlandi" (gönderilecek),
"kuru" (Firebase anahtarı yoktu) ya da "ilk_kurulum".
Tespit ile bildirim arasındaki gecikme `karar - olay_zamani` olarak okunur.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Iterable, Mapping

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from freshness import iso_utc, parse_timestamp
from il_adlari import il_adi
from zam_tespiti import PIYASA_PENCERESI

SURUM = 1
KANAL = "zam_bildirimleri"

GERCEKLESEN_PENCERESI = timedelta(hours=24)
GERCEKLESEN_SOGUMA = timedelta(hours=24)
BEKLENEN_PENCERESI = timedelta(hours=24)
BEKLENEN_SOGUMA = timedelta(hours=72)
# Bildirim bu süreden geç ulaşırsa telefona hiç düşmez; eski zam haberi işe yaramaz.
BILDIRIM_OMRU = timedelta(hours=12)

AKIS_UZUNLUGU = 200
AKIS_SURESI = timedelta(days=30)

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
    """Bugün tek markadan gelen yakıtlar: yakıt → marka."""
    markalar: dict[str, set[str]] = {}
    for yakitlar in iller.values():
        for yakit, kayitlar in yakitlar.items():
            markalar.setdefault(yakit, set()).update(k["marka"] for k in kayitlar)
    return {yakit: next(iter(kume)) for yakit, kume in markalar.items() if len(kume) == 1}


def bildirilebilir_mi(olay: Mapping[str, Any], tek_kaynak: Mapping[str, str]) -> bool:
    if olay["supheli"] or olay["yakit"] not in YAKITLAR:
        return False
    return bool(olay["teyitli"]) or list(olay["markalar"]) == [tek_kaynak.get(olay["yakit"])]


def il_mesajlari(olay: Mapping[str, Any], iller: Mapping[str, Mapping[str, list]]) -> list[tuple[str, str]]:
    """Olayın göründüğü iller ve o ilin yeni fiyat metni: [(il, metin)].

    Bir ilde olay, olayın markalarından birinin o ildeki son değişimi olayın
    penceresinde ve aynı yöndeyse görünür. Fiyat aralığı o markaların ildeki
    güncel fiyatıdır.
    """
    yakit = olay["yakit"]
    basla = parse_timestamp(olay["zaman"])
    bitis = basla + PIYASA_PENCERESI
    isaret = 1 if olay["yon"] == "zam" else -1
    sonuc = []
    for il in sorted(iller):
        fiyatlar = []
        for kayit in iller[il].get(yakit, []):
            degisim = kayit.get("son_degisim")
            if kayit["marka"] not in olay["markalar"] or not degisim:
                continue
            tarih = parse_timestamp(degisim["tarih"])
            if tarih is not None and basla <= tarih <= bitis and degisim["fark"] * isaret > 0:
                fiyatlar.append(kayit["fiyat"])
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
    yakit, yon, tutar = beklenti["yakit"], beklenti["yon"], beklenti.get("tutar")
    miktar = f" {_tl(tutar)} TL" if tutar is not None else ""
    return {
        "kimlik": f"beklenti:{yakit}:{yon}:{beklenti['ilk_haber']}",
        "tur": "beklenen",
        "yakit": yakit,
        "yon": yon,
        "tutar": round(abs(tutar), 2) if tutar is not None else None,
        "baslik": f"{YAKITLAR[yakit][2]}{miktar} {yon} bekleniyor",
        "metin": f"{beklenti['kaynak_sayisi']} haber kaynağı yazıyor. Kesinleşmedi; uygulanırsa ayrıca bildiririz.",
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


def karar_ver(
    ozet: Mapping[str, Any],
    iller: Mapping[str, Mapping[str, list]],
    onceki: Mapping[str, Any] | None,
    simdi: datetime,
    gonder: bool,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Yeni bildirimleri seçer: (bildirim akışı, gönderilecek mesajlar).

    `onceki` bir önceki yayının bildirimler.json'udur; None ilk kurulumdur.
    `gonder` False ise (Firebase anahtarı yok) kararlar akışa "kuru" yazılır,
    mesaj üretilmez.
    """
    eski_kayitlar = list(onceki["bildirimler"]) if onceki else []
    bilinen = {k["kimlik"] for k in eski_kayitlar}
    durum = "planlandi" if gonder else "kuru"
    if onceki is None:
        durum = "ilk_kurulum"
    tek_kaynak = _tek_kaynak_markalari(iller)

    adaylar: list[tuple[dict[str, Any], list[dict[str, str]]]] = []
    for olay in ozet["zam_akisi"]:
        if not bildirilebilir_mi(olay, tek_kaynak) or simdi - parse_timestamp(olay["zaman"]) > GERCEKLESEN_PENCERESI:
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
    for kayit, mesajlar in adaylar:
        if kayit["kimlik"] in bilinen or _soguk_mu(kayit, eski_kayitlar + yeniler, simdi):
            continue
        kayit = {**kayit, "karar": iso_utc(simdi), "gonderim": durum}
        yeniler.append(kayit)
        if durum == "planlandi":
            gonderilecek.extend({"kimlik": kayit["kimlik"], "tur": kayit["tur"], "yakit": kayit["yakit"],
                                 "baslik": kayit["baslik"], **m} for m in mesajlar)

    sinir = simdi - AKIS_SURESI
    kalan = [k for k in eski_kayitlar if parse_timestamp(k["karar"]) >= sinir]
    akis = sorted(yeniler + kalan, key=lambda k: (k["karar"], k["olay_zamani"]), reverse=True)
    return {"surum": SURUM, "guncelleme": iso_utc(simdi), "bildirimler": akis[:AKIS_UZUNLUGU]}, gonderilecek


def _oturum(yontem: str) -> requests.Session:
    """Geçici hatalarda yeniden deneyen oturum.

    POST'ta istek gönderildikten sonraki okuma hatası yeniden denenmez: FCM
    mesajı almış olabilir ve ikinci deneme aynı bildirimi iki kez düşürür.
    429/5xx yanıtında FCM mesajı teslim etmemiştir; onlar yeniden denenir.
    """
    oturum = requests.Session()
    oturum.mount("https://", HTTPAdapter(max_retries=Retry(
        total=4, read=0 if yontem == "POST" else None, backoff_factor=2,
        status_forcelist=(429, 500, 502, 503, 504), allowed_methods=frozenset({yontem}),
        respect_retry_after_header=True, raise_on_status=False,
    )))
    return oturum


def _akis_denetle(akis: Any) -> dict[str, Any]:
    if not isinstance(akis, dict) or akis.get("surum") != SURUM or not isinstance(akis.get("bildirimler"), list):
        surum = akis.get("surum") if isinstance(akis, dict) else None
        raise ValueError(f"beklenmeyen bildirim akışı biçimi (surum={surum!r})")
    return akis


def onceki_akisi_dosyadan(yol: str) -> dict[str, Any] | None:
    """Önceki yayının bildirimler.json'u (Actions önbelleğinden); dosya yoksa None."""
    if not os.path.exists(yol):
        return None
    return _akis_denetle(_json_oku(yol))


def onceki_akisi_oku(url: str, oturum: requests.Session | None = None) -> dict[str, Any] | None:
    """Yayındaki bildirimler.json; yoksa (404) None. Başka her hata istisnadır.

    Yalnızca yerelde deneme için: Pages CDN'i 10 dk önbelleğe alır ve sorgu
    dizesini yok sayar, otomasyon önceki akışı önbellekten okur.
    """
    oturum = oturum or _oturum("GET")
    yanit = oturum.get(url, timeout=30)
    if yanit.status_code == 404:
        return None
    yanit.raise_for_status()
    return _akis_denetle(yanit.json())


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
    """Servis hesabından FCM erişim belirteci (google-auth yalnızca burada gerekir)."""
    from google.auth.transport.requests import Request
    from google.oauth2 import service_account

    kimlik = service_account.Credentials.from_service_account_info(hesap, scopes=[FCM_KAPSAMI])
    kimlik.refresh(Request())
    return kimlik.token


def gonder(
    mesajlar: Iterable[Mapping[str, str]],
    proje: str,
    belirtec: str,
    oturum: requests.Session | None = None,
) -> list[tuple[str, str]]:
    """Mesajları sırayla gönderir; başarısızları [(konu, neden)] olarak döner."""
    oturum = oturum or _oturum("POST")
    adres = f"https://fcm.googleapis.com/v1/projects/{proje}/messages:send"
    basliklar = {"Authorization": f"Bearer {belirtec}", "Content-Type": "application/json; charset=UTF-8"}
    hatalar = []
    for mesaj in mesajlar:
        try:
            yanit = oturum.post(adres, headers=basliklar, json=fcm_mesaji(mesaj), timeout=30)
        except requests.RequestException as hata:
            hatalar.append((mesaj["konu"], type(hata).__name__))
            continue
        if yanit.status_code != 200:
            hatalar.append((mesaj["konu"], f"HTTP {yanit.status_code}: {yanit.text[:200]}"))
    return hatalar


def _json_oku(yol: str) -> Any:
    with open(yol, encoding="utf-8") as dosya:
        return json.load(dosya)


def _json_yaz(yol: str, icerik: Any) -> None:
    gecici = f"{yol}.tmp"
    with open(gecici, "w", encoding="utf-8") as dosya:
        json.dump(icerik, dosya, ensure_ascii=False, separators=(",", ":"))
    os.replace(gecici, yol)


def karar_komutu(args: argparse.Namespace, okuyucu: Callable[[str], dict[str, Any] | None] | None = None,
                 simdi: datetime | None = None) -> int:
    yayin = os.path.join(args.klasor, "v1")
    ozet = _json_oku(os.path.join(yayin, "ozet.json"))
    iller = {il: _json_oku(os.path.join(yayin, *bilgi["dosya"].split("/")))["yakitlar"]
             for il, bilgi in ozet["iller"].items()}
    if okuyucu is None:
        okuyucu = onceki_akisi_dosyadan if args.onceki_dosya else onceki_akisi_oku
    kaynak = args.onceki_dosya or args.onceki_url
    try:
        onceki = okuyucu(kaynak)
    except (OSError, requests.RequestException, ValueError) as hata:
        print(f"[FAIL] Önceki bildirim akışı okunamadı ({type(hata).__name__}: {hata}); karar verilmedi.")
        return 1
    if onceki is None:
        print(f"[WARN] Önceki bildirim akışı yok ({kaynak}): ilk kurulum, bugünkü olaylar gönderilmeden yazılır.")
    akis, gonderilecek = karar_ver(ozet, iller, onceki, simdi or datetime.now(timezone.utc), args.gonder)
    _json_yaz(os.path.join(yayin, "bildirimler.json"), akis)
    _json_yaz(os.path.join(args.klasor, "gonderilecek.json"), {"mesajlar": gonderilecek})
    yeni = [k for k in akis["bildirimler"] if k["karar"] == akis["guncelleme"]]
    for kayit in yeni:
        gecikme = parse_timestamp(kayit["karar"]) - parse_timestamp(kayit["olay_zamani"])
        print(f"[OK] {kayit['gonderim']}: {kayit['baslik']} ({kayit['konu_sayisi']} konu, "
              f"olaydan {gecikme.total_seconds() / 3600:.1f} sa sonra)")
        if kayit["tur"] == "gerceklesti" and kayit["konu_sayisi"] == 0:
            # Akışta görünür ama telefona gitmez: il özetinde olayın markalarının
            # son değişimi bu olay değil (ör. olaydan sonra yeniden değişti).
            print(f"[WARN] {kayit['kimlik']}: hiçbir ilde eşleşen değişim yok, mesaj üretilmedi.")
    print(f"[OK] {len(yeni)} yeni bildirim, {len(gonderilecek)} mesaj; akışta {len(akis['bildirimler'])} kayıt.")
    return 0


def gonder_komutu(args: argparse.Namespace, belirtec_al: Callable[[Mapping[str, Any]], str] = erisim_belirteci,
                  oturum: requests.Session | None = None) -> int:
    mesajlar = _json_oku(args.dosya)["mesajlar"]
    if not mesajlar:
        print("[OK] Gönderilecek bildirim yok.")
        return 0
    ham = os.environ.get("FIREBASE_SERVICE_ACCOUNT", "").strip()
    if not ham:
        print(f"[FAIL] FIREBASE_SERVICE_ACCOUNT yok; {len(mesajlar)} mesaj gönderilemedi.")
        return 1
    hesap = json.loads(ham)
    hatalar = gonder(mesajlar, hesap["project_id"], belirtec_al(hesap), oturum)
    for konu, neden in hatalar:
        print(f"[FAIL] {konu}: {neden}")
    print(f"[{'FAIL' if hatalar else 'OK'}] {len(mesajlar) - len(hatalar)}/{len(mesajlar)} mesaj gönderildi.")
    return 1 if hatalar else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Zam ve indirim bildirimleri: karar ve gönderim.")
    alt = parser.add_subparsers(dest="komut", required=True)
    k = alt.add_parser("karar", help="yeni bildirimleri seç, akışı ve gönderilecekleri yaz")
    k.add_argument("--klasor", required=True, help="yayın kökü (içinde v1/ olan klasör)")
    onceki = k.add_mutually_exclusive_group(required=True)
    onceki.add_argument("--onceki-dosya", help="önceki yayının bildirimler.json'u (Actions önbelleği); yoksa ilk kurulum")
    onceki.add_argument("--onceki-url", help="yayındaki bildirimler.json adresi (yalnızca yerelde: CDN önbelleği)")
    k.add_argument("--gonder", action="store_true", help="Firebase anahtarı var; mesajları planla")
    g = alt.add_parser("gonder", help="gonderilecek.json'daki mesajları Firebase'e gönder")
    g.add_argument("--dosya", required=True)
    args = parser.parse_args(argv)
    return karar_komutu(args) if args.komut == "karar" else gonder_komutu(args)


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    sys.exit(main())
