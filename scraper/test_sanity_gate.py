import contextlib
import io
import unittest
import unittest.mock
from datetime import timedelta

import sanity_gate


def setUpModule():
    # Reddedilen yakıt teyit için veritabanına bakar ve bekler; testler canlıya bağlanmaz.
    for ad, deger in (("supabase", None), ("TEYIT_BEKLEMESI_SN", 0)):
        yama = unittest.mock.patch.object(sanity_gate, ad, deger)
        yama.start()
        unittest.addModuleCleanup(yama.stop)


def _items(fuel, price, count=10):
    return [
        {"marka": "Shell", "il": f"IL{i}", "fiyatlar": {fuel: price}}
        for i in range(count)
    ]


class SanityGateTest(unittest.TestCase):
    def _patch_reference(self, medians):
        return unittest.mock.patch(
            "sanity_gate._reference_medians", return_value=medians
        )

    def test_shell_lpg_column_error_is_rejected(self):
        """Yol haritası S1-4 regresyon kilidi.

        Gerçek olay: Shell LPG'ye kilogram başına fuel oil fiyatı (37,68)
        yazılıyordu; diğer markalar ~31,3. Sapma %20 — kapı bunu tutmalı.
        """
        from sanity_gate import check_fuel_sanity

        with self._patch_reference({"LPG": 31.30}):
            rejected, reasons = check_fuel_sanity(_items("LPG", 37.68), "Shell")

        self.assertEqual(rejected, {"LPG"})
        self.assertIn("37.68", reasons["LPG"])
        self.assertIn("31.30", reasons["LPG"])

    def test_normal_regional_spread_is_accepted(self):
        # Canlı ölçüm: markalar arası medyan fark kuruş mertebesinde.
        from sanity_gate import check_fuel_sanity

        with self._patch_reference({"LPG": 31.30}):
            rejected, _ = check_fuel_sanity(_items("LPG", 31.35), "Shell")
        self.assertEqual(rejected, set())

    def test_gate_is_per_fuel_not_per_brand(self):
        """LPG reddedilse bile Motorin yazılmaya devam etmeli."""
        from sanity_gate import apply_sanity_gate

        items = [
            {"marka": "Shell", "il": f"IL{i}",
             "fiyatlar": {"LPG": 37.68, "Motorin": 81.75}}
            for i in range(10)
        ]
        with self._patch_reference({"LPG": 31.30, "Motorin": 82.00}), \
                unittest.mock.patch("sanity_gate.create_system_alert") as alert, \
                unittest.mock.patch("sanity_gate.resolve_system_alerts"):
            filtered, rejected = apply_sanity_gate(items, "Shell")

        self.assertEqual(len(filtered), 10)
        for item in filtered:
            self.assertNotIn("LPG", item["fiyatlar"])
            self.assertEqual(item["fiyatlar"]["Motorin"], 81.75)
        # Reddedilen yakıt çağırana bildirilmeli: "raporlanmayanı unknown yap"
        # süpürgesi bu yakıtı muaf tutmazsa kapı, koruduğu veriyi siler.
        self.assertEqual(rejected, {"LPG"})
        alert.assert_called_once()
        self.assertEqual(alert.call_args.kwargs["severity"], "critical")

    def test_small_samples_are_not_gated(self):
        # Tek tük örnekte medyan anlamsız; kapı uygulanmamalı.
        from sanity_gate import check_fuel_sanity

        with self._patch_reference({"LPG": 31.30}):
            rejected, _ = check_fuel_sanity(_items("LPG", 37.68, count=2), "Shell")
        self.assertEqual(rejected, set())

    def test_missing_reference_disables_the_gate(self):
        # Karşılaştırılacak marka yoksa yazmayı engellemek daha zararlı olur.
        from sanity_gate import check_fuel_sanity

        with self._patch_reference({}):
            rejected, _ = check_fuel_sanity(_items("LPG", 37.68), "Shell")
        self.assertEqual(rejected, set())

    def test_items_left_without_any_fuel_are_dropped(self):
        from sanity_gate import apply_sanity_gate

        with self._patch_reference({"LPG": 31.30}), \
                unittest.mock.patch("sanity_gate.create_system_alert"), \
                unittest.mock.patch("sanity_gate.resolve_system_alerts"):
            filtered, rejected = apply_sanity_gate(_items("LPG", 37.68), "Shell")
        self.assertEqual(filtered, [])
        self.assertEqual(rejected, {"LPG"})

    def test_rejected_fuel_is_exempt_from_unknown_sweep(self):
        """Kapı reddettiği yakıtı unknown süpürgesinden muaf tutmalı.

        Regresyon: kapı LPG'yi reddedince LPG öğelerden düşüyor, süpürge de
        onu "bu koşuda raporlanmadı" sayıp mevcut SAĞLAM LPG fiyatlarını
        unknown'a çeviriyordu. Kapı, koruması gereken veriyi siliyordu.
        """
        import db_utils

        with self._patch_reference({"LPG": 31.30, "Motorin": 82.00}), \
                unittest.mock.patch("sanity_gate.create_system_alert"), \
                unittest.mock.patch("sanity_gate.resolve_system_alerts"):
            kept, rejected = db_utils._apply_sanity_gate_for_brands([
                {"marka": "Shell", "il": f"IL{i}",
                 "fiyatlar": {"LPG": 37.68, "Motorin": 81.75}}
                for i in range(10)
            ])

        self.assertEqual(rejected, {"LPG"})
        self.assertEqual(len(kept), 10)
        self.assertTrue(all("LPG" not in item["fiyatlar"] for item in kept))


