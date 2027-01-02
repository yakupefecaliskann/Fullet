import json
import os
import sys
import tempfile
import unittest
import unittest.mock
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

import config
import epdk_bot
import shell_bot
import run_all_bots
import yedek_fiyat as y

GUN = "2026-12-23"


def _kayit(marka, benzin, motorin, il="ANKARA", gun=GUN):
    kaynak = {**epdk_bot.KAYNAKLAR, **epdk_bot.YEDEK_KAYNAKLAR}[marka]
    return {"marka": marka, "il": il, "ilce": "", "fiyatlar": {"Kursunsuz 95": benzin, "Motorin": motorin},
            "tarihler": {"Kursunsuz 95": gun, "Motorin": gun}, "veri_kaynagi": kaynak}


class YazilacakFiyatTest(unittest.TestCase):
    def _satir(self, fiyat, degisim="2026-12-23T03:30:00+00:00"):
        return {"fiyat": fiyat, "son_guncelleme": degisim}

    def test_yakin_fiyatta_kayitli_fiyat_korunur(self):
        """Kaynak değişimi kuruşluk 'zam' üretmez; bildirim yeni olsa da."""
        for epdk in (91.40, 91.70, 91.10):
            self.assertEqual(y.yazilacak_fiyat(self._satir(91.40), epdk, date(2026, 12, 30)), 91.40)

    def test_yeni_bildirim_yazilir(self):
        self.assertEqual(y.yazilacak_fiyat(self._satir(91.40), 93.50, date(2026, 12, 24)), 93.50)

    def test_ayni_gunun_ya_da_eski_bildirim_dogru_fiyati_geri_almaz(self):
        for gun in (date(2026, 12, 23), date(2026, 12, 20)):
            self.assertIsNone(y.yazilacak_fiyat(self._satir(93.50), 91.40, gun))

    def test_gun_turkiye_saatiyle_tartilir(self):
        """21:30 UTC'de değişen fiyat TSİ'de ertesi gün değişmiştir."""
        satir = self._satir(93.50, "2026-12-23T21:30:00+00:00")
        self.assertIsNone(y.yazilacak_fiyat(satir, 91.40, date(2026, 12, 24)))
        self.assertEqual(y.yazilacak_fiyat(satir, 91.40, date(2026, 12, 25)), 91.40)

    def test_fiyati_olmayan_istasyona_yazilir(self):
        self.assertEqual(y.yazilacak_fiyat(None, 91.40, date(2026, 12, 23)), 91.40)


class AdaFiyatiTest(unittest.TestCase):
    def _ayikla(self, kayitlar):
        with unittest.mock.patch("builtins.print") as yazdir:
            return y.ada_fiyatlarini_ayikla(kayitlar, "Petrol Ofisi"), yazdir.call_count

    def test_ada_fiyati_tasiyan_il_atlanir(self):
        """25 Aralık 2026, Çanakkale: PO bildirimi 93,10; ana kara 90,90."""
        canakkale = [_kayit("Shell", 78.90, 90.90, "CANAKKALE"), _kayit("Opet", 79.00, 91.06, "CANAKKALE"),
                     _kayit("Petrol Ofisi", 81.00, 93.10, "CANAKKALE")]
        ankara = [_kayit("Shell", 78.40, 90.30), _kayit("Opet", 78.35, 90.28), _kayit("Petrol Ofisi", 78.40, 90.30)]
        uygun, uyari = self._ayikla(canakkale + ankara)
        self.assertEqual(([k["il"] for k in uygun], uyari), (["ANKARA"], 1))

    def test_tek_yakiti_uzak_olan_il_butunuyle_atlanir(self):
        uygun, _ = self._ayikla([_kayit("Shell", 78.40, 90.30), _kayit("Petrol Ofisi", 78.40, 91.10)])
        self.assertEqual(uygun, [])

    def test_kiyas_olmayan_il_atlanir(self):
        uygun, uyari = self._ayikla([_kayit("Petrol Ofisi", 78.40, 90.30), _kayit("Aytemiz", 78.40, 90.30)])
        self.assertEqual((uygun, uyari), ([], 1))


