import json
import unittest
from datetime import datetime, timedelta, timezone

from zam_tespiti import (
    Degisim,
    _hepsini_oku,
    degisimleri_hazirla,
    il_ozeti,
    main,
    marka_olaylari,
    ozet_olustur,
    piyasa_olaylari,
    populasyon_hesapla,
)

T0 = datetime(2026, 12, 10, 21, 20, tzinfo=timezone.utc)
ILLER = ("ISTANBUL", "ANKARA", "IZMIR", "BURSA")


def _kosu(marka, yakit, fark, n=100, eski=74.0, zaman=T0, onek=None, il_farki=None):
    """Bir koşuda markanın n istasyonunun fiyatını `fark` kadar değiştirir."""
    onek = onek or marka
    degisimler = []
    for i in range(n):
        il = ILLER[i % len(ILLER)]
        f = (il_farki or {}).get(il, fark)
        degisimler.append(Degisim(
            istasyon_id=f"{onek}-{i}", marka=marka, il=il, yakit=yakit,
            eski=eski, yeni=round(eski + f, 2), zaman=zaman + timedelta(seconds=i),
        ))
    return degisimler


POP = {(m, y): 100 for m in ("Opet", "Petrol Ofisi", "TotalEnergies", "Aytemiz", "TP")
       for y in ("Kursunsuz 95", "Motorin", "LPG")}