class KaynakButunluguTest(unittest.TestCase):
    """Aytemiz vakası (4 Ağustos 2026) regresyon kilidi.

    Aytemiz'in fiyat tablosundaki İKİ fiyat da yanlıştı ama yalnızca biri
    ana eşiği aşabildi:

        Motorin  67,17 TL  (piyasa 82,14)  -> sapma %18,9  reddedildi
        Benzin   64,86 TL  (piyasa 68,20)  -> sapma  %5,6  GEÇTİ

    Geçen benzin fiyatı 81 ilin 79'unda "en ucuz" çıkıp kullanıcıyı yanlış
    istasyona yönlendirdi. İki fiyat da aynı HTML tablosundan geliyordu.
    """

    def _patch_reference(self, medians):
        return unittest.mock.patch(
            "sanity_gate._reference_medians", return_value=medians
        )

    def _aytemiz_items(self):
        return [
            {"marka": "Aytemiz", "il": f"IL{i}",
             "fiyatlar": {"Motorin": 67.17, "Kursunsuz 95": 64.86}}
            for i in range(10)
        ]

    def test_kardes_yakit_da_sapiyorsa_reddedilir(self):
        from sanity_gate import check_fuel_sanity

        with self._patch_reference({"Motorin": 82.14, "Kursunsuz 95": 68.20}):
            rejected, reasons = check_fuel_sanity(self._aytemiz_items(), "Aytemiz")

        self.assertEqual(rejected, {"Motorin", "Kursunsuz 95"})
        self.assertIn("kaynağın bütünlüğü", reasons["Kursunsuz 95"])

    def test_temiz_kardes_yakit_korunur(self):
        """Shell LPG vakası bozulmamalı: Motorin %0,3 sapiyordu, tertemizdi.

        Kaynak butunlugu kurali fazla genis olursa saglam veriyi de atar —
        bu test o asiriligi engeller.
        """
        from sanity_gate import check_fuel_sanity

        items = [
            {"marka": "Shell", "il": f"IL{i}",
             "fiyatlar": {"LPG": 37.68, "Motorin": 81.75}}
            for i in range(10)
        ]
        with self._patch_reference({"LPG": 31.30, "Motorin": 82.00}):
            rejected, _ = check_fuel_sanity(items, "Shell")

        self.assertEqual(rejected, {"LPG"})

    def test_hicbir_yakit_reddedilmezse_kural_devreye_girmez(self):
        from sanity_gate import check_fuel_sanity

        items = [
            {"marka": "Opet", "il": f"IL{i}",
             "fiyatlar": {"Motorin": 82.50, "Kursunsuz 95": 65.00}}
            for i in range(10)
        ]
        # Kursunsuz 95 tek basina %4,7 sapiyor ama hicbir kardes reddedilmedi.
        with self._patch_reference({"Motorin": 82.60, "Kursunsuz 95": 68.20}):
            rejected, _ = check_fuel_sanity(items, "Opet")

        self.assertEqual(rejected, set())