class MarkayiYazTest(unittest.TestCase):
    def _yaz(self, mevcut, reddedilen=()):
        kayit = _kayit("Petrol Ofisi", 80.00, 93.00)
        istasyonlar = {("Petrol Ofisi", "ANKARA"): [{"id": "a", "ilce": "CANKAYA", "_normalized_district": "CANKAYA"}]}
        yazilan = []

        def hazirla(veri, marka, _):
            from db_utils import normalize_scraped_item
            ogeler = [normalize_scraped_item(k, marka) for k in veri]
            return [{**o, "fiyatlar": {f: p for f, p in o["fiyatlar"].items() if f not in reddedilen}}
                    for o in ogeler], set(reddedilen), None

        with unittest.mock.patch("db_utils._prepare_prices", hazirla), \
             unittest.mock.patch("database_writes._load_brand_stations", return_value=istasyonlar), \
             unittest.mock.patch("database_writes._bulk_upsert_prices", side_effect=yazilan.extend), \
             unittest.mock.patch.object(y, "_mevcut_fiyatlar", return_value=mevcut):
            sayim = y.markayi_yaz("Petrol Ofisi", [kayit])
        return sayim, {s["yakit_tipi"]: s for s in yazilan}

    def test_dogrulanan_degisen_ve_lpgye_dokunulmayan(self):
        eski = "2026-12-20T03:30:00+00:00"
        mevcut = {("a", "Kursunsuz 95"): {"fiyat": 80.05, "son_guncelleme": eski},
                  ("a", "Motorin"): {"fiyat": 91.00, "son_guncelleme": eski},
                  ("a", "LPG"): {"fiyat": 46.50, "son_guncelleme": eski}}
        sayim, satirlar = self._yaz(mevcut)
        self.assertEqual(sayim, Counter(dogrulanan=1, degisen=1))
        self.assertEqual({k: s["fiyat"] for k, s in satirlar.items()}, {"Kursunsuz 95": 80.05, "Motorin": 93.00})
        self.assertEqual({s["veri_kaynagi"] for s in satirlar.values()}, {"epdk.gov.tr/bildirim/petrolofisi"})

    def test_bildirimden_yeni_fiyata_dokunulmaz(self):
        mevcut = {("a", f): {"fiyat": 95.00, "son_guncelleme": "2026-12-24T03:30:00+00:00"}
                  for f in ("Kursunsuz 95", "Motorin")}
        self.assertEqual(self._yaz(mevcut), (Counter(bekleyen=2), {}))

    def test_kapinin_reddettigi_yakit_yazilmaz(self):
        _, satirlar = self._yaz({}, reddedilen=("Motorin",))
        self.assertEqual(set(satirlar), {"Kursunsuz 95"})


class SayfadanTamamlaTest(unittest.TestCase):
    def _sorulan(self, dusen, gelen):
        oku = unittest.mock.Mock(return_value=[])
        self.assertEqual(y.sayfadan_tamamla(dusen, [{"marka": m} for m in gelen], oku=oku), [])
        return oku.call_args.args[2] if oku.called else None

    def test_yalniz_dusen_ve_dosyada_olmayan_marka_sorulur(self):
        self.assertEqual(self._sorulan(["po_bot.py", "tp_bot.py"], ["Shell", "Opet"]), ["PO", "T"])
        self.assertEqual(self._sorulan(["po_bot.py", "tp_bot.py"], ["Shell", "Opet", "Petrol Ofisi"]), ["T"])

    def test_gereksiz_ya_da_yararsiz_sorgu_gonderilmez(self):
        self.assertIsNone(self._sorulan([], ["Shell", "Opet"]))
        self.assertIsNone(self._sorulan(["epdk_bot.py"], []))
        self.assertIsNone(self._sorulan(["po_bot.py"], []))  # kıyas yok, yazılamazdı

    def test_shell_dusunce_kendisiyle_degil_opetle_kiyaslanir(self):
        self.assertEqual(self._sorulan(["shell_bot.py"], ["Opet"]), ["SHELL"])
        with unittest.mock.patch("builtins.print"):
            self.assertEqual(y.ada_fiyatlarini_ayikla([_kayit("Shell", 70.0, 80.0), _kayit("Opet", 78.4, 90.3)], "Shell"), [])
            self.assertEqual(y.ada_fiyatlarini_ayikla([_kayit("Shell", 78.4, 90.3)], "Shell"), [])


