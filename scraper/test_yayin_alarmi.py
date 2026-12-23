import contextlib
import io
import unittest

import yayin_alarmi as y
from is_akisi_metni import alt_blok, is_blogu, oku

KOSU = "https://github.com/o/r/actions/runs/1"
SAGLIKLI = {"uretim": "success", "yukleme": "success", "karar": "success",
            "pages": "success", "yayin": "success", "gonderim": "success"}


def _kos(**degisen):
    """Sağlıklı bir koşudan `degisen` adımları değiştirir; (açılan, kapanan) kayıtlar."""
    acilan, kapanan = [], []
    y.denetle(y.kurallar(**{**SAGLIKLI, **degisen}), KOSU,
              lambda **k: acilan.append(k), lambda **k: kapanan.append(k))
    return acilan, kapanan


def _basliklar(kayitlar):
    return [k["title"] for k in kayitlar]


class KurallarTest(unittest.TestCase):
    def test_kimlikler_degismez(self):
        # system_alerts'te açık alarm (source, title) ile bulunur: değişirse kapanmaz.
        self.assertEqual(y.KAYNAK, "yayin")
        self.assertEqual(
            [y.URETIM_BASLIGI, y.KARAR_BASLIGI, y.YAYIN_BASLIGI, y.GONDERIM_BASLIGI],
            ["Yayın verisi üretilemedi", "Bildirim kararı verilemedi",
             "Uygulama verisi yayınlanamadı", "Bildirim gönderimi başarısız"])

    def test_hepsi_basariliysa_hepsi_kapanir(self):
        acilan, kapanan = _kos()
        self.assertEqual(acilan, [])
        self.assertEqual(_basliklar(kapanan),
                         [y.URETIM_BASLIGI, y.KARAR_BASLIGI, y.YAYIN_BASLIGI, y.GONDERIM_BASLIGI])
        self.assertTrue(all(k["source"] == "yayin" for k in kapanan))

    def test_her_adim_yalnizca_kendi_alarmini_acar(self):
        durumlar = {
            "karar": ({"karar": "failure"}, y.KARAR_BASLIGI, "warning"),
            "yayin": ({"yayin": "failure", "pages": "failure"}, y.YAYIN_BASLIGI, "error"),
            "gonderim": ({"gonderim": "failure", "pages": "failure"}, y.GONDERIM_BASLIGI, "error"),
        }
        for adim, (degisen, baslik, seviye) in durumlar.items():
            with self.subTest(adim=adim):
                acilan, kapanan = _kos(**degisen)
                self.assertEqual([(k["title"], k["severity"]) for k in acilan], [(baslik, seviye)])
                self.assertIn(KOSU, acilan[0]["message"])
                self.assertEqual(acilan[0]["metadata"], {"kosu": KOSU})
                self.assertNotIn(baslik, _basliklar(kapanan))

    def test_uretim_ya_da_yukleme_duserse_uretim_alarmi(self):
        # Üretim düşünce karar da yükleme de atlanır; yükleme düşerse karar ondan
        # önce verilmiştir. İkisinde de pages atlanır (çıktıları boş).
        for uretim, yukleme, karar, kapanmali in (
            ("failure", "skipped", "skipped", []),
            ("success", "failure", "success", [y.KARAR_BASLIGI]),
        ):
            with self.subTest(uretim=uretim, yukleme=yukleme):
                acilan, kapanan = _kos(uretim=uretim, yukleme=yukleme, karar=karar,
                                       pages="skipped", yayin="", gonderim="")
                self.assertEqual([(k["title"], k["severity"]) for k in acilan],
                                 [(y.URETIM_BASLIGI, "error")])
                self.assertIn(KOSU, acilan[0]["message"])
                self.assertEqual(_basliklar(kapanan), kapanmali)

    def test_gonderim_atlaninca_gonderim_alarmina_dokunulmaz(self):
        # Yeni bildirim yoksa gonder atlanır ve pages yine success döner: bu,
        # bozuk bir Firebase anahtarının alarmını "düzeldi" diye kapatmamalı.
        acilan, kapanan = _kos(gonderim="skipped")
        self.assertEqual(acilan, [])
        self.assertNotIn(y.GONDERIM_BASLIGI, _basliklar(kapanan))
        self.assertIn(y.YAYIN_BASLIGI, _basliklar(kapanan))

    def test_iptal_yalnizca_gonderimde_hatadir(self):
        acilan, _ = _kos(gonderim="cancelled", pages="failure")
        self.assertEqual(_basliklar(acilan), [y.GONDERIM_BASLIGI])
        # deploy'un iptali bilinçli (sıra): ne açar ne kapatır; gonder de atlanır.
        acilan, kapanan = _kos(yayin="cancelled", gonderim="skipped", pages="cancelled")
        self.assertEqual(acilan, [])
        self.assertNotIn(y.YAYIN_BASLIGI, _basliklar(kapanan))

    def test_pages_baslayamadiysa_yayin_alarmi_atlandiysa_sessiz(self):
        acilan, _ = _kos(pages="failure", yayin="", gonderim="")
        self.assertEqual(_basliklar(acilan), [y.YAYIN_BASLIGI])
        # Sırada iptal edilen pages'ten çıktı gelmezse de alarm yok.
        self.assertEqual(_kos(pages="cancelled", yayin="", gonderim="")[0], [])
        acilan, kapanan = _kos(pages="skipped", yayin="", gonderim="")
        self.assertEqual(acilan, [])
        self.assertEqual(_basliklar(kapanan), [y.URETIM_BASLIGI, y.KARAR_BASLIGI])

    def test_once_acar_sonra_kapatir(self):
        sira = []
        kurallar = y.kurallar(**{**SAGLIKLI, "gonderim": "failure", "pages": "failure"})
        y.denetle(kurallar, KOSU, lambda **k: sira.append("aç"), lambda **k: sira.append("kapat"))
        self.assertEqual(sira, ["aç", "kapat", "kapat", "kapat"])