class MarkaOlaylariTest(unittest.TestCase):
    def test_gercek_zam_olay_olur(self):
        olaylar = marka_olaylari(_kosu("Opet", "Kursunsuz 95", 2.10), POP)
        self.assertEqual(len(olaylar), 1)
        olay = olaylar[0]
        self.assertEqual((olay.marka, olay.yakit, olay.fark, olay.istasyon), ("Opet", "Kursunsuz 95", 2.10, 100))
        self.assertEqual(olay.kapsam, 1.0)
        self.assertAlmostEqual(olay.oran, 2.10 / 74.0, places=4)

    def test_gunluk_kipirti_olay_olmaz(self):
        self.assertEqual(marka_olaylari(_kosu("Opet", "Motorin", 0.30), POP), [])

    def test_markanin_kucuk_bir_kismi_olay_olmaz(self):
        # 40 istasyon değişti ama marka 100 istasyonda fiyat gösteriyor: kapsam %40.
        self.assertEqual(marka_olaylari(_kosu("Petrol Ofisi", "Motorin", 1.60, n=40), POP), [])

    def test_az_istasyonlu_degisim_olay_olmaz(self):
        pop = {("Petrol Ofisi", "Motorin"): 10}
        self.assertEqual(marka_olaylari(_kosu("Petrol Ofisi", "Motorin", 1.60, n=10), pop), [])

    def test_populasyonu_bilinmeyen_marka_olay_olmaz(self):
        self.assertEqual(marka_olaylari(_kosu("Shell", "Motorin", 3.0), POP), [])

    def test_karisik_yon_olay_olmaz(self):
        degisimler = _kosu("Opet", "Motorin", 1.0, n=60) + _kosu("Opet", "Motorin", -1.0, n=40, onek="x")
        self.assertEqual(marka_olaylari(degisimler, POP), [])

    def test_ayni_kosuda_geri_alinan_fiyat_degisim_sayilmaz(self):
        ileri = _kosu("Opet", "Motorin", 5.0)
        geri = [Degisim(d.istasyon_id, d.marka, d.il, d.yakit, d.yeni, d.eski, d.zaman + timedelta(minutes=30))
                for d in ileri]
        self.assertEqual(marka_olaylari(ileri + geri, POP), [])

    def test_alti_saat_arayla_iki_kosu_iki_olaydir(self):
        degisimler = (_kosu("Opet", "Motorin", 1.50)
                      + _kosu("Opet", "Motorin", 2.00, eski=75.5, zaman=T0 + timedelta(hours=6)))
        olaylar = marka_olaylari(degisimler, POP)
        self.assertEqual([o.fark for o in olaylar], [1.50, 2.00])

    def test_esik_tutari_tam_sinirda_olay_olur(self):
        self.assertEqual(len(marka_olaylari(_kosu("Opet", "Motorin", 0.50), POP)), 1)
        self.assertEqual(marka_olaylari(_kosu("Opet", "Motorin", 0.49), POP), [])

    def test_kapsam_tam_yarida_olay_olur(self):
        self.assertEqual(len(marka_olaylari(_kosu("Opet", "Motorin", 2.0, n=50), POP)), 1)
        self.assertEqual(marka_olaylari(_kosu("Opet", "Motorin", 2.0, n=49), POP), [])

    def test_en_az_istasyon_siniri(self):
        self.assertEqual(len(marka_olaylari(_kosu("Opet", "Motorin", 2.0, n=20), {("Opet", "Motorin"): 20})), 1)
        self.assertEqual(marka_olaylari(_kosu("Opet", "Motorin", 2.0, n=19), {("Opet", "Motorin"): 19}), [])

    def test_yon_tutarliligi_tam_sinirda_olay_olur(self):
        sinirda = _kosu("Opet", "Motorin", 1.0, n=90) + _kosu("Opet", "Motorin", -1.0, n=10, onek="x")
        self.assertEqual(len(marka_olaylari(sinirda, POP)), 1)
        alti = _kosu("Opet", "Motorin", 1.0, n=89) + _kosu("Opet", "Motorin", -1.0, n=11, onek="x")
        self.assertEqual(marka_olaylari(alti, POP), [])

    def test_bos_girdi(self):
        self.assertEqual(marka_olaylari([], POP), [])
        self.assertEqual(piyasa_olaylari([]), [])
        self.assertEqual(ozet_olustur([], [], [], T0), {"olusturma": "2026-12-10T21:20:00Z", "zam_akisi": [], "iller": {}})

    def test_ili_olmayan_istasyon_il_farkina_girmez(self):
        degisimler = [Degisim(d.istasyon_id, d.marka, None if i % 2 else d.il, d.yakit, d.eski, d.yeni, d.zaman)
                      for i, d in enumerate(_kosu("Opet", "Motorin", 2.0))]
        olay = marka_olaylari(degisimler, POP)[0]
        self.assertEqual(olay.istasyon, 100)
        self.assertEqual(set(olay.il_farklari), {"ISTANBUL", "IZMIR"})

    def test_il_farklari_ilin_medyanidir(self):
        olay = marka_olaylari(_kosu("TP", "Motorin", 3.09, il_farki={"ISTANBUL": 3.19}), POP)[0]
        self.assertEqual(olay.il_farklari["ISTANBUL"], 3.19)
        self.assertEqual(olay.il_farklari["ANKARA"], 3.09)
        self.assertEqual(olay.fark, 3.09)


