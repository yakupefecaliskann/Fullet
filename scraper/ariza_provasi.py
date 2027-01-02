"""Arıza provası: fiyat koşusunun tamamını sahte internet ve sahte veritabanıyla çalıştırır.

`run_all_bots.main` ve botların kendi dosyaları olduğu gibi koşar; yalnızca üç uç
sahtedir: HTTP (kaynak siteler ve Discord), Supabase (bellekte) ve bekleme. Ağa ve
canlı veriye çıkış yoktur: tanınmayan adrese giden istek hata verir.

Yalnızca testler kullanır (test_ariza_provasi.py).
"""
from __future__ import annotations

import contextlib
import copy
import html
import io
import json
import os
import re
import runpy
import subprocess
import sys
import unittest.mock
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable
from urllib.parse import parse_qs, urlsplit

import requests

import backend_health_check  # noqa: F401 - supabase tutan modüller yüklü olmalı (Prova.__enter__)
import database_writes  # noqa: F401
import epdk_bot
import epdk_sayfa
import matching  # noqa: F401
import ops_report
import quarantine_old_prices  # noqa: F401
import run_all_bots
import sanity_gate
import station_inventory_common  # noqa: F401
import yedek_fiyat  # noqa: F401
from freshness import now_utc, parse_timestamp
from il_adlari import IL_KODLARI
from normalization import PROVINCES, normalize_city

BENZIN, MOTORIN, LPG = "Kursunsuz 95", "Motorin", "LPG"
PO, TOTAL, AYTEMIZ, TP, SHELL, OPET = (
    "Petrol Ofisi", "TotalEnergies", "Aytemiz", "Türkiye Petrolleri", "Shell", "Opet")
MARKALAR = (PO, TOTAL, AYTEMIZ, TP, SHELL, OPET)
SITE = {PO: "www.petrolofisi.com.tr", AYTEMIZ: "www.aytemiz.com.tr", TP: "www.tppd.com.tr",
        TOTAL: "apimobile.guzelenerji.com.tr", SHELL: "pompafiyat.turkiyeshell.com"}
SERVIS, SAYFA = "lisansws.epdk.gov.tr", "bildirim.epdk.gov.tr"
DISCORD = "discord.test"
SEVIYE = {BENZIN: 77.50, MOTORIN: 84.40, LPG: 46.20}
ILLER = sorted(PROVINCES)
_PO_UNVANI = "PETROL OFİSİ ANONİM ŞİRKETİ"
_KODDAN_IL = {kod: il for il, kod in IL_KODLARI.items()}
_EPDK_ADI = {**{marka: ad for ad, marka in epdk_bot.MARKALAR.items()},
             **{marka: ad for ad, marka in epdk_bot.YEDEK_MARKALAR.items()}}


def _tl(fiyat: float) -> str:
    return f"{fiyat:.2f}".replace(".", ",")


