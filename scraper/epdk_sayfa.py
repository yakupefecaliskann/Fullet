"""EPDK'nın herkese açık fiyat sorgu sayfaları: epdk_bot'un (AKARYAKIT) ve epdk_lpg'nin (LPG) yedeği.

epdk_bot fiyatı EPDK'nın web servisinden okur. Servis 1 Ocak 2027 gecesinden
itibaren yaklaşık bir gün 503 verdi; aynı bildirimleri gösteren bu sayfa ise
açıktı. 2 Ocak 2027 ölçümü: Shell ve Opet'in iki yakıtında, 82 bölgenin 328
fiyatının hepsi servisten son okunan fiyatla birebir aynıydı; LPG'de
karşılaştırılan 235 il × marka fiyatının da hepsi aynıydı.

Sayfa JSF/PrimeFaces formudur, makine için yapılmamıştır; bu yüzden yalnızca servis
okunamayınca kullanılır. Alan adları (`j_idt32` gibi) sayfa yeniden derlenince
değişir: alanlar adlarından değil, içlerindeki seçeneklerden tanınır. Beklenen yapı
yoksa ValueError verilir, tahmin yürütülmez.

Yük: sayfa yanıt başına 10 satır verir. Üç haftalık liste marka × yakıt başına ~75
istekti (2 Ocak 2027: koşu başına ~300, altı marka sorulurken ~750). Fiyat zaten her
ilin EN YENİ bildirimidir; bu yüzden son günlerden başlanır ve bütün bölgeler bulununca
durulur (`en_yenileri_oku`). İstekler tek tek ve aralıklı gider. Sayfa isteği
reddederse (2 Ocak 2027, GitHub sunucusuna 418) aynı makinede bir daha sorulmaz.
"""
from __future__ import annotations

import html
import re
import tempfile
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Iterable

from http_utils import ErisimReddi, build_session, yaniti_denetle

_KOK = "https://bildirim.epdk.gov.tr/bildirim-portal/faces/pages/tarife/"


@dataclass(frozen=True)
class Rapor:
    adres: str
    sutunlar: tuple[str, ...]  # sonuç tablosunun sütunları, sayfadaki sırayla


AKARYAKIT = Rapor(_KOK + "petrol/illereGorePetrolAkaryakitFiyatSorgula.xhtml",
                  ("Tarih", "Il", "FirmaMarkasi", "YakitTipi", "Fiyat"))
# LPG'de "marka", dağıtıcının ticari unvanıdır.
LPG = Rapor(_KOK + "lpg/illereGoreLPGFiyatSorgula.xhtml",
            ("Il", "FirmaMarkasi", "YakitTipi", "Fiyat", "Tarih"))
TABLO = "listFiyatDetay"
SONUC_ALANLARI = "akaryakitSorguSonucu messages"
HEPSI = "Tümü"
# Sunucu daha büyük sayfa isteğine boş yanıt veriyor (20, 50, 100 ve 738 denendi).
SAYFA_BOYU = 10
ISTEK_ARASI_SN = 0.3
ZAMAN_ASIMI = (5, 30)
# Sorgu önce bu kadar gün geriye bakar; bütün bölgeler çıkmazsa bir sonraki kademe yalnızca
# daha eski günleri sorar. 2 Ocak 2027'de Opet motorininin 82 bölgesi de ilk kademedeydi.
KADEMELER_GUN = (1, 4, 10, 35)
BOLGE_SAYISI = 82  # 81 il, İstanbul iki yaka
# Ret, makinenin geçici klasörüne yazılır: botun ikinci denemesi, yedek_fiyat ve LPG okuması
# ayrı süreçlerdir ve aynı sunucudan aynı yanıtı alırlardı. Sonraki koşu yeni bir makinededir.
RED_DOSYASI = "fullet_epdk_sayfa_reddi"
RED_SURESI_SN = 3600

Satir = dict[str, str]  # SOAP satırıyla aynı alanlar (epdk_bot.satirlari_coz okur)


class SureDoldu(Exception):
    """Botun süre bütçesi bitti; yarım okunan sorgu kullanılmaz."""


def _nitelik(etiket: str, ad: str) -> str:
    bulunan = re.search(rf'\b{ad}="([^"]*)"', etiket)
    return html.unescape(bulunan.group(1)) if bulunan else ""


def _tek(adaylar: list[Any], ne: str) -> Any:
    if len(adaylar) != 1:
        raise ValueError(f"EPDK sayfası değişmiş: {ne} için {len(adaylar)} aday var")
    return adaylar[0]