class CalistirTest(unittest.TestCase):
    def _calistir(self, dusen, yaz):
        acilan, kapanan = [], []
        with unittest.mock.patch("telemetry.create_system_alert", lambda **k: acilan.append((k["severity"], k["title"]))), \
             unittest.mock.patch("telemetry.resolve_system_alerts", lambda **k: kapanan.append(k["title"])), \
             unittest.mock.patch("builtins.print"):
            return y.calistir(dusen, [], yaz=yaz), acilan, kapanan

    def test_yalnizca_dusen_bot_yedeklenir(self):
        yazilan = []

        def yaz(marka, _):
            yazilan.append(marka)
            return Counter(dogrulanan=5)

        kod, acilan, kapanan = self._calistir(["tp_bot.py", "epdk_bot.py"], yaz)
        self.assertEqual((kod, yazilan), (0, ["Türkiye Petrolleri"]))
        self.assertEqual(acilan, [("warning", "Türkiye Petrolleri fiyatı yedek kaynaktan (EPDK)")])
        self.assertNotIn("Türkiye Petrolleri fiyatı yedek kaynaktan (EPDK)", kapanan)
        self.assertIn("Petrol Ofisi fiyatı yedek kaynaktan (EPDK)", kapanan)

    def test_yedek_yazilamazsa_hata_alarmi_ve_kirmizi_kosu(self):
        kod, acilan, _ = self._calistir(["po_bot.py"], lambda *_: Counter(bekleyen=9))
        self.assertEqual((kod, acilan), (1, [("error", "Petrol Ofisi: yedek fiyat yazılamadı")]))

    def test_bir_markanin_hatasi_oburunu_durdurmaz(self):
        def yaz(marka, _):
            if marka == "Petrol Ofisi":
                raise ConnectionError("koptu")
            return Counter(degisen=3)

        kod, acilan, _ = self._calistir(["po_bot.py", "aytemiz_bot.py"], yaz)
        self.assertEqual((kod, [s for s, _ in acilan]), (1, ["error", "warning"]))


class IkinciKaynakTest(unittest.TestCase):
    BUGUN = date(2026, 12, 25)

    def _uyusmuyor(self, fiyat, degisim, epdk=91.40, bildirim=date(2026, 12, 20)):
        return y.uyusmuyor_mu({"fiyat": fiyat, "son_guncelleme": degisim}, epdk, bildirim, self.BUGUN)

    def test_yakin_fiyat_uyusur(self):
        self.assertFalse(self._uyusmuyor(91.70, "2026-12-20T03:30:00+00:00"))

    def test_zam_gunundeki_fark_sayilmaz(self):
        """Site ya da EPDK dün değiştiyse öbürü henüz yetişmemiş olabilir."""
        self.assertFalse(self._uyusmuyor(93.50, "2026-12-24T03:30:00+00:00"))
        self.assertFalse(self._uyusmuyor(93.50, "2026-12-20T03:30:00+00:00", bildirim=date(2026, 12, 24)))

    def test_suren_fark_iki_yonde_de_sayilir(self):
        self.assertTrue(self._uyusmuyor(93.50, "2026-12-22T03:30:00+00:00"))  # bot yanlış okuyor
        self.assertTrue(self._uyusmuyor(89.00, "2026-12-10T03:30:00+00:00", bildirim=date(2026, 12, 23)))  # bot eskide

    def _denetle(self, say, kayitlar=None):
        acilan, kapanan = [], []
        if kayitlar is None:
            kayitlar = [_kayit(m, 78.40, 90.30) for m in ("Shell", "Opet", "Petrol Ofisi")]
        with unittest.mock.patch("telemetry.create_system_alert", lambda **k: acilan.append((k["severity"], k["title"]))), \
             unittest.mock.patch("telemetry.resolve_system_alerts", lambda **k: kapanan.append(k["title"])), \
             unittest.mock.patch("builtins.print"):
            return y.ikinci_kaynakla_denetle("Petrol Ofisi", kayitlar, say=say, surdur=lambda *_: Counter()), acilan, kapanan

    def test_tek_yakittaki_yaygin_fark_alarm_acar(self):
        sonuc = self._denetle(lambda *_: {"Kursunsuz 95": (0, 100), "Motorin": (21, 100)})
        self.assertEqual(sonuc, (True, [("error", "Petrol Ofisi fiyatı EPDK bildirimiyle uyuşmuyor")], []))

    def test_tek_tuk_fark_alarmi_kapatir(self):
        sonuc = self._denetle(lambda *_: {"Kursunsuz 95": (4, 100), "Motorin": (20, 100)})
        self.assertEqual(sonuc, (True, [], ["Petrol Ofisi fiyatı EPDK bildirimiyle uyuşmuyor"]))

    def test_epdk_okunamadiysa_alarm_durumu_degismez(self):
        self.assertEqual(self._denetle(lambda *_: self.fail("sayılmamalı"), []), (True, [], []))
        self.assertEqual(self._denetle(lambda *_: {}), (True, [], []))

    def test_denetim_hatasi_kosuyu_kirmizi_yapar(self):
        def say(*_):
            raise ConnectionError("koptu")
        self.assertEqual(self._denetle(say), (False, [], []))
        with unittest.mock.patch("telemetry.resolve_system_alerts"), unittest.mock.patch("builtins.print"):
            self.assertEqual(y.calistir([], [], denetle=lambda *_: False), 1)

    def test_kayitli_fiyatlar_yakit_yakit_sayilir(self):
        kayit = _kayit("Petrol Ofisi", 78.40, 90.30, gun="2026-01-05")
        eski = "2026-01-02T03:30:00+00:00"
        mevcut = {("a", "Kursunsuz 95"): {"fiyat": 78.40, "son_guncelleme": eski},
                  ("a", "Motorin"): {"fiyat": 88.00, "son_guncelleme": eski}}
        with unittest.mock.patch("database_writes._load_brand_stations", return_value=[]), \
             unittest.mock.patch("matching._regional_targets_from_loaded", return_value=[{"id": "a"}, {"id": "b"}]), \
             unittest.mock.patch.object(y, "_mevcut_fiyatlar", return_value=mevcut):
            self.assertEqual(y.farklari_say("Petrol Ofisi", [kayit]), {"Kursunsuz 95": (0, 1), "Motorin": (1, 1)})