class Internet:
    """Kaynak siteler. `ariza[alan adı]`: durum kodu, istisna ya da (istek, yanıt metni) → yanıt metni."""

    def __init__(self) -> None:
        self.seviye = {marka: dict(SEVIYE) for marka in MARKALAR}
        self.ariza: dict[str, Any] = {}
        self.il_fiyati: dict[tuple[str, str, str], float] = {}  # (marka, il, yakıt) → tek ile özel fiyat
        self.iller = {marka: list(ILLER) for marka in MARKALAR}
        self.bildirim_gunu = datetime.now(epdk_bot.TSI).date()
        self.istekler: Counter = Counter()
        self.sorulan: list[tuple[str, str]] = []  # EPDK sayfasındaki (marka, yakıt) sorguları
        self.discord: list[str] = []
        self._sonuclar: list[list[str]] = []  # ViewState → sorgunun satırları

    def fiyat(self, marka: str, il: str, yakit: str) -> float:
        ozel = self.il_fiyati.get((marka, il, yakit))
        return ozel if ozel is not None else round(self.seviye[marka][yakit] + ILLER.index(il) % 20 / 100, 2)

    def yanitla(self, istek: requests.PreparedRequest) -> requests.Response:
        ev = urlsplit(istek.url).hostname or ""
        self.istekler[ev] += 1
        sayfalar: dict[str, Callable[[requests.PreparedRequest], str]] = {
            SITE[PO]: self._po, SITE[AYTEMIZ]: self._aytemiz, SITE[TP]: self._tp, SITE[TOTAL]: self._total,
            SITE[SHELL]: self._shell,
            SERVIS: self._servis, SAYFA: self._epdk_sayfasi, DISCORD: self._discord,
            "news.google.com": lambda _: _RSS,
        }
        if ev not in sayfalar:
            raise AssertionError(f"Provada tanınmayan adres: {istek.url}")
        ariza = self.ariza.get(ev)
        if isinstance(ariza, Exception):
            raise ariza
        if isinstance(ariza, int):
            return _yanit(istek, ariza, "")
        metin = sayfalar[ev](istek)
        if ariza is not None:
            metin = ariza(istek, metin)
        return metin if isinstance(metin, requests.Response) else _yanit(istek, 200, metin)

    def _po(self, _) -> str:
        basliklar = ("Şehir", "V/Max Kurşunsuz 95", "V/Max Diesel", "Gazyağı", "Kalorifer Yakıtı", "Fuel Oil",
                     "PO/gaz Otogaz")
        satirlar = []
        for il in self.iller[PO]:
            for ad in (("ISTANBUL (AVRUPA)", "ISTANBUL (ANADOLU)") if il == "ISTANBUL" else (il,)):
                sayilar = (self.fiyat(PO, il, BENZIN), self.fiyat(PO, il, MOTORIN), 69.25, 59.45, 48.02,
                           self.fiyat(PO, il, LPG))
                satirlar.append(f"<tr><td>{ad}</td>" + "".join(f"<td>{f:.2f} TL/LT</td>" for f in sayilar) + "</tr>")
        return ("<table><tr>" + "".join(f"<th>{b}</th>" for b in basliklar) + "</tr>" + "".join(satirlar) + "</table>")

    def _aytemiz(self, istek) -> str:
        if "/api/archive/" in istek.url:
            il = self.iller[AYTEMIZ][int(parse_qs(urlsplit(istek.url).query)["cityId"][0])]
            adlar = ("İstanbul / Avrupa", "İstanbul / Anadolu", "Kadıköy") if il == "ISTANBUL" else (il, "Bir İlçe")
            return json.dumps([{"City": il, "County": ad, "Price1": self.fiyat(AYTEMIZ, il, BENZIN),
                                "Price3": self.fiyat(AYTEMIZ, il, MOTORIN), "Price10": 46.7} for ad in adlar])
        if istek.url.endswith("arsiv-fiyat-listesi"):
            return (f'<select id=ContentPlaceHolder1_C002_ddlDatePompa><option value="{self.bildirim_gunu}">x</select>'
                    "<select id=ContentPlaceHolder1_C002_selCities>" + "".join(
                        f"<option value={no}>{il} " for no, il in enumerate(self.iller[AYTEMIZ])) + "</select>")
        # Site hücreleri kapatmıyor (</td> yok).
        basliklar = ("İl", "Benzin (Aytemiz Optimum Kurş. 95 Oktan) (TL/lt)", "Motorin (Aytemiz Dizel) (TL/lt)",
                     "Motorin (Aytemiz Optimum Euro Dizel) (TL/lt)", "Kalorifer Yakıtı (TL/kg)", "Fuel Oil (TL/kg)")
        satirlar = [
            f'<tr><td><a href="x">{il}</a>' + "".join(f"<td>{_tl(f)}" for f in (
                self.fiyat(AYTEMIZ, il, BENZIN), self.fiyat(AYTEMIZ, il, MOTORIN), self.fiyat(AYTEMIZ, il, MOTORIN),
                54.76, 44.16))
            for il in self.iller[AYTEMIZ]]
        return ('<table id="fuel-price-table"><thead><tr>' + "".join(f"<th>{b}" for b in basliklar) + "<tbody>"
                + "".join(satirlar) + "</table>")

    def _tp(self, istek) -> str:
        yol = urlsplit(istek.url).path.strip("/")
        if yol == "akaryakit-fiyatlari":
            return "".join(f'<a href="/{il.lower()}-akaryakit-fiyatlari">{il}</a>' for il in self.iller[TP])
        il = yol.replace("-akaryakit-fiyatlari", "").upper()
        fiyatlar = (_tl(self.fiyat(TP, il, BENZIN)), "-", _tl(self.fiyat(TP, il, MOTORIN)))
        ilceler = ("KADIKOY", "SISLI") if il == "ISTANBUL" else ("MERKEZ",)
        return ("<table><tr><th>İLÇE</th><th>KURŞUNSUZ BENZİN (TL/LT)</th><th>GAZ YAĞI (TL/LT)</th>"
                "<th>MOTORİN (TL/LT)</th></tr>" + "".join(
                    f"<tr><td>{ilce}</td>" + "".join(f"<td>{f}</td>" for f in fiyatlar) + "</tr>"
                    for ilce in (il, *ilceler)) + "</table>")

    def _total(self, istek) -> str:
        yol = urlsplit(istek.url).path
        if yol.endswith("fuel_price_cities"):
            return json.dumps([{"city_id": ILLER.index(il), "city_name": il, "active": True}
                               for il in self.iller[TOTAL]])
        il = ILLER[int(yol.rsplit("/", 1)[1])]
        ilceler = ("KADIKOY", "SISLI") if il == "ISTANBUL" else ("MERKEZ",)
        return json.dumps([{"county_name": ilce, "kursunsuz_95_excellium_95": self.fiyat(TOTAL, il, BENZIN),
                            "motorin": self.fiyat(TOTAL, il, MOTORIN), "otogaz": 0} for ilce in ilceler])

    def _shell(self, istek) -> str:
        if urlsplit(istek.url).path.endswith("sources"):
            return json.dumps({"EFFECTIVE_DATE": {"content": f"{self.bildirim_gunu:%d.%m.%Y}"}})
        adlar = {"37  ": "K.Benzin&nbsp;95&nbsp;Oktan</br>(TL/Lt)&nbsp;</br>Shell&nbsp;V-Power&nbsp;",
                 "34  ": "Motorin&nbsp;</br>(TL/Lt)&nbsp;</br>Shell&nbsp;V-Power&nbsp;Diesel&nbsp;",
                 "73  ": "Yüksek</br>Kükürtlü</br>Fuel&nbsp;Oil</br>(TL/Kg)",
                 "5   ": "Otogaz&nbsp;</br>(TL/Lt)</br>Shell&nbsp;Autogas&nbsp;LPG"}
        return json.dumps({
            "products": [{"fepProductCode": kod, "webProductName": ad} for kod, ad in adlar.items()],
            "groups": [{"cityName": il, "counties": [
                {"countyName": ilce, "prices": {"37  ": self.fiyat(SHELL, il, BENZIN), "73  ": 42.57,
                                                "34  ": self.fiyat(SHELL, il, MOTORIN), "5   ": 47.36}}
                for ilce in (("KADIKOY", "SISLI") if il == "ISTANBUL" else ("MERKEZ",))]}
                for il in self.iller[SHELL]]})

    def _servis(self, istek) -> str:
        if "LPGTarife" in istek.url:
            kod = re.findall(r"<parametreler>([^<]+)</parametreler>", istek.body.decode("utf-8"))[-1]
            il = "ISTANBUL" if kod in ("341", "342") else _KODDAN_IL[kod]
            satir = f"<Row><c1>Otogaz</c1><c2>{_PO_UNVANI}</c2><c3>{self.fiyat(PO, il, LPG)}</c3></Row>"
            return f"<e><return>{html.escape(f'<r>{satir}</r>')}</return></e>"
        kod = re.findall(r"<parametreler>([^<]+)</parametreler>", istek.body.decode("utf-8"))[-1]
        ad = {"341": "İSTANBUL (ANADOLU)", "342": "İSTANBUL (AVRUPA)"}.get(kod) or _KODDAN_IL[kod]
        il = "ISTANBUL" if kod in ("341", "342") else ad
        govde = "".join(
            f"<{epdk_bot.SATIR_ETIKETI}><Il>{ad}</Il><FirmaMarkasi>{_EPDK_ADI[marka]}</FirmaMarkasi>"
            f"<YakitTipi>{epdk_yakiti}</YakitTipi><Fiyat>{self.fiyat(marka, il, yakit)}</Fiyat>"
            f"<Tarih>{self.bildirim_gunu.isoformat()}</Tarih></{epdk_bot.SATIR_ETIKETI}>"
            for marka in MARKALAR if il in self.iller[marka]
            for epdk_yakiti, yakit in epdk_bot.YAKITLAR.items())
        return f"<e><return>{html.escape(f'<r>{govde}</r>')}</return></e>"

    def _epdk_sayfasi(self, istek) -> str:
        lpg = istek.url == epdk_sayfa.LPG.adres
        markalar = {PO: _PO_UNVANI} if lpg else _EPDK_ADI
        yakitlar = {"Otogaz": LPG} if lpg else epdk_bot.YAKITLAR
        if istek.method == "GET":
            secim = lambda ad, *d: f'<select name="f:{ad}">' + "".join(  # noqa: E731
                f'<option value="{x}">{x}</option>' for x in d) + "</select>"
            return ('<input name="f:t1" type="text" aria-required="true" />' + secim("m", "Tümü", *markalar.values())
                    + '<input name="f:t2" type="text" aria-required="true" />' + secim("b", "Tümü", "ANKARA")
                    + secim("y", "Tümü", *yakitlar)
                    + '<button name="f:sor"><span>Sorgula</span></button>'
                    '<input type="hidden" name="javax.faces.ViewState" value="d0" />')
        alan = {ad: degerler[0] for ad, degerler in parse_qs(istek.body).items()}
        ilk = int(alan.get(f"{epdk_sayfa.TABLO}_first", 0))
        durum, toplam = alan["javax.faces.ViewState"], ""
        if not ilk:
            marka = next(m for m, ad in markalar.items() if ad == alan["f:m"])
            self.sorulan.append((marka, alan["f:y"]))
            bas, bit = (datetime.strptime(alan[f"f:{t}"], "%d.%m.%Y").date() for t in ("t1", "t2"))
            self._sonuclar.append([
                "".join(f"<td>{h}</td>" for h in (*((gun_metni,) if not lpg else ()), ad, alan["f:m"], alan["f:y"],
                                                  round(self.fiyat(marka, il, yakitlar[alan["f:y"]]) - eski / 10, 2),
                                                  *((gun_metni,) if lpg else ())))
                # Her marka üç haftada dokuz kez bildirir (2 Ocak 2027 ölçümü: 738 kayıt / 82 bölge).
                for eski in range(9) if bas <= (gun := self.bildirim_gunu - timedelta(days=2 * eski)) <= bit
                for gun_metni in (f"{gun:%d.%m.%Y}",)
                for il in self.iller[marka]
                for ad in (("İSTANBUL (AVRUPA)", "İSTANBUL (ANADOLU)") if il == "ISTANBUL" else (il,))])
            durum = str(len(self._sonuclar) - 1)
            toplam = f"(Toplam Kayıt Sayısı: {len(self._sonuclar[-1])}) "
        return toplam + "".join(f'<tr data-ri="{ilk + i}">{s}</tr>' for i, s in
                                enumerate(self._sonuclar[int(durum)][ilk:ilk + epdk_sayfa.SAYFA_BOYU])) + (
                                    f'<u id="ViewState:0"><![CDATA[{durum}]]></u>')

    def _discord(self, istek) -> str:
        self.discord.append(json.loads(istek.body)["embeds"][0]["title"])
        return ""