class PiyasaOlaylariTest(unittest.TestCase):
    def test_markalar_saatler_arayla_tek_olayda_birlesir(self):
        degisimler = (_kosu("Opet", "Kursunsuz 95", -5.99)
                      + _kosu("Petrol Ofisi", "Kursunsuz 95", -5.90)
                      + _kosu("TotalEnergies", "Kursunsuz 95", -5.90)
                      + _kosu("Aytemiz", "Kursunsuz 95", -5.99, zaman=T0 + timedelta(hours=14)))
        olaylar = piyasa_olaylari(marka_olaylari(degisimler, POP))
        self.assertEqual(len(olaylar), 1)
        olay = olaylar[0]
        self.assertEqual(olay.yon, "indirim")
        self.assertEqual(olay.markalar, ("Aytemiz", "Opet", "Petrol Ofisi", "TotalEnergies"))
        self.assertTrue(olay.teyitli)
        self.assertFalse(olay.supheli)
        self.assertEqual(olay.zaman, T0)
        self.assertAlmostEqual(olay.fark, -5.945, delta=0.006)

    def test_bir_bucuk_gun_gec_uygulayan_marka_ayni_olaya_katilir(self):
        # 25–27 Kasım motorin indirimi: Opet ve TotalEnergies 37 saat sonra uyguladı.
        degisimler = (_kosu("Aytemiz", "Motorin", -4.18)
                      + _kosu("Petrol Ofisi", "Motorin", -4.20)
                      + _kosu("Opet", "Motorin", -4.30, zaman=T0 + timedelta(hours=37))
                      + _kosu("TotalEnergies", "Motorin", -4.20, zaman=T0 + timedelta(hours=37)))
        olaylar = piyasa_olaylari(marka_olaylari(degisimler, POP))
        self.assertEqual(len(olaylar), 1)
        self.assertEqual(len(olaylar[0].markalar), 4)

    def test_sonuc_girdi_sirasindan_bagimsizdir(self):
        # Aynı anda +2,0 / +2,5 / +3,0: referans tutar ilk işlenen olaydan gelir ve
        # sıraya göre farklı gruplar çıkabilir; işleme sırası (zaman, marka) sabittir.
        olaylar = marka_olaylari(
            _kosu("Aytemiz", "Motorin", 2.0) + _kosu("Opet", "Motorin", 2.5)
            + _kosu("TP", "Motorin", 3.0), POP)
        duz = piyasa_olaylari(olaylar)
        self.assertEqual(duz, piyasa_olaylari(list(reversed(olaylar))))
        self.assertEqual([o.markalar for o in duz], [("Aytemiz", "Opet"), ("TP",)])

    def test_pencere_disindaki_marka_ayri_olaydir(self):
        degisimler = (_kosu("Opet", "Motorin", 3.10)
                      + _kosu("Aytemiz", "Motorin", 3.10, zaman=T0 + timedelta(hours=50)))
        self.assertEqual(len(piyasa_olaylari(marka_olaylari(degisimler, POP))), 2)

    def test_ayni_markanin_art_arda_iki_zammi_iki_olaydir(self):
        # 1–2 Ekim LPG: TotalEnergies +1,51 sonra +4,70; PO +1,45 sonra +4,75.
        degisimler = (_kosu("TotalEnergies", "LPG", 1.51, eski=33.0)
                      + _kosu("Petrol Ofisi", "LPG", 1.45, eski=33.0, zaman=T0 + timedelta(hours=10))
                      + _kosu("TotalEnergies", "LPG", 4.70, eski=34.5, zaman=T0 + timedelta(hours=24))
                      + _kosu("Petrol Ofisi", "LPG", 4.75, eski=34.5, zaman=T0 + timedelta(hours=32)))
        olaylar = piyasa_olaylari(marka_olaylari(degisimler, POP))
        self.assertEqual([o.markalar for o in olaylar], [("Petrol Ofisi", "TotalEnergies")] * 2)
        self.assertAlmostEqual(olaylar[0].fark, 1.48, delta=0.006)
        self.assertAlmostEqual(olaylar[1].fark, 4.725, delta=0.006)

    def test_ayni_markanin_benzer_iki_zammi_birlesmez(self):
        # Tutarlar benzer ve pencere içinde; ayrım yalnızca "aynı marka" kuralından gelir.
        degisimler = (_kosu("Opet", "Motorin", 1.00)
                      + _kosu("Opet", "Motorin", 1.10, eski=75.0, zaman=T0 + timedelta(hours=12)))
        olaylar = piyasa_olaylari(marka_olaylari(degisimler, POP))
        self.assertEqual([o.fark for o in olaylar], [1.00, 1.10])

    def test_tutari_farkli_olay_birlesmez(self):
        degisimler = (_kosu("Opet", "Motorin", 1.0)
                      + _kosu("Aytemiz", "Motorin", 3.0, zaman=T0 + timedelta(hours=2)))
        self.assertEqual(len(piyasa_olaylari(marka_olaylari(degisimler, POP))), 2)

    def test_zam_ve_indirim_ayri_olaylardir(self):
        degisimler = _kosu("Opet", "Motorin", 3.0) + _kosu("Aytemiz", "Motorin", -3.0)
        self.assertEqual(sorted(o.yon for o in piyasa_olaylari(marka_olaylari(degisimler, POP))),
                         ["indirim", "zam"])

    def test_tek_markanin_buyuk_sicramasi_supheli(self):
        # 11 Aralık: bozuk kaynak satırı, TotalEnergies LPG +%58,7.
        olay = piyasa_olaylari(marka_olaylari(_kosu("TotalEnergies", "LPG", 25.76, eski=43.88), POP))[0]
        self.assertFalse(olay.teyitli)
        self.assertTrue(olay.supheli)

    def test_iki_markanin_buyuk_degisimi_supheli_degil(self):
        # 2 Kasım: LPG +%23, iki markada birden (gerçek).
        degisimler = (_kosu("Petrol Ofisi", "LPG", 9.50, eski=41.3)
                      + _kosu("TotalEnergies", "LPG", 9.10, eski=39.0))
        olay = piyasa_olaylari(marka_olaylari(degisimler, POP))[0]
        self.assertTrue(olay.teyitli)
        self.assertFalse(olay.supheli)

    def test_tek_markanin_olagan_zammi_supheli_degil(self):
        olay = piyasa_olaylari(marka_olaylari(_kosu("Petrol Ofisi", "LPG", -4.20, eski=50.6), POP))[0]
        self.assertFalse(olay.teyitli)
        self.assertFalse(olay.supheli)


