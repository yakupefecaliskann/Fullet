import unittest

from il_adlari import IL_ADLARI, il_adi
from normalization import PROVINCES, normalize_city


class IlAdlariTest(unittest.TestCase):
    def test_81_il_veritabani_adlariyla_birebir(self):
        self.assertEqual(set(IL_ADLARI), set(PROVINCES))
        self.assertEqual(len(IL_ADLARI), 81)

    def test_turkce_yazilis_normalize_edilince_kimlige_doner(self):
        for kimlik, ad in IL_ADLARI.items():
            with self.subTest(kimlik=kimlik):
                self.assertEqual(normalize_city(ad), kimlik)

    def test_bilinmeyen_ad_oldugu_gibi(self):
        self.assertEqual(il_adi("ISTANBUL"), "İstanbul")
        self.assertEqual(il_adi("XYZ"), "XYZ")


if __name__ == "__main__":
    unittest.main()