class TotalLpgVakasiTest(unittest.TestCase):
    """19 Aralık 2026 TotalEnergies LPG vakası regresyon kilidi.

    TotalEnergies API'si 955 ilçe satırının yalnızca birinde otogaz verdi:
    İstanbul MERKEZ-ANADOLU = 69,64 TL (piyasa 45,90; aynı satırda benzin
    74,80). Değer 11 Aralık'tan itibaren 34 ilçe adı altındaki 90 istasyonda
    durdu, referans medyanın tamamı oldu ve Petrol Ofisi'nin DOĞRU LPG'si
    (46,80) %32,8 sapmayla 12 Aralık'tan itibaren reddedildi. Ülke genelinde
    LPG 90 istasyona düştü.
    """

    def _total_rows(self):
        # Canlıdan: aynı değer, aynı il, 34 farklı ilçe adı, 90 istasyon.
        return [
            {"yakit_tipi": "LPG", "fiyat": 69.64,
             "istasyonlar": {"marka": "TotalEnergies", "il": "ISTANBUL",
                             "ilce": f"ILCE{i % 34}"}}
            for i in range(90)
        ]

    def test_tek_kaynak_degeri_referans_olamaz(self):
        from sanity_gate import _medians_from_rows

        self.assertNotIn("LPG", _medians_from_rows(self._total_rows(), "Petrol Ofisi"))

    def test_dogru_po_lpg_artik_reddedilmez(self):
        from sanity_gate import _medians_from_rows, check_fuel_sanity

        reference = _medians_from_rows(self._total_rows(), "Petrol Ofisi")
        items = [
            {"marka": "Petrol Ofisi", "il": f"IL{i}",
             "fiyatlar": {"LPG": 46.80, "Kursunsuz 95": 75.00, "Motorin": 86.00}}
            for i in range(81)
        ]
        with unittest.mock.patch("sanity_gate._reference_medians", return_value=reference):
            rejected, _ = check_fuel_sanity(items, "Petrol Ofisi")
        self.assertEqual(rejected, set())

    def test_kopyalar_ve_bagimsiz_gozlemler_karisikken_medyan_gozlemlere_yakin(self):
        # Asıl mekanizma: 90 kopya tek gözlem sayılınca bozuk değer medyanı
        # sürükleyemez. Eski satır sayan mantık burada 69,64 verirdi.
        from sanity_gate import _medians_from_rows

        independent = [
            {"yakit_tipi": "LPG", "fiyat": 46.50 + i * 0.01,
             "istasyonlar": {"marka": "Opet", "il": f"IL{i}", "ilce": "MERKEZ"}}
            for i in range(10)
        ]
        reference = _medians_from_rows(self._total_rows() + independent, "Petrol Ofisi")
        self.assertAlmostEqual(reference["LPG"], 46.55, places=2)

    def test_bagimsiz_gozlemler_hala_referans_olur(self):
        # Kapı devre dışı kalmamalı: farklı illerden gelen gerçek gözlemler
        # referans kurmaya devam eder ve birim hatasını yakalar.
        from sanity_gate import _medians_from_rows

        rows = [
            {"yakit_tipi": "LPG", "fiyat": 46.50 + i * 0.01,
             "istasyonlar": {"marka": "Opet", "il": f"IL{i}", "ilce": "MERKEZ"}}
            for i in range(10)
        ]
        self.assertAlmostEqual(_medians_from_rows(rows, "Petrol Ofisi")["LPG"], 46.545, places=3)

    def test_satir_ici_imkansiz_lpg_atilir(self):
        from sanity_gate import drop_implausible_lpg

        items = [{"marka": "TotalEnergies", "il": "ISTANBUL", "ilce": "MERKEZ-ANADOLU",
                  "fiyatlar": {"Kursunsuz 95": 74.80, "Motorin": 85.80, "LPG": 69.64}}]
        kept, dropped = drop_implausible_lpg(items)

        self.assertEqual(kept[0]["fiyatlar"], {"Kursunsuz 95": 74.80, "Motorin": 85.80})
        self.assertEqual(len(dropped), 1)
        self.assertIn("69.64", dropped[0])

    def test_gercek_piyasa_oranlari_korunur(self):
        from sanity_gate import drop_implausible_lpg

        items = [
            # 19 Ara 2026 PO İstanbul Avrupa: 46,50 / 75,00 = 0,62
            {"marka": "Petrol Ofisi", "il": "ISTANBUL",
             "fiyatlar": {"Kursunsuz 95": 75.00, "LPG": 46.50}},
            # Ağustos 2026 kayıtları: ~31,30 / ~68,20 = 0,46
            {"marka": "Petrol Ofisi", "il": "ANKARA",
             "fiyatlar": {"Kursunsuz 95": 68.20, "LPG": 31.30}},
            # fiyat_gecmisi'nde ölçülen uçlar (Haz-Ara 2026): 0,742 ve 0,388
            {"marka": "Petrol Ofisi", "il": "IZMIR",
             "fiyatlar": {"Kursunsuz 95": 70.30, "LPG": 52.19}},
            {"marka": "TotalEnergies", "il": "BURSA",
             "fiyatlar": {"Kursunsuz 95": 87.00, "LPG": 33.76}},
        ]
        kept, dropped = drop_implausible_lpg(items)
        self.assertEqual(kept, items)
        self.assertEqual(dropped, [])

    def test_benzini_olmayan_satira_dokunulmaz(self):
        from sanity_gate import drop_implausible_lpg

        items = [{"marka": "X", "il": "IL", "fiyatlar": {"LPG": 69.64}}]
        kept, dropped = drop_implausible_lpg(items)
        self.assertEqual(kept, items)
        self.assertEqual(dropped, [])

    def test_atilan_lpg_reddedilmis_sayilmaz_ve_uyari_acilir(self):
        """Atılan LPG süpürgeden MUAF olmamalı: yazılmış bozuk değer
        (90 istasyondaki 69,64) unknown'a çekilsin ki kullanıcı görmesin."""
        from sanity_gate import apply_sanity_gate

        items = [{"marka": "TotalEnergies", "il": "ISTANBUL", "ilce": "MERKEZ-ANADOLU",
                  "fiyatlar": {"Kursunsuz 95": 74.80, "Motorin": 85.80, "LPG": 69.64}}]
        with unittest.mock.patch("sanity_gate._reference_medians", return_value={}), \
                unittest.mock.patch("sanity_gate.create_system_alert") as alert, \
                unittest.mock.patch("sanity_gate.resolve_system_alerts"):
            filtered, rejected = apply_sanity_gate(items, "TotalEnergies")

        self.assertEqual(rejected, set())
        self.assertNotIn("LPG", filtered[0]["fiyatlar"])
        alert.assert_called_once()
        self.assertEqual(alert.call_args.kwargs["severity"], "warning")
        self.assertEqual(alert.call_args.kwargs["source"],
                         "sanity_gate_lpg_orani:TotalEnergies")


    def test_sistematik_bant_disi_lpg_korunur_ve_kritik_alarm_acilir(self):
        """Piyasa oranı bandı aşarsa sağlam LPG süpürgeye SİLİNMEMELİ.

        Ekim'den Kasım'a oran medyanı 0,48'den 0,69'a çıktı. Benzer bir hareket
        PO'nun bütün satırlarını bant dışına itse ve bunlar "raporlanmadı"
        sayılsa, süpürge 2.586 doğru LPG fiyatını unknown'a çekerdi.
        """
        from sanity_gate import apply_sanity_gate

        items = [
            {"marka": "Petrol Ofisi", "il": f"IL{i}",
             "fiyatlar": {"Kursunsuz 95": 75.00, "Motorin": 86.00, "LPG": 67.50}}
            for i in range(82)
        ]
        with unittest.mock.patch("sanity_gate._reference_medians", return_value={}), \
                unittest.mock.patch("sanity_gate.create_system_alert") as alert, \
                unittest.mock.patch("sanity_gate.resolve_system_alerts"):
            filtered, rejected = apply_sanity_gate(items, "Petrol Ofisi")

        self.assertEqual(rejected, {"LPG"})  # süpürgeden muaf -> korunur
        self.assertEqual(len(filtered), 82)
        self.assertTrue(all("LPG" not in item["fiyatlar"] for item in filtered))
        self.assertTrue(all(item["fiyatlar"]["Motorin"] == 86.00 for item in filtered))
        alert.assert_called_once()
        self.assertEqual(alert.call_args.kwargs["severity"], "critical")
        self.assertEqual(alert.call_args.kwargs["source"],
                         "sanity_gate_lpg_orani:Petrol Ofisi")

    def test_oran_atmasi_ve_medyan_reddi_ayni_kosuda(self):
        """Birleşik durum: oran kuralı bir satırı atar, medyan kuralı da LPG'yi
        reddeder. LPG reddedildiği için süpürgeden muaftır; eski değerler
        (atılan satırınki dahil) bu koşuda yerinde kalır. Alarm metni bunu
        kesin bir unknown vaadi gibi değil, koşullu anlatır."""
        from sanity_gate import apply_sanity_gate

        items = [{"marka": "TotalEnergies", "il": "ISTANBUL", "ilce": "MERKEZ-ANADOLU",
                  "fiyatlar": {"Kursunsuz 95": 74.80, "LPG": 69.64}}]
        items += [{"marka": "TotalEnergies", "il": f"IL{i}",
                   "fiyatlar": {"Kursunsuz 95": 75.00, "LPG": 60.00}}
                  for i in range(10)]
        with unittest.mock.patch("sanity_gate._reference_medians",
                                 return_value={"LPG": 46.50, "Kursunsuz 95": 75.00}), \
                unittest.mock.patch("sanity_gate.create_system_alert") as alert, \
                unittest.mock.patch("sanity_gate.resolve_system_alerts"):
            filtered, rejected = apply_sanity_gate(items, "TotalEnergies")

        self.assertEqual(rejected, {"LPG"})
        self.assertTrue(all("LPG" not in item["fiyatlar"] for item in filtered))
        warning = next(c for c in alert.call_args_list
                       if c.kwargs["source"].startswith("sanity_gate_lpg_orani:"))
        self.assertEqual(warning.kwargs["severity"], "warning")
        self.assertIn("reddedilmediyse", warning.kwargs["message"])


