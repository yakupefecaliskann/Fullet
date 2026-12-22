import os
import unittest

import yayin_alarmi as y

KOSU = "https://github.com/o/r/actions/runs/1"


class DenetleTest(unittest.TestCase):
    def _kos(self, karar, yayin):
        acilan, kapanan = [], []
        y.denetle(karar, yayin, KOSU, lambda **k: acilan.append(k), lambda **k: kapanan.append(k))
        return acilan, kapanan

    def test_hepsi_basariliysa_iki_alarm_da_kapanir(self):
        acilan, kapanan = self._kos("success", "success")
        self.assertEqual(acilan, [])
        self.assertEqual({k["title"] for k in kapanan}, {y.KARAR_BASLIGI, y.YAYIN_BASLIGI})
        self.assertTrue(all(k["source"] == y.KAYNAK for k in kapanan))

    def test_karar_duserse_uyari_yayin_kapanir(self):
        acilan, kapanan = self._kos("failure", "success")
        self.assertEqual([(k["title"], k["severity"]) for k in acilan], [(y.KARAR_BASLIGI, "warning")])
        self.assertIn(KOSU, acilan[0]["message"])
        self.assertEqual([k["title"] for k in kapanan], [y.YAYIN_BASLIGI])

    def test_yayin_duserse_hata(self):
        acilan, kapanan = self._kos("success", "failure")
        self.assertEqual([(k["title"], k["severity"]) for k in acilan], [(y.YAYIN_BASLIGI, "error")])
        self.assertEqual(acilan[0]["metadata"], {"kosu": KOSU})
        self.assertEqual([k["title"] for k in kapanan], [y.KARAR_BASLIGI])

    def test_atlanan_ve_iptal_edilen_alarmlara_dokunmaz(self):
        for karar, yayin in (("skipped", "cancelled"), ("", "skipped"), ("cancelled", "cancelled")):
            with self.subTest(karar=karar, yayin=yayin):
                self.assertEqual(self._kos(karar, yayin), ([], []))

    def test_bilinmeyen_sonuc_reddedilir(self):
        with self.assertRaises(SystemExit):
            y.main(["--karar", "basarili", "--yayin", "success", "--kosu", KOSU])


class IsAkisiTest(unittest.TestCase):
    """otopilot'taki yayin_alarmi işi (YAML ayrıştırıcısı olmadan)."""

    def setUp(self):
        yol = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".github", "workflows", "otopilot.yml")
        with open(yol, encoding="utf-8") as f:
            self.metin = f.read()
        self.is_ = self.metin[self.metin.index("\n  yayin_alarmi:\n"):]

    def test_yayindan_sonra_ve_iptal_disinda_kosar(self):
        self.assertTrue("needs: [scrape, pages]" in self.is_, "needs")
        self.assertTrue("${{ !cancelled() && needs.scrape.outputs.yayin == 'hazir'" in self.is_, "if")

    def test_karar_ve_yayin_sonucunu_gecirir(self):
        self.assertTrue("karar: ${{ steps.karar.outcome }}" in self.metin, "scrape çıktısı")
        self.assertTrue('--karar "${{ needs.scrape.outputs.karar }}"' in self.is_, "karar")
        self.assertTrue('--yayin "${{ needs.pages.result }}"' in self.is_, "yayin")

    def test_firebase_anahtari_almaz(self):
        self.assertFalse("FIREBASE" in self.is_, "Firebase anahtarı alarm işine girmemeli")


if __name__ == "__main__":
    unittest.main()