class MainTest(unittest.TestCase):
    TAM = ["--uretim", "success", "--yukleme", "success", "--karar", "success", "--pages", "success",
           "--yayin", "success", "--gonderim", "success", "--kosu", KOSU]

    def _main(self, **degisen):
        argv = list(self.TAM)
        for ad, deger in degisen.items():
            argv[argv.index(f"--{ad}") + 1] = deger
        acilan, kapanan = [], []
        with contextlib.redirect_stdout(io.StringIO()) as cikti:
            y.main(argv, lambda **k: acilan.append(k), lambda **k: kapanan.append(k))
        return acilan, kapanan, cikti.getvalue()

    def test_argumanlar_kurallara_dogru_gecer(self):
        acilan, kapanan, cikti = self._main(karar="failure", gonderim="")
        self.assertEqual(_basliklar(acilan), [y.KARAR_BASLIGI])
        self.assertEqual(_basliklar(kapanan), [y.URETIM_BASLIGI, y.YAYIN_BASLIGI])
        self.assertIn(f"[OK] açık: {y.KARAR_BASLIGI}", cikti)
        self.assertIn(f"[OK] kapalı (açıksa kapatıldı): {y.YAYIN_BASLIGI}", cikti)
        self.assertNotIn("::warning::", cikti)
        acilan, _, _ = self._main(yukleme="failure", pages="skipped", yayin="", gonderim="")
        self.assertEqual(_basliklar(acilan), [y.URETIM_BASLIGI])

    def test_pages_duser_sonuclari_gelmezse_uyarir(self):
        acilan, _, cikti = self._main(pages="failure", yayin="", gonderim="")
        self.assertEqual(_basliklar(acilan), [y.YAYIN_BASLIGI])
        self.assertIn("::warning::Pages iş akışı düştü ama işlerinin sonucu gelmedi", cikti)

    def test_bilinmeyen_ya_da_bos_adim_sonucu_reddedilir(self):
        # Boş adım sonucu kablolama hatasıdır (adım id'si değişmiş): iş kırmızı bitmeli.
        for ad, deger in (("karar", "basarili"), ("karar", ""), ("uretim", ""), ("yukleme", ""),
                          ("pages", "")):
            with self.subTest(ad=ad, deger=deger), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    self._main(**{ad: deger})


class IsAkisiTest(unittest.TestCase):
    """otopilot'taki yayin_alarmi işi ve Pages iş akışının çıktıları (YAML ayrıştırıcısı olmadan)."""

    def setUp(self):
        oto = oku("otopilot.yml")
        self.is_ = is_blogu(oto, "yayin_alarmi")
        self.scrape = is_blogu(oto, "scrape")

    def test_uretim_denenen_her_main_kosusunda_iptal_disinda_kosar(self):
        self.assertIn("needs: [scrape, pages]", self.is_)
        self.assertIn("if: ${{ !cancelled() && github.ref == 'refs/heads/main' && "
                      "contains(fromJSON('[\"success\", \"failure\"]'), needs.scrape.outputs.uretim) }}",
                      self.is_)

    def test_adim_sonuclari_scrape_ciktisi(self):
        for cikti, adim in (("uretim", "yayin"), ("yukleme", "yukle"), ("karar", "karar")):
            with self.subTest(cikti=cikti):
                self.assertIn(f"{cikti}: ${{{{ steps.{adim}.outcome }}}}", self.scrape)
                self.assertIn(f"id: {adim}\n", self.scrape)

    def test_butun_sonuclari_gecirir(self):
        for arguman, ifade in (
            ("uretim", "needs.scrape.outputs.uretim"), ("yukleme", "needs.scrape.outputs.yukleme"),
            ("karar", "needs.scrape.outputs.karar"), ("pages", "needs.pages.result"),
            ("yayin", "needs.pages.outputs.yayin"), ("gonderim", "needs.pages.outputs.gonderim"),
        ):
            with self.subTest(arguman=arguman):
                self.assertIn(f'--{arguman} "${{{{ {ifade} }}}}"', self.is_)

    def test_pages_is_akisi_is_sonuclarini_disari_verir(self):
        pages = oku("admin-panel-pages.yml")
        cagri = pages[pages.index("  workflow_call:\n"):pages.index("\npermissions:")]
        self.assertIn("value: ${{ jobs.deploy.result }}", alt_blok(cagri, "\n      yayin:", 6))
        self.assertIn("value: ${{ jobs.gonder.result }}", alt_blok(cagri, "\n      gonderim:", 6))

    def test_izin_ve_sirlar(self):
        self.assertEqual(alt_blok(self.is_, "\n    permissions:", 4), ["contents: read"])
        self.assertIn("DISCORD_WEBHOOK_URL: ${{ secrets.DISCORD_WEBHOOK_URL }}", self.is_)
        self.assertNotIn("FIREBASE", self.is_, "Firebase anahtarı alarm işine girmemeli")


class IsBloguTest(unittest.TestCase):
    def test_sonraki_is_basliginda_biter(self):
        metin = "jobs:\n  a:\n    x: 1\n    y:\n      z: 2\n  b:\n    w: 3\n"
        self.assertEqual(is_blogu(metin, "a"), "\n  a:\n    x: 1\n    y:\n      z: 2\n")
        self.assertEqual(is_blogu(metin, "b"), "\n  b:\n    w: 3\n")


if __name__ == "__main__":
    unittest.main()
