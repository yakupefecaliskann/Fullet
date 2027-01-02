import contextlib
import io
import json
import os
import tempfile
import unittest
import unittest.mock

import yayin_verisi as y
from test_zam_tespiti import _SahteIstemci, _fiyat

IL_ADLARI = [f"IL{chr(65 + i // 26)}{chr(65 + i % 26)}" for i in range(81)]


def _ozet(il_sayisi=81):
    return {
        "olusturma": "2026-12-22T00:30:00Z",
        "zam_akisi": [{"yakit": "Motorin", "yon": "zam", "fark": 2.1}],
        "beklentiler": [{"yakit": "Motorin", "yon": "zam", "durum": "beklenen"}],
        "haberler": [{"baslik": "Motorine zam geliyor"}],
        "iller": {il: {"Motorin": [{"marka": "Opet", "fiyat": 87.8}]} for il in IL_ADLARI[:il_sayisi]},
    }


class BolmeTest(unittest.TestCase):
    def test_ozet_ve_il_dosyalari(self):
        dosyalar = y.dosyalara_bol(_ozet())
        self.assertEqual(len(dosyalar), 82)
        ozet = dosyalar["ozet.json"]
        self.assertEqual((ozet["surum"], ozet["olusturma"]), (1, "2026-12-22T00:30:00Z"))
        self.assertEqual(ozet["zam_akisi"], _ozet()["zam_akisi"])
        self.assertEqual(ozet["beklentiler"], _ozet()["beklentiler"])
        self.assertEqual(ozet["haberler"], _ozet()["haberler"])
        self.assertEqual(ozet["iller"]["ILAA"], {"ad": "ILAA", "dosya": "il/ilaa.json"})
        self.assertEqual({x["dosya"] for x in ozet["iller"].values()}, set(dosyalar) - {"ozet.json"})
        self.assertEqual(dosyalar["il/ilaa.json"], {
            "surum": 1, "olusturma": "2026-12-22T00:30:00Z", "il": "ILAA", "ad": "ILAA",
            "yakitlar": {"Motorin": [{"marka": "Opet", "fiyat": 87.8}]},
        })
        self.assertNotIn("iller", dosyalar["il/ilaa.json"])

    def test_il_sayisi_sinirin_altindaysa_yayin_yok(self):
        self.assertEqual(y.MIN_IL, 78)
        y.dosyalara_bol(_ozet(y.MIN_IL))
        with self.assertRaisesRegex(ValueError, "77 il var"):
            y.dosyalara_bol(_ozet(y.MIN_IL - 1))

    def test_turkce_il_adi_eklenir(self):
        ozet = _ozet()
        ozet["iller"]["ISTANBUL"] = ozet["iller"].pop("ILAA")
        dosyalar = y.dosyalara_bol(ozet)
        self.assertEqual(dosyalar["ozet.json"]["iller"]["ISTANBUL"], {"ad": "İstanbul", "dosya": "il/istanbul.json"})
        self.assertEqual(dosyalar["il/istanbul.json"]["ad"], "İstanbul")

    def test_il_adi_dosya_adina_guvenle_doner(self):
        self.assertEqual(y.il_dosyasi("ISTANBUL"), "il/istanbul.json")
        for kotu in ("İZMİR", "izmir", "../X", "A B", "", "ANKARA\n"):
            with self.subTest(kotu=kotu), self.assertRaises(ValueError):
                y.il_dosyasi(kotu)


class YazmaTest(unittest.TestCase):
    def setUp(self):
        gecici = tempfile.TemporaryDirectory()
        self.addCleanup(gecici.cleanup)
        self.kok = gecici.name
        self.klasor = os.path.join(self.kok, "yayin", "v1")

    def _oku(self, yol):
        with open(os.path.join(self.klasor, *yol.split("/")), encoding="utf-8") as dosya:
            return json.load(dosya)

    def test_yazar_ve_eski_yayindan_dosya_birakmaz(self):
        self.assertEqual(y.yaz({"ozet.json": {"a": 1}, "il/eski.json": {"b": 2}}, self.klasor), 14)
        self.assertEqual(y.yaz({"ozet.json": {"a": "ç"}, "il/yeni.json": {"b": 3}}, self.klasor), 17)  # ç iki bayt
        self.assertEqual(self._oku("ozet.json"), {"a": "ç"})
        self.assertEqual(sorted(os.listdir(os.path.join(self.klasor, "il"))), ["yeni.json"])
        self.assertEqual(os.listdir(os.path.join(self.kok, "yayin")), ["v1"])

    def test_yazma_yarida_kalirsa_onceki_yayin_kalir(self):
        y.yaz({"ozet.json": {"a": 1}}, self.klasor)
        with self.assertRaises(TypeError):
            y.yaz({"ozet.json": {"a": 2}, "il/x.json": {"b": object()}}, self.klasor)
        self.assertEqual(self._oku("ozet.json"), {"a": 1})
        self.assertEqual(os.listdir(os.path.join(self.kok, "yayin")), ["v1"])