class PetrolOfisiLpgTest(unittest.TestCase):
    TARIFE = {(y.PETROL_OFISI, "06"): 47.0, (y.PETROL_OFISI, "341"): 46.5, (y.PETROL_OFISI, "342"): 46.9}

    def _yaz(self, lpg, tarife=None, benzin=78.5):
        """`lpg`: Ankara istasyonunun kayıtlı LPG satırı. Döner: (sayım, yazılan satırlar)."""
        mevcut = {("a", "Kursunsuz 95"): {"fiyat": benzin}, **({("a", "LPG"): lpg} if lpg else {})}
        istasyon = {"id": "a", "marka": y.PETROL_OFISI, "_normalized_city": "ANKARA", "_normalized_district": "CANKAYA"}
        with unittest.mock.patch("database_writes._load_brand_stations",
                                 return_value={(y.PETROL_OFISI, "ANKARA"): [istasyon]}), \
             unittest.mock.patch.object(y, "_mevcut_fiyatlar", return_value=mevcut), \
             unittest.mock.patch("database_writes._bulk_upsert_prices") as yaz:
            return y.po_lpgsini_yaz(tarife or self.TARIFE), yaz.call_args.args[0]

    @staticmethod
    def _satir(fiyat, dogrulama_saat, degisim_gun=10):
        an = y.now_utc()
        return {"fiyat": fiyat, "son_dogrulama": (an - timedelta(hours=dogrulama_saat)).isoformat(),
                "son_guncelleme": (an - timedelta(days=degisim_gun)).isoformat()}

    def test_eskiyen_fiyat_dogrulanir_ya_da_degisir(self):
        self.assertEqual(self._yaz(self._satir(46.9, 12))[0], Counter(dogrulanan=1))
        sayim, satirlar = self._yaz(self._satir(51.0, 12))
        self.assertEqual((sayim, satirlar[0]["fiyat"], satirlar[0]["veri_kaynagi"]),
                         (Counter(degisen=1), 47.0, "epdk.gov.tr/bildirim/petrolofisi"))

    def test_taze_yeni_degismis_ya_da_lpgsiz_istasyona_dokunulmaz(self):
        for satir, sayim in ((self._satir(51.0, 6), {}), (self._satir(51.0, 12, 0), {"bekleyen": 1}), (None, {})):
            self.assertEqual(self._yaz(satir), (Counter(sayim), []))

    def test_lpg_olamayacak_tarife_yazilmaz(self):
        with self.assertRaises(ValueError):
            self._yaz(self._satir(46.9, 12), {(y.PETROL_OFISI, "06"): 75.0})

    def test_taze_lpgde_epdk_sorulmaz(self):
        oku = unittest.mock.Mock()
        with unittest.mock.patch("telemetry.resolve_system_alerts") as kapat:
            self.assertTrue(y.po_lpgsini_surdur(eskisi_var_mi=lambda saat: False, oku=oku))
            self.assertEqual(kapat.call_count, 2)
            kapat.reset_mock()  # dün gece yedekten doğrulandı, site hâlâ kapalı: uyarı açık kalır
            self.assertTrue(y.po_lpgsini_surdur(eskisi_var_mi=lambda saat: saat < 11, oku=oku))
            kapat.assert_not_called()
        oku.assert_not_called()