def formu_coz(sayfa: str, marka: str, yakit: str) -> dict[str, str]:
    """Sorgu formunun alan adları, markanın seçenek değeri ve ilk `ViewState` değeri."""
    secenekler = [
        (_nitelik(bas, "name"), html.unescape(metin).strip(), html.unescape(deger))
        for bas, govde in re.findall(r"(<select\b[^>]*>)(.*?)</select>", sayfa, re.S)
        for deger, metin in re.findall(r'<option value="([^"]*)"[^>]*>([^<]*)', govde)
    ]

    def secim(aranan: str) -> tuple[str, str]:
        """Görünen metni `aranan` olan seçeneğin alan adı ve gönderilecek değeri."""
        return _tek([(ad, deger) for ad, metin, deger in secenekler if metin == aranan], aranan)

    tarihler = [_nitelik(e, "name") for e in re.findall(r"<input\b[^>]*>", sayfa)
                if 'aria-required="true"' in e and 'type="text"' in e]
    if len(tarihler) != 2:
        raise ValueError(f"EPDK sayfası değişmiş: 2 yerine {len(tarihler)} tarih alanı var")
    dugme = _tek([_nitelik(bas, "name") for bas, govde in
                  re.findall(r"(<button\b[^>]*>)(.*?)</button>", sayfa, re.S) if ">Sorgula<" in govde],
                 "Sorgula düğmesi")
    durum = _tek([_nitelik(e, "value") for e in re.findall(r"<input\b[^>]*>", sayfa)
                  if _nitelik(e, "name") == "javax.faces.ViewState"], "ViewState")
    marka_alani, marka_degeri = secim(marka)
    return {
        "form": dugme.rsplit(":", 1)[0], "dugme": dugme, "durum": durum,
        "baslangic": tarihler[0], "bitis": tarihler[1],
        "marka": marka_alani, "marka_degeri": marka_degeri,
        "bolge": secim("ANKARA")[0], "yakit": secim(yakit)[0],
    }


def satirlari_oku(yanit: str, sutunlar: tuple[str, ...]) -> list[Satir]:
    satirlar = []
    for satir in re.findall(r"<tr\b[^>]*\bdata-ri=[^>]*>(.*?)</tr>", yanit, re.S):
        hucreler = [html.unescape(re.sub(r"<[^>]+>", "", h)).strip()
                    for h in re.findall(r"<td\b[^>]*>(.*?)</td>", satir, re.S)]
        if len(hucreler) != len(sutunlar):
            raise ValueError(f"EPDK sayfası değişmiş: satırda {len(sutunlar)} yerine {len(hucreler)} sütun var")
        alan = dict(zip(sutunlar, hucreler))
        alan["Tarih"] = datetime.strptime(alan["Tarih"], "%d.%m.%Y").date().isoformat()
        satirlar.append(alan)
    return satirlar


def sorgula(
    marka: str, yakit: str, baslangic: date, bitis: date,
    sure_doldu: Callable[[], bool] = lambda: False, rapor: Rapor = AKARYAKIT, oturum: Any = None,
) -> list[Satir]:
    """Bir markanın bir yakıttaki bütün bölge bildirimleri (iki gün de dahil).

    Okunan satır sayısı sayfanın yazdığı toplamı tutmazsa hata verir: eksik liste,
    bir ilin yeni bildirimini gözden kaçırıp eski fiyatı güncel gösterebilirdi.
    """
    oturum = oturum or build_session()

    def gonder(alanlar: dict[str, str]) -> str:
        if sure_doldu():
            raise SureDoldu("süre bütçesi doldu")
        time.sleep(ISTEK_ARASI_SN)
        yanit = oturum.post(
            rapor.adres, timeout=ZAMAN_ASIMI,
            headers={"Faces-Request": "partial/ajax", "X-Requested-With": "XMLHttpRequest"},
            data={**secilen, "javax.faces.partial.ajax": "true", "javax.faces.ViewState": form["durum"], **alanlar},
        )
        yaniti_denetle(yanit)
        yeni = re.search(r'ViewState[^>]*><!\[CDATA\[(.*?)\]\]>', yanit.text, re.S)
        if yeni:
            form["durum"] = yeni.group(1)
        return yanit.text

    if sure_doldu():
        raise SureDoldu("süre bütçesi doldu")
    sayfa = oturum.get(rapor.adres, timeout=ZAMAN_ASIMI)
    yaniti_denetle(sayfa)
    form = formu_coz(sayfa.text, marka, yakit)
    secilen = {
        form["form"]: form["form"],
        form["baslangic"]: f"{baslangic:%d.%m.%Y}", form["bitis"]: f"{bitis:%d.%m.%Y}",
        form["marka"]: form["marka_degeri"], form["bolge"]: HEPSI, form["yakit"]: yakit,
    }
    sonuc = gonder({
        "javax.faces.source": form["dugme"], form["dugme"]: form["dugme"],
        "javax.faces.partial.execute": "@all",
        "javax.faces.partial.render": f"{SONUC_ALANLARI} {form['form']}",
    })
    sayi = re.search(r"Toplam Kayıt Sayısı: (\d+)", sonuc)
    if sayi is None:
        raise ValueError("EPDK sayfası değişmiş: sonuçta kayıt sayısı yok")
    toplam = int(sayi.group(1))
    satirlar = satirlari_oku(sonuc, rapor.sutunlar)
    while len(satirlar) < toplam:
        yeni_satirlar = satirlari_oku(gonder({
            "javax.faces.source": TABLO, TABLO: TABLO,
            "javax.faces.partial.execute": TABLO, "javax.faces.partial.render": TABLO,
            f"{TABLO}_pagination": "true", f"{TABLO}_encodeFeature": "true",
            f"{TABLO}_first": str(len(satirlar)), f"{TABLO}_rows": str(SAYFA_BOYU),
        }), rapor.sutunlar)
        if not yeni_satirlar:
            break
        satirlar += yeni_satirlar
    if len(satirlar) != toplam:
        raise ValueError(f"{toplam} kaydın {len(satirlar)} tanesi okundu")
    if any((s["FirmaMarkasi"], s["YakitTipi"]) != (marka, yakit) for s in satirlar):
        raise ValueError("sayfa sorulandan başka marka ya da yakıt döndürdü")
    return satirlar