class KolonKarismasiTest(unittest.TestCase):
    PIYASA = {"Kursunsuz 95": 79.4, "Motorin": 86.4}

    def _reddedilen(self, benzin, motorin, teyitli=(), piyasa=None):
        ogeler = [{"marka": "Aytemiz", "il": f"IL{i}", "fiyatlar": {"Kursunsuz 95": benzin, "Motorin": motorin}}
                  for i in range(10)]
        with unittest.mock.patch.object(sanity_gate, "_reference_medians", return_value=piyasa or self.PIYASA):
            return sanity_gate.check_fuel_sanity(ogeler, "Aytemiz", teyitli)[0]

    def test_yer_degistiren_sutunlar_yuzde_onun_altinda_da_reddedilir(self):
        self.assertEqual(self._reddedilen(86.3, 79.3), {"Kursunsuz 95", "Motorin"})

    def test_iki_kez_okunan_sutunda_yalniz_yanlis_yakit_reddedilir(self):
        self.assertEqual(self._reddedilen(79.3, 79.3), {"Motorin"})
        self.assertEqual(self._reddedilen(86.3, 86.3), {"Kursunsuz 95"})

    def test_olagan_ve_buyuk_zam_gecer(self):
        for benzin, motorin in ((79.3, 86.3), (79.3, 90.3), (83.4, 86.3), (83.4, 90.4)):
            with self.subTest(benzin=benzin, motorin=motorin):
                self.assertEqual(self._reddedilen(benzin, motorin), set())

    def test_teyit_edilen_ya_da_fiyatlari_zaten_yakin_piyasada_kural_uygulanmaz(self):
        self.assertEqual(self._reddedilen(79.3, 79.9, teyitli=["Motorin"]), set())
        self.assertEqual(self._reddedilen(82.5, 80.0, piyasa={"Kursunsuz 95": 80.0, "Motorin": 82.5}), set())