_RSS = ("<rss><channel><item><title>Motorine zam bekleniyor - Gazete</title><link>https://haber.test/1</link>"
        "<pubDate>Sat, 02 Jan 2027 10:00:00 GMT</pubDate><source>Gazete</source></item></channel></rss>")


def _yanit(istek, durum: int, metin: str) -> requests.Response:
    yanit = requests.Response()
    yanit.status_code, yanit.url, yanit.request, yanit.encoding = durum, istek.url, istek, "utf-8"
    yanit._content = metin.encode("utf-8")
    return yanit


class SahteSupabase:
    """Botların kullandığı PostgREST işlemlerinin bellekteki karşılığı."""

    def __init__(self) -> None:
        self.tablolar: dict[str, list[dict[str, Any]]] = {
            "istasyonlar": [], "fiyatlar": [], "system_alerts": [], "bot_runs": [], "haberler": []}
        self.hata: Callable[[str, str], bool] = lambda tablo, islem: False

    def table(self, ad: str) -> "_Sorgu":
        return _Sorgu(self, ad)


class _Sorgu:
    def __init__(self, db: SahteSupabase, tablo: str) -> None:
        self.db, self.tablo = db, tablo
        self.islem, self.veri, self.cakisma = "select", None, "id"
        self.suzgecler: list[Callable[[dict], bool]] = []
        self.siralama: tuple[str, bool] | None = None
        self.dilim = slice(None)
        self.kolonlar, self._ters = "", False

    def _suz(self, sart: Callable[[dict], bool]) -> "_Sorgu":
        ters, self._ters = self._ters, False
        self.suzgecler.append((lambda s: not sart(s)) if ters else sart)
        return self

    @property
    def not_(self) -> "_Sorgu":
        self._ters = True
        return self

    def select(self, kolonlar: str = "*", **_) -> "_Sorgu":
        self.kolonlar = kolonlar
        return self

    def _yaz(self, islem: str, veri: Any) -> "_Sorgu":
        self.islem, self.veri = islem, veri
        return self

    def insert(self, veri): return self._yaz("insert", veri)
    def update(self, veri): return self._yaz("update", veri)

    def upsert(self, veri, on_conflict="id"):
        self.cakisma = on_conflict
        return self._yaz("upsert", veri)

    def eq(self, k, d):
        if k.startswith("istasyonlar."):  # iç birleştirilen tablonun sütunu
            uygun = {s["id"] for s in self.db.tablolar["istasyonlar"] if s.get(k.split(".")[1]) == d}
            return self._suz(lambda s: s["istasyon_id"] in uygun)
        return self._suz(lambda s: s.get(k) == d)

    def neq(self, k, d): return self._suz(lambda s: s.get(k) != d)
    def in_(self, k, d): return self._suz(lambda s, d=frozenset(d): s.get(k) in d)
    def lt(self, k, d): return self._suz(lambda s: s.get(k) is not None and parse_timestamp(s[k]) < parse_timestamp(d))

    def like(self, k, desen):
        kalip = re.compile(".*".join(map(re.escape, desen.split("%"))) + r"\Z", re.S | re.I)
        return self._suz(lambda s: bool(kalip.match(str(s.get(k) or ""))))

    ilike = like

    def order(self, k, desc=False):
        self.siralama = (k, desc)
        return self

    def range(self, bas, son):
        self.dilim = slice(bas, son + 1)
        return self

    def limit(self, n):
        self.dilim = slice(0, n)
        return self

    def execute(self) -> SimpleNamespace:
        if self.db.hata(self.tablo, self.islem):
            raise ConnectionError(f"prova: {self.tablo} {self.islem} düştü")
        satirlar = self.db.tablolar[self.tablo]
        if self.islem in ("insert", "upsert"):
            yeni = self.veri if isinstance(self.veri, list) else [self.veri]
            anahtar = self.cakisma.split(",")
            dizin = {tuple(s.get(k) for k in anahtar): s for s in satirlar} if self.islem == "upsert" else {}
            for satir in yeni:
                eski = dizin.get(tuple(satir.get(k) for k in anahtar))
                if eski is not None:
                    eski.update(satir)
                else:
                    satirlar.append({"id": len(satirlar) + 1, **copy.deepcopy(satir)})
            return SimpleNamespace(data=yeni)
        secilen = [s for s in satirlar if all(f(s) for f in self.suzgecler)]
        if self.islem == "update":
            for satir in secilen:
                satir.update(copy.deepcopy(self.veri))
            return SimpleNamespace(data=secilen)
        if self.siralama:
            k, ters = self.siralama
            secilen.sort(key=lambda s: str(s.get(k)) if k != "id" else s["id"], reverse=ters)
        secilen = [dict(s) for s in secilen[self.dilim]]
        if "istasyonlar!inner" in self.kolonlar:
            istasyonlar = {s["id"]: s for s in self.db.tablolar["istasyonlar"]}
            for satir in secilen:
                satir["istasyonlar"] = istasyonlar[satir["istasyon_id"]]
        return SimpleNamespace(data=secilen)