def en_yenileri_oku(
    marka: str, yakit: str, baslangic: date, bitis: date, sure_doldu: Callable[[], bool], rapor: Rapor,
    oturum: Any, sor: Callable[..., list[Satir]] = sorgula,
) -> list[Satir]:
    """Her bölgenin en yeni bildirimini içeren satırlar; eski günlere ancak eksik bölge varsa bakılır.

    Dar aralık yanlış fiyat veremez: yeniden eskiye gidilir, bir bölgenin ilk bulunan günü en yenisidir.
    """
    satirlar: list[Satir] = []
    son = bitis
    for ilk in [*(g for gun in KADEMELER_GUN if (g := bitis - timedelta(days=gun)) > baslangic), baslangic]:
        satirlar += sor(marka, yakit, ilk, son, sure_doldu, rapor, oturum)
        if len({satir["Il"] for satir in satirlar}) >= BOLGE_SAYISI:
            break
        son = ilk - timedelta(days=1)
    return satirlar


def _red_kaydi() -> Path:
    return Path(tempfile.gettempdir()) / RED_DOSYASI


def reddedildi_mi() -> bool:
    """Sayfa bu makineyi son RED_SURESI_SN içinde reddetti mi."""
    try:
        return time.time() - _red_kaydi().stat().st_mtime < RED_SURESI_SN
    except OSError:
        return False


def bildirimleri_oku(
    markalar: Iterable[str], yakitlar: Iterable[str], baslangic: date, bitis: date,
    sure_doldu: Callable[[], bool] = lambda: False, rapor: Rapor = AKARYAKIT,
    oku: Callable[..., list[Satir]] = en_yenileri_oku,
) -> list[Satir]:
    """Marka × yakıt sorgularının satırları. Düşen sorgu uyarıyla atlanır, ret kalanları da durdurur."""
    if reddedildi_mi():
        print("[WARN] EPDK sorgu sayfası bu makineyi az önce reddetti; yeniden sorulmadı.")
        return []
    oturum = build_session(total_retries=1)
    satirlar: list[Satir] = []
    yakitlar = list(yakitlar)
    for marka, yakit in ((marka, yakit) for marka in markalar for yakit in yakitlar):
        try:
            satirlar += oku(marka, yakit, baslangic, bitis, sure_doldu, rapor, oturum)
        except ErisimReddi as exc:
            _red_kaydi().touch()
            print(f"[FAIL] EPDK sorgu sayfası isteği reddetti, kalan sorgular gönderilmedi: {exc}")
            break
        except SureDoldu as exc:
            print(f"[WARN] EPDK sorgu sayfası: {exc}, {marka} {yakit} ve sonrası okunmadı.")
            break
        except Exception as exc:  # ağ, HTTP ya da değişen sayfa: yalnızca bu sorgu düşer
            print(f"[WARN] EPDK sorgu sayfası {marka} {yakit} okunamadı: {exc}")
    return satirlar
