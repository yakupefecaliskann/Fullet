import contextlib
import io
import json
import re
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

import il_sayfalari as s
from is_akisi_metni import is_blogu, oku

OLUSTURMA = "2026-12-23T22:30:00Z"  # TSİ 24 Aralık 01:30


def _kayit(marka="Opet", fiyat=75.04, **degisen):
    return {"marka": marka, "fiyat": fiyat, "istasyon": 3, "durum": "fresh",
            "son_dogrulama": "2026-12-23T22:19:21Z", "son_degisim": None, **degisen}


def _il(ad="İstanbul", **yakitlar):
    return {"surum": 1, "olusturma": OLUSTURMA, "il": "X", "ad": ad,
            "yakitlar": yakitlar or {"Kursunsuz 95": [_kayit()]}}


def _beklenti(**degisen):
    return {"yakit": "Motorin", "yon": "zam", "kaynak_sayisi": 4, "durum": "beklenen",
            "bildirime_uygun": True, **degisen}


class IlSayfasiTest(unittest.TestCase):
    def _html(self, il=None, beklentiler=()):
        return s.il_sayfasi(il or _il(), beklentiler, "fiyat/istanbul/")

    def test_baslik_ve_ozet_turkiye_saatiyle(self):
        html = self._html(_il(**{"Kursunsuz 95": [_kayit(), _kayit("Shell", 74.8)], "LPG": [_kayit(fiyat=46.5)]}))
        self.assertIn("<title>İstanbul akaryakıt fiyatları, 24 Aralık 2026 | Fullet</title>", html)
        self.assertIn("Benzin 74,80–75,04 TL, LPG 46,50 TL.", html)
        self.assertIn('<link rel="canonical" href="https://yakupefecaliskann.github.io/Fullet/fiyat/istanbul/">', html)
        self.assertIn("İstanbul benzin fiyatı", html)
        self.assertIn("İstanbul LPG fiyatı", html)
        self.assertNotIn("motorin fiyatı", html)

    def test_satir(self):
        html = self._html(_il(Motorin=[_kayit(
            fiyat=89.2, en_dusuk=89.0, en_yuksek=89.2,
            son_degisim={"fark": -1.5, "tarih": "2026-12-21T22:39:23Z"})]))
        self.assertIn('<span class="f">89,20</span> TL<small>il içinde 89,00–89,20</small>', html)
        self.assertIn('<small class="indirim">1,50 TL indirim, 22 Aralık</small>', html)
        self.assertIn("24 Aralık 01:19 doğrulandı", html)

    def test_dogrulama_zamani_yoksa_yazilmaz(self):
        self.assertNotIn("doğrulandı", self._html(_il(LPG=[_kayit(son_dogrulama=None)])))

    def test_yalniz_bildirime_uygun_beklenti_yazilir(self):
        self.assertIn("<b>Motorin için zam bekleniyor.</b> 4 haber kaynağı", self._html(beklentiler=[_beklenti()]))
        for degisen in ({"bildirime_uygun": False}, {"durum": "gerceklesti"}):
            self.assertNotIn("bekleniyor", self._html(beklentiler=[_beklenti(**degisen)]))

    def test_bayat_fiyat_isaretlenir(self):
        self.assertNotIn("Güncel olmayabilir", self._html())
        self.assertIn("Güncel olmayabilir", self._html(_il(LPG=[_kayit(durum="stale")])))

    def test_veri_html_olarak_yorumlanmaz(self):
        self.assertIn("A&amp;B &lt;i&gt;", self._html(_il(LPG=[_kayit("A&B <i>")])))


class UretTest(unittest.TestCase):
    def setUp(self):
        gecici = tempfile.TemporaryDirectory()
        self.addCleanup(gecici.cleanup)
        self.kok = Path(gecici.name)
        self.veri = self.kok / "veri" / "v1"
        (self.veri / "il").mkdir(parents=True)
        self.iller = {"izmir": "İzmir", "igdir": "Iğdır", "cankiri": "Çankırı", "corum": "Çorum",
                      "bursa": "Bursa", "isparta": "Isparta", "istanbul": "İstanbul"}
        for dosya, ad in self.iller.items():
            (self.veri / "il" / f"{dosya}.json").write_text(json.dumps(_il(ad)), encoding="utf-8")
        self._ozet({d.upper(): {"ad": ad, "dosya": f"il/{d}.json"} for d, ad in self.iller.items()})

    def _ozet(self, iller):
        (self.veri / "ozet.json").write_text(
            json.dumps({"olusturma": OLUSTURMA, "beklentiler": [], "iller": iller}), encoding="utf-8")

    def _calistir(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return s.main(["--veri", str(self.veri), "--site", str(self.kok)])

    def test_dizin_ve_harita_butun_illeri_tasir(self):
        self.assertEqual(self._calistir(), 0)
        dizin = (self.kok / "fiyat/index.html").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r'<li><a href="(\w+)/">', dizin),
                         ["bursa", "cankiri", "corum", "igdir", "isparta", "istanbul", "izmir"])
        ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
        kok = ET.parse(self.kok / "sitemap.xml").getroot()
        adresler = [u.findtext(f"{ns}loc") for u in kok]
        self.assertEqual(len(adresler), len(self.iller) + 1)
        for adres in adresler:
            self.assertTrue((self.kok / adres.removeprefix(s.ADRES) / "index.html").is_file(), adres)
        self.assertEqual(kok[0].findtext(f"{ns}lastmod"), "2026-12-24T01:30:00+03:00")

    def test_bozuk_veri_siteye_dosya_birakmaz(self):
        (self.veri / "il" / "X1.json").write_text(json.dumps(_il("X")), encoding="utf-8")
        for dosya, hata in (("yok", FileNotFoundError), ("X1", ValueError)):
            self._ozet({"BURSA": {"ad": "Bursa", "dosya": "il/bursa.json"},
                        "X": {"ad": "X", "dosya": f"il/{dosya}.json"}})
            with self.assertRaises(hata):
                self._calistir()
        self.assertFalse((self.kok / "fiyat").exists())


class SozlesmeTest(unittest.TestCase):
    def test_sayfa_uretimi_veri_yayinini_durdurmaz(self):
        blok = is_blogu(oku("admin-panel-pages.yml"), "deploy")
        adim = blok.split("- name: Build province pages", 1)[1].split("- name:", 1)[0]
        self.assertIn("continue-on-error: true", adim)
        self.assertLess(blok.index("- name: Add data to site"), blok.index("- name: Build province pages"))
        self.assertLess(blok.index("- name: Build province pages"), blok.index("- name: Upload Pages artifact"))

    def test_saat_dilimi(self):
        self.assertEqual(s.gun_saat(datetime(2026, 12, 31, 21, 5, tzinfo=timezone.utc)), "1 Ocak 00:05")


if __name__ == "__main__":
    unittest.main()