class Prova:
    """Bir ortamda art arda fiyat koşuları. `with Prova() as p:` içinde kullanılır."""

    def __init__(self) -> None:
        self.net, self.db = Internet(), SahteSupabase()
        self.gunluk, self.cikis = "", {}
        kimlik = 0
        for marka in MARKALAR:
            for il in ILLER:
                for ilce in ("KADIKOY", "SISLI") if il == "ISTANBUL" else ("MERKEZ",):
                    kimlik += 1
                    self.db.tablolar["istasyonlar"].append({
                        "id": kimlik, "marka": marka, "isim": f"{marka} {il} {ilce}", "il": il, "ilce": ilce,
                        "aktif": True, "visibility_status": "visible", "veri_kaynagi": "find.shell.com/tr/fuel"})

    def __enter__(self) -> "Prova":
        self._yigin = contextlib.ExitStack()
        yama = unittest.mock.patch
        for ad, modul in list(sys.modules.items()):
            if hasattr(modul, "supabase") and ad != "supabase" and not ad.startswith("supabase."):
                self._yigin.enter_context(yama.object(modul, "supabase", self.db))
        gecici = self._yigin.enter_context(_gecici_klasor())
        ortam = {"FULLET_ALLOW_DB_WRITE": "1", "FULLET_DRY_RUN": "0", "DISCORD_WEBHOOK_URL": f"https://{DISCORD}/x",
                 "TMPDIR": gecici, "TEMP": gecici, "TMP": gecici}
        for y in (yama.dict(os.environ, ortam), yama("tempfile.tempdir", None),
                  yama("requests.adapters.HTTPAdapter.send", lambda _, istek, **__: self.net.yanitla(istek)),
                  yama("time.sleep", self._bekle),
                  yama.object(run_all_bots, "_run_bot_group", self._grup),
                  yama.object(run_all_bots.subprocess, "run", self._alt_surec),
                  yama.dict(ops_report.MIN_ACTIVE_STATIONS, {m: 1 for m in ops_report.MIN_ACTIVE_STATIONS})):
            self._yigin.enter_context(y)
        self._sira: list[Callable[[], None]] = []
        return self

    def __exit__(self, *hata) -> None:
        self._yigin.__exit__(*hata)

    def _bekle(self, sn: float) -> None:
        # Üretimde botlar aynı anda çalışır: biri kapıda teyit beklerken öbürleri ilerler.
        if sn == sanity_gate.TEYIT_BEKLEMESI_SN:
            while self._sira:
                self._sira.pop(0)()

    def _grup(self, botlar, *, failures, outages, mode) -> None:
        def kos(bot):
            sonuc = run_all_bots.run_bot_with_retries(bot, 1, mode)
            if sonuc != run_all_bots.OUTCOME_OK:
                failures.append(bot)
        self._sira = [lambda bot=bot: kos(bot) for bot in botlar]
        while self._sira:
            self._sira.pop(0)()

    def _alt_surec(self, komut, **_) -> subprocess.CompletedProcess:
        betik = Path(komut[1])
        cikti, kod = io.StringIO(), 0
        with contextlib.redirect_stdout(cikti), unittest.mock.patch.object(sys, "argv", [str(betik), *komut[2:]]):
            try:
                runpy.run_path(str(betik), run_name="__main__")
            except SystemExit as cikis:
                kod = cikis.code or 0
            except ConnectionError:  # yakalanmayan hata süreci düşürür
                kod = 1
        self.cikis[betik.name] = kod
        self.gunluk += cikti.getvalue()
        return subprocess.CompletedProcess(komut, kod, cikti.getvalue(), "")

    def kos(self) -> int:
        """Bir fiyat koşusu ve ardından canlı rapor; koşunun çıkış kodu döner."""
        self.gunluk, self.cikis = "", {}
        self.net.istekler.clear()
        self.net.sorulan.clear()
        self.net.discord.clear()
        ust = io.StringIO()
        with contextlib.redirect_stdout(ust), unittest.mock.patch.object(sys, "argv", ["run", "--mode", "prices"]):
            kod = run_all_bots.main()
            try:
                self.cikis["ops_report.py"] = ops_report.main()
            except ConnectionError:  # veritabanı kapalı: üretimde adım kırmızı biter
                self.cikis["ops_report.py"] = 1
        self.gunluk += ust.getvalue()
        return kod

    def fiyatlar_eskiden_beri_ayni(self) -> None:
        """Son değişim üç gün öncedir: yedek, kayıtlı fiyatın değiştiği günün bildirimini yazmaz."""
        for satir in self.db.tablolar["fiyatlar"]:
            satir["son_guncelleme"] = (now_utc() - timedelta(days=3)).isoformat()

    def zaman_gecir(self, saat: float) -> None:
        """Kayıtlı bütün zamanları geriye iter ve tazelik kuralının işini yapar."""
        def geri(deger):
            an = parse_timestamp(deger)
            return (an - timedelta(hours=saat)).isoformat() if an else deger
        for satir in self.db.tablolar["fiyatlar"]:
            for alan in ("son_dogrulama", "son_guncelleme"):
                satir[alan] = geri(satir.get(alan))
        for alarm in self.db.tablolar["system_alerts"]:
            if "an" in alarm["metadata"]:
                alarm["metadata"]["an"] = geri(alarm["metadata"]["an"])
        self.net.bildirim_gunu -= timedelta(days=int(saat // 24))

    def fiyatlar(self, marka: str, yakit: str) -> dict[str, tuple[float, str]]:
        """İl → (fiyat, durum)."""
        iller = {s["id"]: s["il"] for s in self.db.tablolar["istasyonlar"] if s["marka"] == marka}
        return {iller[s["istasyon_id"]]: (float(s["fiyat"]), s["price_status"])
                for s in self.db.tablolar["fiyatlar"] if s["istasyon_id"] in iller and s["yakit_tipi"] == yakit}

    def durumlar(self, marka: str, yakit: str) -> Counter:
        return Counter(durum for _, durum in self.fiyatlar(marka, yakit).values())

    def yanlis(self, marka: str, yakit: str, dogru: Callable[[str], set[float]]) -> list[str]:
        """Gösterilen fiyatı `dogru(il)` kümesinde olmayan iller."""
        return [il for il, (fiyat, durum) in self.fiyatlar(marka, yakit).items()
                if durum != "unknown" and fiyat not in dogru(il)]

    def alarmlar(self) -> set[tuple[str, str]]:
        return {(a["severity"], a["title"]) for a in self.db.tablolar["system_alerts"] if a["status"] == "open"}


@contextlib.contextmanager
def _gecici_klasor():
    import tempfile
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as klasor:
        yield klasor