def _istasyon(i, marka, il, **ek):
    return {"id": i, "marka": marka, "il": il, "aktif": True, "visibility_status": "visible", **ek}


def _fiyat(istasyon_id, yakit, fiyat, durum="fresh", dogrulama="2026-12-20T09:25:00+00:00"):
    return {"istasyon_id": istasyon_id, "yakit_tipi": yakit, "fiyat": fiyat,
            "price_status": durum, "son_dogrulama": dogrulama}


class IlOzetiTest(unittest.TestCase):
    def setUp(self):
        self.istasyonlar = {s["id"]: s for s in [
            _istasyon("o1", "Opet", "ISTANBUL"), _istasyon("o2", "Opet", "ISTANBUL"),
            _istasyon("o3", "Opet", "ISTANBUL"),
            _istasyon("a1", "Aytemiz", "ISTANBUL"),
            _istasyon("p1", "Petrol Ofisi", "ANKARA"),
            _istasyon("pasif", "Opet", "ISTANBUL", aktif=False),
            _istasyon("gizli", "Opet", "ISTANBUL", visibility_status="hidden"),
        ]}

    def test_medyan_aralik_durum_ve_alfabetik_siralama(self):
        fiyatlar = [
            _fiyat("o1", "Motorin", 87.81), _fiyat("o2", "Motorin", 87.81, dogrulama="2026-12-20T09:25:00.734512+00:00"),
            _fiyat("o3", "Motorin", 87.95, durum="stale", dogrulama="2026-12-19T21:25:00+00:00"),
            _fiyat("a1", "Motorin", 87.79, durum="stale"),
            _fiyat("pasif", "Motorin", 10.0), _fiyat("gizli", "Motorin", 10.0),
            _fiyat("p1", "Motorin", 87.90, durum="unknown"),
        ]
        ozet = il_ozeti(fiyatlar, self.istasyonlar, [])
        self.assertEqual(list(ozet), ["ISTANBUL"])
        aytemiz, opet = ozet["ISTANBUL"]["Motorin"]
        self.assertEqual(aytemiz["marka"], "Aytemiz")
        self.assertEqual(aytemiz["durum"], "stale")
        self.assertNotIn("en_dusuk", aytemiz)
        self.assertEqual(opet["fiyat"], 87.81)
        self.assertEqual(opet["istasyon"], 3)
        self.assertEqual(opet["durum"], "fresh")
        self.assertEqual((opet["en_dusuk"], opet["en_yuksek"]), (87.81, 87.95))
        self.assertEqual(opet["son_dogrulama"], "2026-12-20T09:25:00Z")
        self.assertIsNone(opet["son_degisim"])

    def test_dogrulamasi_olmayan_satir_son_guncellemeyle_doldurulmaz(self):
        satir = {"istasyon_id": "o1", "yakit_tipi": "Motorin", "fiyat": 87.81, "price_status": "fresh",
                 "son_dogrulama": None, "son_guncelleme": "2020-01-01T00:00:00+00:00"}
        kayit = il_ozeti([satir], self.istasyonlar, [])["ISTANBUL"]["Motorin"][0]
        self.assertIsNone(kayit["son_dogrulama"])

    def test_populasyon_pasif_ve_gizli_istasyonu_saymaz(self):
        fiyatlar = [_fiyat(i, "Motorin", 87.8) for i in ("o1", "o2", "pasif", "gizli")]
        self.assertEqual(populasyon_hesapla(fiyatlar, self.istasyonlar), {("Opet", "Motorin"): 2})

    def test_son_degisim_ilin_en_son_olayindan(self):
        olaylar = marka_olaylari(
            _kosu("Opet", "Motorin", -5.49)
            + _kosu("Opet", "Motorin", 3.07, eski=68.5, zaman=T0 + timedelta(days=2),
                    il_farki={"ISTANBUL": 3.17}),
            POP)
        ozet = il_ozeti([_fiyat("o1", "Motorin", 87.81)], self.istasyonlar, olaylar)
        self.assertEqual(ozet["ISTANBUL"]["Motorin"][0]["son_degisim"],
                         {"fark": 3.17, "tarih": "2026-12-12T21:20:00Z"})