class TekIldeBozukFiyatTest(unittest.TestCase):
    def _gecir(self, **bozuk):
        ogeler = [{"marka": "Petrol Ofisi", "il": f"IL{i}", "fiyatlar": {"Kursunsuz 95": 79.4, "Motorin": 86.4}}
                  for i in range(10)]
        ogeler.append({"marka": "Petrol Ofisi", "il": "IZMIR", "fiyatlar": {"Kursunsuz 95": 79.0, "Motorin": 86.0, **bozuk}})
        with unittest.mock.patch.object(sanity_gate, "create_system_alert") as ac, \
                unittest.mock.patch.object(sanity_gate, "resolve_system_alerts") as kapat, \
                contextlib.redirect_stdout(io.StringIO()):
            kalan = sanity_gate._aykiri_illeri_ayikla(ogeler, "Petrol Ofisi")
        return len(kalan), ac.call_count, kapat.call_count

    def test_bozuk_il_butun_satiriyla_atilir_uyari_acilir(self):
        for bozuk in ({"Kursunsuz 95": 57.5}, {"Motorin": 860.0}, {"Kursunsuz 95": 86.0, "Motorin": 79.0}):
            with self.subTest(bozuk):
                self.assertEqual(self._gecir(**bozuk), (10, 1, 0))

    def test_ada_fiyati_ve_zam_gecesinde_yari_guncel_sayfa_gecer(self):
        for bozuk in ({}, {"Motorin": 89.0}, {"Kursunsuz 95": 83.4, "Motorin": 90.4}):
            with self.subTest(bozuk):
                self.assertEqual(self._gecir(**bozuk), (11, 0, 1))