class BaglantiTest(unittest.TestCase):
    def test_her_fiyat_botunun_ya_yedegi_var_ya_epdkdir(self):
        self.assertEqual(set(run_all_bots.PRICE_BOTS) - set(y.YEDEKLI_BOTLAR), {"epdk_bot.py"})
        self.assertEqual(set(y.YEDEKLI_BOTLAR.values()), set(epdk_bot.YEDEK_MARKALAR.values()))
        self.assertEqual(set(epdk_bot.YEDEK_KAYNAKLAR), set(epdk_bot.YEDEK_MARKALAR.values()))
        self.assertLessEqual(set(epdk_bot.YEDEK_KAYNAKLAR.values()), config.OFFICIAL_REGIONAL_SOURCES)

    def test_epdk_botu_dosyaya_butun_markalari_canliya_yalniz_kendininkileri_yazar(self):
        import db_utils

        hepsi = [_kayit("Opet", 78.4, 90.3), _kayit("Petrol Ofisi", 78.4, 90.3)]
        with tempfile.TemporaryDirectory() as klasor:
            dosya = Path(klasor) / "yedek.json"
            with unittest.mock.patch.dict(os.environ, {epdk_bot.YEDEK_DOSYASI_DEGISKENI: str(dosya)}), \
                 unittest.mock.patch.object(epdk_bot, "kazi", return_value=(hepsi, 1, 1)), \
                 unittest.mock.patch.object(epdk_bot, "kayip_marka_alarmi") as alarm, \
                 unittest.mock.patch.object(db_utils, "save_to_supabase") as kaydet, \
                 unittest.mock.patch.object(db_utils, "finish_bot_run", return_value=0), \
                 unittest.mock.patch("builtins.print"):
                epdk_bot.main()
            self.assertEqual(y._dosyayi_oku(dosya), json.loads(json.dumps(hepsi)))
            self.assertEqual(y._dosyayi_oku(Path(klasor) / "yok.json"), [])
        kaydet.assert_called_once_with(hepsi[:1])
        self.assertEqual(alarm.call_args.args[0], hepsi)  # yedek markanın kaybı da görülür

    def test_kosucu_dusen_ve_kapali_botlari_yedege_bakimdan_once_verir(self):
        """po_bot düştü, tp_bot'un kaynağı bilinen arıza; news_bot'un yedeği yok."""
        def grup(botlar, *, failures, outages, mode):
            failures.append("po_bot.py")
            outages.append("tp_bot.py")

        komutlar = []

        def kos(komut, **_):
            komutlar.append([Path(komut[1]).name, *komut[2:]])
            return unittest.mock.Mock(returncode=0)

        with unittest.mock.patch.object(run_all_bots, "_run_bot_group", grup), \
             unittest.mock.patch.object(run_all_bots, "_run_news_bot"), \
             unittest.mock.patch.object(run_all_bots.subprocess, "run", kos), \
             unittest.mock.patch.object(run_all_bots, "resolve_system_alerts"), \
             unittest.mock.patch.dict(os.environ, {"FULLET_ALLOW_DB_WRITE": "1"}), \
             unittest.mock.patch.object(sys, "argv", ["run_all_bots.py", "--mode", "prices"]), \
             unittest.mock.patch("builtins.print"):
            self.assertEqual(run_all_bots.main(), 1)  # yedek koşuyu yeşile boyamaz
            dosya = os.environ[epdk_bot.YEDEK_DOSYASI_DEGISKENI]
        self.assertEqual(komutlar, [["yedek_fiyat.py", "--dosya", dosya, "--dusen", "po_bot.py", "tp_bot.py"],
                                    ["quarantine_old_prices.py"]])

    def test_yayindaki_uygulama_yedek_kaynagi_markanin_adiyla_etiketler(self):
        """1.0.7 station_bottom_sheet._sourceLabel: sıradaki ilk eşleşen parça etiketi belirler."""
        sira = ("opet", "bp", "petrolofisi", "aytemiz", "guzelenerji", "total", "tppd", "tp", "shell")
        beklenen = {"Petrol Ofisi": "petrolofisi", "Aytemiz": "aytemiz", "TotalEnergies": "total",
                    "Türkiye Petrolleri": "tppd", "Shell": "shell"}
        for marka, kaynak in epdk_bot.YEDEK_KAYNAKLAR.items():
            self.assertEqual(next(p for p in sira if p in kaynak), beklenen[marka])
        self.assertEqual(next(p for p in sira if p in shell_bot.KAYNAK), "shell")


if __name__ == "__main__":
    unittest.main()