class HazirlikVeUcTanUcaTest(unittest.TestCase):
    def test_istasyonu_ya_da_eski_fiyati_olmayan_satir_atlanir(self):
        istasyonlar = {"s1": {"marka": "Opet", "il": "ISTANBUL"}}
        satirlar = [
            {"istasyon_id": "s1", "yakit_tipi": "LPG", "eski_fiyat": None, "yeni_fiyat": 46.8,
             "degisim_tarihi": "2026-12-03T10:05:00Z"},
            {"istasyon_id": "yok", "yakit_tipi": "LPG", "eski_fiyat": 51.0, "yeni_fiyat": 46.8,
             "degisim_tarihi": "2026-12-03T10:05:00Z"},
            {"istasyon_id": "s1", "yakit_tipi": "LPG", "eski_fiyat": "51.00", "yeni_fiyat": "46.80",
             "degisim_tarihi": "2026-12-03T10:05:00+00:00"},
        ]
        degisimler = degisimleri_hazirla(satirlar, istasyonlar)
        self.assertEqual(len(degisimler), 1)
        self.assertEqual((degisimler[0].eski, degisimler[0].yeni), (51.0, 46.8))

    def test_populasyon_yalnizca_gosterilen_fiyatlari_sayar(self):
        istasyonlar = {"s1": {"marka": "Opet"}, "s2": {"marka": "Opet"}}
        fiyatlar = [_fiyat("s1", "LPG", 46.8), _fiyat("s2", "LPG", 46.8, durum="unknown"),
                    _fiyat("s1", "Motorin", 87.8, durum="stale")]
        self.assertEqual(populasyon_hesapla(fiyatlar, istasyonlar),
                         {("Opet", "LPG"): 1, ("Opet", "Motorin"): 1})

    def test_supheli_olay_akista_isaretlenir_il_ozetine_sizmaz(self):
        # 11 Aralık: tek markalı +%58,7 LPG. Akışta görünür ama şüpheli; il özetinde
        # "son değişim" olarak gösterilmez.
        istasyon_satirlari = [_istasyon(f"t{i}", "TotalEnergies", "ISTANBUL") for i in range(30)]
        fiyatlar = [_fiyat(f"t{i}", "LPG", 69.64) for i in range(30)]
        gecmis = [{"istasyon_id": f"t{i}", "yakit_tipi": "LPG", "eski_fiyat": 43.88, "yeni_fiyat": 69.64,
                   "degisim_tarihi": (T0 + timedelta(seconds=i)).isoformat()} for i in range(30)]
        ozet = ozet_olustur(gecmis, fiyatlar, istasyon_satirlari, T0 + timedelta(hours=1))
        self.assertEqual([(o["supheli"], o["teyitli"]) for o in ozet["zam_akisi"]], [(True, False)])
        self.assertIsNone(ozet["iller"]["ISTANBUL"]["LPG"][0]["son_degisim"])

    def test_ozet_json_olarak_yazilabilir_ve_zam_akisi_yeniden_eskiye(self):
        istasyon_satirlari = [_istasyon(f"o{i}", "Opet", ILLER[i % 4]) for i in range(30)]
        fiyatlar = [_fiyat(f"o{i}", "Motorin", 87.81) for i in range(30)]
        gecmis = []
        for gun, fark in ((0, -5.49), (3, 3.07)):
            for i in range(30):
                gecmis.append({"istasyon_id": f"o{i}", "yakit_tipi": "Motorin", "eski_fiyat": 80.0,
                               "yeni_fiyat": round(80.0 + fark, 2),
                               "degisim_tarihi": (T0 + timedelta(days=gun, seconds=i)).isoformat()})
        ozet = ozet_olustur(gecmis, fiyatlar, istasyon_satirlari, T0 + timedelta(days=4))
        json.dumps(ozet, ensure_ascii=False)
        self.assertEqual([(o["yon"], o["fark"]) for o in ozet["zam_akisi"]], [("zam", 3.07), ("indirim", -5.49)])
        self.assertEqual(ozet["zam_akisi"][0]["markalar"], {"Opet": 3.07})
        self.assertEqual(set(ozet["iller"]), set(ILLER))