class MainTest(unittest.TestCase):
    def setUp(self):
        gecici = tempfile.TemporaryDirectory()
        self.addCleanup(gecici.cleanup)
        self.klasor = os.path.join(gecici.name, "v1")

    def _tablolar(self, il_sayisi):
        istasyonlar = [{"id": f"s{i}", "marka": "Opet", "il": il, "aktif": True, "visibility_status": "visible"}
                       for i, il in enumerate(IL_ADLARI[:il_sayisi])]
        fiyatlar = [{"id": i, **_fiyat(f"s{i}", "Motorin", 87.8)} for i in range(il_sayisi)]
        return {"istasyonlar": istasyonlar, "fiyatlar": fiyatlar}

    def _calistir(self, il_sayisi, *ek):
        with contextlib.redirect_stdout(io.StringIO()) as cikti:
            sonuc = y.main(["--gun", "14", "--klasor", self.klasor, *ek],
                           istemci=_SahteIstemci(self._tablolar(il_sayisi)), lpg_oku=lambda _: ({}, []))
        return sonuc, cikti.getvalue()

    def test_tam_okumada_yayin_yazilir(self):
        sonuc, metin = self._calistir(81)
        self.assertEqual(sonuc, 0, metin)
        with open(os.path.join(self.klasor, "il", "ilaa.json"), encoding="utf-8") as dosya:
            self.assertEqual(json.load(dosya)["yakitlar"]["Motorin"][0]["fiyat"], 87.8)
        self.assertEqual(len(os.listdir(os.path.join(self.klasor, "il"))), 81)

    def test_okunamayan_lpg_onceki_yayindan_tasinir(self):
        self._calistir(81)
        onceki = self.klasor + "-son"
        os.rename(self.klasor, onceki)
        yol = os.path.join(onceki, "il", "ilaa.json")
        with open(yol, encoding="utf-8") as dosya:
            il = json.load(dosya)
        il["yakitlar"]["LPG"] = [{"marka": "Shell", "fiyat": 48.12, "durum": "fresh", "degisim_izlenmez": True,
                                  "son_dogrulama": il["olusturma"]}]
        with open(yol, "w", encoding="utf-8") as dosya:
            json.dump(il, dosya)
        sonuc, metin = self._calistir(81, "--onceki", onceki)
        self.assertEqual(sonuc, 0, metin)
        self.assertIn("1 il × marka LPG fiyatı önceki yayından taşındı", metin)
        with open(os.path.join(self.klasor, "il", "ilaa.json"), encoding="utf-8") as dosya:
            self.assertEqual(json.load(dosya)["yakitlar"]["LPG"][0]["fiyat"], 48.12)

    def test_lpg_tarifesi_yayina_girer_alarm_yalniz_yazma_izniyle_guncellenir(self):
        tablolar = self._tablolar(81)
        tablolar["istasyonlar"].append({"id": "shell", "marka": "Shell", "il": "ISTANBUL", "ilce": "KADIKOY",
                                        "aktif": True, "visibility_status": "visible"})
        for izin, alarmlar in (("1", (1, 2)), ("0", (0, 0))):  # Aytemiz açılır, Shell ve Total kapanır
            with self.subTest(izin=izin), \
                 unittest.mock.patch.dict(os.environ, {"FULLET_ALLOW_DB_WRITE": izin}), \
                 unittest.mock.patch("telemetry.create_system_alert") as ac, \
                 unittest.mock.patch("telemetry.resolve_system_alerts") as kapat, \
                 contextlib.redirect_stdout(io.StringIO()):
                sonuc = y.main(["--gun", "14", "--klasor", self.klasor], istemci=_SahteIstemci(tablolar),
                               lpg_oku=lambda _: ({("Shell", "341"): 47.9, ("Shell", "342"): 48.3}, ["Aytemiz"]))
                self.assertEqual(sonuc, 0)
                self.assertEqual((ac.call_count, kapat.call_count), alarmlar)
            with open(os.path.join(self.klasor, "il", "istanbul.json"), encoding="utf-8") as dosya:
                kayit, = json.load(dosya)["yakitlar"]["LPG"]
            self.assertEqual((kayit["marka"], kayit["fiyat"]), ("Shell", 47.9))  # yalnız Anadolu yakası

    def test_onceki_yayin_yoksa_ya_da_bozuksa_yayin_surer(self):
        self.assertEqual(self._calistir(81, "--onceki", self.klasor + "-yok")[0], 0)
        os.makedirs(os.path.join(self.klasor + "-bozuk", "il"))
        with open(os.path.join(self.klasor + "-bozuk", "il", "x.json"), "w", encoding="utf-8") as dosya:
            dosya.write("{")
        sonuc, metin = self._calistir(81, "--onceki", self.klasor + "-bozuk")
        self.assertEqual(sonuc, 0, metin)
        self.assertIn("[WARN] Önceki yayın okunamadı", metin)

    def test_eksik_okumada_hicbir_sey_yazilmaz(self):
        sonuc, metin = self._calistir(40)
        self.assertEqual(sonuc, 1)
        self.assertIn("[FAIL] Yayın yapılmadı: özette 40 il var", metin)
        self.assertFalse(os.path.exists(self.klasor))

    def test_bos_okumada_hicbir_sey_yazilmaz(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(y.main(["--klasor", self.klasor], istemci=_SahteIstemci({}), lpg_oku=lambda _: ({}, [])), 1)
        self.assertFalse(os.path.exists(self.klasor))


if __name__ == "__main__":
    unittest.main()