class PiyasaTeyidiTest(unittest.TestCase):
    """13 Ağustos 2026: motorin 81,8'den 72,7'ye inince altı marka da reddedilmişti."""

    ESKI, YENI = 81.8, 72.7

    def _kapidan_gecir(self, marka="Petrol Ofisi", kaynak="petrolofisi.com.tr/x", *,
                       redler=(), sonraki_redler=None, kayitli=(), fiyatlar=None, referanslar=None):
        """(reddedilenler, açılan alarmlar, bekleme sayısı). `redler`: kapının önceki retleri."""
        istemci = unittest.mock.MagicMock()
        sorgu = istemci.table.return_value.select.return_value.like.return_value
        yanitlar = [redler, redler if sonraki_redler is None else sonraki_redler]
        # Beklemeden önce ilk, sonra ikinci yanıt okunur.
        sorgu.order.return_value.limit.return_value.execute.side_effect = lambda: unittest.mock.Mock(
            data=[{"metadata": red} for red in yanitlar[bekle.call_count]])
        ogeler = [{"marka": marka, "il": f"IL{i}", "veri_kaynagi": kaynak,
                   "fiyatlar": dict(fiyatlar or {"Motorin": self.YENI})} for i in range(10)]
        alarmlar = []
        yama = unittest.mock.patch.object
        with yama(sanity_gate, "supabase", istemci), \
                yama(sanity_gate, "_reference_medians", side_effect=referanslar,
                     return_value={"Motorin": self.ESKI, "Kursunsuz 95": 68.2}), \
                yama(sanity_gate, "tum_satirlar", return_value=list(kayitli)), \
                yama(sanity_gate, "create_system_alert", lambda **k: alarmlar.append(k)), \
                yama(sanity_gate, "resolve_system_alerts"), \
                yama(sanity_gate.time, "sleep") as bekle, \
                contextlib.redirect_stdout(io.StringIO()):
            _, reddedilen = sanity_gate.apply_sanity_gate(ogeler, marka)
        return reddedilen, alarmlar, bekle.call_count

    @staticmethod
    def _red(marka="Aytemiz", kaynak="Aytemiz", medyan=72.67, yas=timedelta(minutes=1), yakit="Motorin"):
        an = sanity_gate.iso_utc(sanity_gate.now_utc() - yas)
        return {"brand": marka, "fuel": yakit, "kaynak": kaynak, "gelen_medyan": medyan, "an": an}

    @staticmethod
    def _satirlar(marka, fiyat, kaynak="x", il_sayisi=10):
        return [{"fiyat": fiyat, "veri_kaynagi": kaynak, "istasyonlar": {"marka": marka, "il": f"IL{i}"}}
                for i in range(il_sayisi)]

    def test_baska_marka_da_ayni_seviyede_reddedildiyse_yazilir(self):
        self.assertEqual(self._kapidan_gecir(redler=[self._red()]), (set(), [], 0))

    def test_ilk_reddedilen_marka_obur_botlari_bekler(self):
        reddedilen, alarmlar, bekleme = self._kapidan_gecir(sonraki_redler=[self._red()])
        self.assertEqual((reddedilen, bekleme), (set(), 1))
        # Beklemeden önceki alarm, aynı anda çalışan markanın okuyacağı kayıttır.
        kayit = alarmlar[0]["metadata"]
        self.assertEqual((kayit["fuel"], kayit["gelen_medyan"], kayit["kaynak"]), ("Motorin", 72.7, "Petrol Ofisi"))
        self.assertEqual(self._kapidan_gecir("Aytemiz", "aytemiz.com.tr/x", redler=[kayit])[0], set())

    def test_bir_yakitin_teyidi_oburunun_beklemesini_atlatmaz(self):
        """Öbür bot alarmlarını sırayla yazar; arada okuyan yalnız ilkini görür."""
        fiyatlar = {"Motorin": self.YENI, "Kursunsuz 95": 60.0}
        benzin = self._red(yakit="Kursunsuz 95", medyan=60.1)
        reddedilen, _, bekleme = self._kapidan_gecir(redler=[benzin], sonraki_redler=[benzin, self._red()],
                                                     fiyatlar=fiyatlar)
        self.assertEqual((reddedilen, bekleme), (set(), 1))

    def test_beklerken_referans_degisip_baska_yakit_reddedilirse_alarm_acilir(self):
        onceki, sonraki = ({"Motorin": self.ESKI, "Kursunsuz 95": 68.2}, {"Motorin": self.YENI, "Kursunsuz 95": 90.0})
        fiyatlar = {"Motorin": self.YENI, "Kursunsuz 95": 68.0}
        reddedilen, alarmlar, _ = self._kapidan_gecir(fiyatlar=fiyatlar, referanslar=[onceki, onceki, sonraki])
        self.assertEqual(reddedilen, {"Kursunsuz 95"})
        self.assertEqual(alarmlar[-1]["metadata"]["fuel"], "Kursunsuz 95")

    def test_yeni_seviyeye_gecmis_kayitli_marka_teyit_eder(self):
        self.assertEqual(self._kapidan_gecir(kayitli=self._satirlar("Aytemiz", 72.6))[0], set())

    def test_teyit_sayilmayanlar(self):
        for ad, secenekler in {
            "teyit yok": {},
            "başka seviye": {"redler": [self._red(medyan=67.17)]},
            "başka yakıt": {"redler": [self._red(yakit="LPG")]},
            "kendi önceki reddi": {"redler": [self._red("Petrol Ofisi", "Petrol Ofisi")]},
            "eski ret": {"redler": [self._red(yas=timedelta(hours=25))]},
            "eski sürümün alarmı": {"redler": [{"brand": "Aytemiz", "fuel": "Motorin"}]},
            "tek kayıtlı gözlem": {"kayitli": self._satirlar("Aytemiz", 72.6, il_sayisi=1)},
            "eski seviyedeki marka": {"kayitli": self._satirlar("Aytemiz", 81.8)},
        }.items():
            with self.subTest(ad):
                reddedilen, alarmlar, bekleme = self._kapidan_gecir(**secenekler)
                self.assertEqual((reddedilen, len(alarmlar), bekleme), ({"Motorin"}, 1, 1))

    def test_ayni_kaynaktan_okunan_markalar_birbirini_teyit_etmez(self):
        """Shell ve Opet EPDK'dan; botu düşen markanın yedeği de EPDK'dan yazılır."""
        opet = self._red("Opet", "EPDK")
        for marka in ("Shell", "Petrol Ofisi"):
            reddedilen, *_ = self._kapidan_gecir(marka, "epdk.gov.tr/bildirim/x", redler=[opet],
                                                 kayitli=self._satirlar("Aytemiz", 72.6, "epdk.gov.tr/bildirim/aytemiz"))
            self.assertEqual(reddedilen, {"Motorin"}, marka)

    def test_teyitli_yakit_kardesini_supheli_yapmaz(self):
        fiyatlar = {"Motorin": self.YENI, "Kursunsuz 95": 64.86}
        self.assertEqual(self._kapidan_gecir(redler=[self._red()], fiyatlar=fiyatlar)[0], set())

    def test_teyit_okunamazsa_ret_gecerli(self):
        with unittest.mock.patch.object(sanity_gate, "_teyit_eden", side_effect=TimeoutError()):
            self.assertEqual(self._kapidan_gecir()[0], {"Motorin"})