class _SahteSorgu:
    def __init__(self, satirlar, cagrilar):
        self.satirlar, self.cagrilar = satirlar, cagrilar

    def select(self, kolonlar):
        self.cagrilar.append(("select", kolonlar)); return self

    def gte(self, kolon, deger):
        self.cagrilar.append(("gte", kolon, deger)); return self

    def order(self, kolon):
        self.cagrilar.append(("order", kolon)); return self

    def range(self, bas, son):
        self.cagrilar.append(("range", bas, son)); self.aralik = (bas, son); return self

    def execute(self):
        bas, son = self.aralik
        return type("Yanit", (), {"data": self.satirlar[bas:son + 1]})()


class _SahteIstemci:
    def __init__(self, satirlar):
        self.satirlar, self.cagrilar = satirlar, []

    def table(self, ad):
        self.cagrilar.append(("table", ad)); return _SahteSorgu(self.satirlar, self.cagrilar)


class OkumaTest(unittest.TestCase):
    def test_sayfalama_id_sirasiyla_butun_satirlari_bir_kez_okur(self):
        istemci = _SahteIstemci([{"id": i} for i in range(5)])
        satirlar = _hepsini_oku(istemci, "fiyat_gecmisi", "id", gte=("degisim_tarihi", "x"), sayfa=2)
        self.assertEqual([s["id"] for s in satirlar], [0, 1, 2, 3, 4])
        self.assertEqual([c for c in istemci.cagrilar if c[0] == "range"],
                         [("range", 0, 1), ("range", 2, 3), ("range", 4, 5)])
        self.assertTrue(all(c == ("order", "id") for c in istemci.cagrilar if c[0] == "order"))
        self.assertIn(("gte", "degisim_tarihi", "x"), istemci.cagrilar)

    def test_tam_dolu_son_sayfadan_sonra_bos_sayfayla_durur(self):
        istemci = _SahteIstemci([{"id": i} for i in range(4)])
        self.assertEqual(len(_hepsini_oku(istemci, "fiyatlar", "id", sayfa=2)), 4)
        self.assertEqual(sum(1 for c in istemci.cagrilar if c[0] == "range"), 3)

    def test_gun_en_az_bir_olmali(self):
        with self.assertRaises(SystemExit):
            main(["--gun", "0", "--cikti", "x.json"])


if __name__ == "__main__":
    unittest.main()