class ReferansOkumaTest(unittest.TestCase):
    """Diğer markalar okunamazsa kapı açık kalmaz: marka o koşuda yazılmaz."""

    KAYNAK = "epdk.gov.tr/bildirim/shell"

    def _kaydet(self, *okuma_sonuclari):
        """Fiyatı kaydetmeyi dener; (özet, açılan ve kapatılan alarm kaynakları) döner."""
        import db_utils

        acilan, kapanan = [], []
        yama = unittest.mock.patch.object
        with contextlib.ExitStack() as yigin:
            for y in (
                yama(db_utils, "supabase", unittest.mock.MagicMock()),
                yama(sanity_gate, "supabase", unittest.mock.MagicMock()),
                yama(sanity_gate, "tum_satirlar", side_effect=okuma_sonuclari),
                yama(db_utils, "is_dry_run", return_value=False),
                yama(db_utils, "is_write_allowed", return_value=True),
                yama(db_utils, "_station_targets", return_value=[{"id": "st"}]),
                yama(db_utils, "_bulk_upsert_prices", return_value=1),
                yama(db_utils, "_sweep_unreported_fuels", return_value=(0, 0)),
                yama(sanity_gate, "create_system_alert", lambda **k: acilan.append(k["source"])),
                yama(sanity_gate, "resolve_system_alerts", lambda **k: kapanan.append(k["source"])),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                yigin.enter_context(y)
            ozet = db_utils.save_to_supabase(
                [{"marka": "Shell", "il": "BOLU", "veri_kaynagi": self.KAYNAK, "fiyatlar": {"Motorin": 87.0}}],
                default_brand="Shell",
            )
            yazildi = db_utils._bulk_upsert_prices.called
        return ozet, yazildi, acilan, kapanan

    def test_iki_okuma_da_duserse_marka_yazilmaz(self):
        ozet, yazildi, acilan, kapanan = self._kaydet(TimeoutError(), TimeoutError())
        self.assertFalse(yazildi)
        self.assertEqual((ozet.prices_touched, ozet.write_errors), (0, 0))
        self.assertIn("okunamadı", ozet.not_written_reason)
        self.assertEqual(acilan, ["sanity_gate_referans:Shell"])
        self.assertNotIn("sanity_gate:Shell", kapanan, "denetlenmeyen markanın açık alarmı kapanmamalı")

    def test_ikinci_okuma_basariliysa_yazilir_ve_uyari_kapanir(self):
        ozet, yazildi, acilan, kapanan = self._kaydet(TimeoutError(), [])
        self.assertTrue(yazildi)
        self.assertEqual((ozet.prices_touched, ozet.write_errors, acilan), (1, 0, []))
        self.assertIn("sanity_gate_referans:Shell", kapanan)

if __name__ == "__main__":
    unittest.main()
