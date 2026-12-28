import contextlib
import io
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from zam_beklentisi import ONERILEN_MIN_GUN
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
        self.assertEqual(ozet_olustur([], [], [], T0),
                         {"olusturma": "2026-12-10T21:20:00Z", "zam_akisi": [], "beklentiler": [], "haberler": [],
                          "iller": {}})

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

    def test_ayni_kaynaktan_iki_marka_teyit_sayilmaz(self):
        # Shell ve Opet EPDK'dan okunur: servisteki tek hata ikisini birden kaydırır.
        ikisi = _kosu("Shell", "Motorin", 3.0) + _kosu("Opet", "Motorin", 3.0)
        self.assertFalse(piyasa_olaylari(marka_olaylari(ikisi, POP))[0].teyitli)
        ucu = ikisi + _kosu("Aytemiz", "Motorin", 3.0)
        self.assertTrue(piyasa_olaylari(marka_olaylari(ucu, POP))[0].teyitli)

    def test_ayni_kaynagin_buyuk_sicramasi_iki_markada_da_supheli(self):
        ikisi = _kosu("Shell", "LPG", 25.0, eski=44.0) + _kosu("Opet", "LPG", 25.0, eski=44.0)
        self.assertEqual(piyasa_olaylari(marka_olaylari(ikisi, POP))[0].supheli_neden, "oran")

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
            _fiyat("o1", "Motorin", 87.81),
            _fiyat("o2", "Motorin", 87.81, dogrulama="2026-12-20T09:25:00.734512+00:00"),
            _fiyat("o3", "Motorin", 87.95, dogrulama="2026-12-19T21:25:00+00:00"),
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

    def test_taze_satir_varsa_bayat_satirlar_fiyati_geri_cekmez(self):
        # Zamdan hemen sonra: iki istasyon yeni fiyatla taze, üçü eski fiyatla bayat.
        fiyatlar = [_fiyat("o1", "Motorin", 88.0), _fiyat("o2", "Motorin", 88.0),
                    _fiyat("o3", "Motorin", 85.0, durum="stale"),
                    _fiyat("o4", "Motorin", 85.0, durum="stale"), _fiyat("a1", "Motorin", 85.0, durum="stale")]
        self.istasyonlar["o4"] = _istasyon("o4", "Opet", "ISTANBUL")
        opet = il_ozeti(fiyatlar, self.istasyonlar, [])["ISTANBUL"]["Motorin"][1]
        self.assertEqual((opet["marka"], opet["fiyat"], opet["istasyon"], opet["durum"]), ("Opet", 88.0, 2, "fresh"))
        self.assertNotIn("en_dusuk", opet)

    def test_cift_sayida_satirda_fiyat_gercek_bir_istasyonun_fiyatidir(self):
        # İstanbul Avrupa ve Anadolu: iki küme, ortası hiçbir istasyonun fiyatı değil.
        fiyatlar = [_fiyat("o1", "Motorin", 85.78), _fiyat("o2", "Motorin", 85.91)]
        self.assertEqual(il_ozeti(fiyatlar, self.istasyonlar, [])["ISTANBUL"]["Motorin"][0]["fiyat"], 85.78)

    def test_dogrulamasi_olmayan_satir_son_guncellemeyle_doldurulmaz(self):
        satir = {"istasyon_id": "o1", "yakit_tipi": "Motorin", "fiyat": 87.81, "price_status": "fresh",
                 "son_dogrulama": None, "son_guncelleme": "2020-01-01T00:00:00+00:00"}
        kayit = il_ozeti([satir], self.istasyonlar, [])["ISTANBUL"]["Motorin"][0]
        self.assertIsNone(kayit["son_dogrulama"])

    def test_populasyon_pasif_ve_gizli_istasyonu_saymaz(self):
        fiyatlar = [_fiyat(i, "Motorin", 87.8) for i in ("o1", "o2", "pasif", "gizli")]
        self.assertEqual(populasyon_hesapla(fiyatlar, self.istasyonlar), {("Opet", "Motorin"): 2})

    def test_uygulamanin_gosterdigi_her_satir_sayilir(self):
        """`low_priority` istasyon ve durumu boş fiyat da uygulamada görünür."""
        self.istasyonlar["o2"]["visibility_status"] = "low_priority"
        fiyatlar = [_fiyat("o1", "Motorin", 87.8, durum=None), _fiyat("o2", "Motorin", 87.8)]
        self.assertEqual(populasyon_hesapla(fiyatlar, self.istasyonlar), {("Opet", "Motorin"): 2})
        self.assertEqual(il_ozeti(fiyatlar, self.istasyonlar, [])["ISTANBUL"]["Motorin"][0]["istasyon"], 2)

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

    def test_populasyon_fiyat_durumuna_bakmaz(self):
        # Bugün bilinmeyen durumdaki satır geçmişteki olay anında fiyat gösteriyordu.
        istasyonlar = {"s1": {"marka": "Opet"}, "s2": {"marka": "Opet"}}
        fiyatlar = [_fiyat("s1", "LPG", 46.8), _fiyat("s2", "LPG", 46.8, durum="unknown"),
                    _fiyat("s1", "Motorin", 87.8, durum="stale")]
        self.assertEqual(populasyon_hesapla(fiyatlar, istasyonlar),
                         {("Opet", "LPG"): 2, ("Opet", "Motorin"): 1})

    def test_supheli_olay_akista_isaretlenir_il_ozetine_sizmaz(self):
        # 11 Aralık: tek markalı +%58,7 LPG. Akışta görünür ama şüpheli; il özetinde
        # "son değişim" olarak gösterilmez.
        istasyon_satirlari = [_istasyon(f"t{i}", "TotalEnergies", "ISTANBUL") for i in range(30)]
        fiyatlar = [_fiyat(f"t{i}", "LPG", 69.64) for i in range(30)]
        gecmis = [{"istasyon_id": f"t{i}", "yakit_tipi": "LPG", "eski_fiyat": 43.88, "yeni_fiyat": 69.64,
                   "degisim_tarihi": (T0 + timedelta(seconds=i)).isoformat()} for i in range(30)]
        ozet = ozet_olustur(gecmis, fiyatlar, istasyon_satirlari, T0 + timedelta(hours=1))
        self.assertEqual([(o["supheli"], o["supheli_neden"], o["teyitli"]) for o in ozet["zam_akisi"]],
                         [(True, "oran", False)])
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


def _marka(marka, yakit, bugun, degisimler=(), n=30, il="ANKARA", durum="fresh"):
    """Bir markanın n istasyonu: bugünkü fiyat ve (zaman, eski, yeni) değişimleri."""
    kimlik = [f"{marka}-{yakit}-{i}" for i in range(n)]
    return (
        [_istasyon(k, marka, il) for k in kimlik],
        [_fiyat(k, yakit, bugun, durum=durum) for k in kimlik],
        [{"istasyon_id": k, "yakit_tipi": yakit, "eski_fiyat": eski, "yeni_fiyat": yeni,
          "degisim_tarihi": (zaman + timedelta(seconds=i)).isoformat()}
         for zaman, eski, yeni in degisimler for i, k in enumerate(kimlik)],
    )


def _ozet(*parcalar, haberler=()):
    istasyonlar, fiyatlar, gecmis = [], [], []
    for ist, fiy, gec in parcalar:
        istasyonlar += ist
        fiyatlar += fiy
        gecmis += gec
    return ozet_olustur(gecmis, fiyatlar, istasyonlar, T0 + timedelta(days=3), haberler)


def _akis(ozet):
    return {tuple(o["markalar"]): (o["yon"], o["supheli_neden"], o["teyitli"]) for o in ozet["zam_akisi"]}


class DuzeltmeTest(unittest.TestCase):
    def test_bozuk_fiyatin_piyasaya_donmesi_duzeltmedir(self):
        # TotalEnergies LPG 69,64'te kaldı, PO LPG 47. Toparlanınca 49,0'a inerse
        # oran %-29,6'dır ve "oran" kuralına takılmaz; olay bir düzeltmedir.
        ozet = _ozet(_marka("Petrol Ofisi", "LPG", 47.0),
                     _marka("TotalEnergies", "LPG", 49.0, [(T0, 69.64, 49.0)]))
        self.assertEqual(_akis(ozet), {("TotalEnergies",): ("indirim", "duzeltme", False)})
        total = [k for k in ozet["iller"]["ANKARA"]["LPG"] if k["marka"] == "TotalEnergies"][0]
        self.assertIsNone(total["son_degisim"])

    def test_aylarca_bayat_kalan_fiyatin_gelmesi_duzeltmedir(self):
        # Shell: Eylül fiyatı 78,5; bugün piyasa 76.
        ozet = _ozet(_marka("Opet", "Kursunsuz 95", 76.0), _marka("Aytemiz", "Kursunsuz 95", 76.0),
                     _marka("Shell", "Kursunsuz 95", 76.0, [(T0, 78.5, 76.0)]))
        self.assertEqual(_akis(ozet), {("Shell",): ("indirim", "duzeltme", False)})

    def test_seviyeye_gosterilmeyen_bayat_satirlar_girmez(self):
        # TotalEnergies'in bilinmeyen durumdaki 90 benzin satırı eski 78,5'te kalmış;
        # seviyeye girselerdi medyanı 78,5'e çeker, Shell'in düzelmesi gizlenirdi.
        ozet = _ozet(_marka("Opet", "Kursunsuz 95", 76.0), _marka("Aytemiz", "Kursunsuz 95", 76.0),
                     _marka("TotalEnergies", "Kursunsuz 95", 78.5, n=90, durum="unknown"),
                     _marka("Shell", "Kursunsuz 95", 76.0, [(T0, 78.5, 76.0)]))
        self.assertEqual(_akis(ozet), {("Shell",): ("indirim", "duzeltme", False)})

    def test_piyasaya_yakin_markanin_piyasaya_inmesi_gercek_indirimdir(self):
        # Opet piyasanın 0,60 TL üstündeydi; 0,60 TL indirim müşteri için gerçek bir değişim.
        ozet = _ozet(_marka("Opet", "Kursunsuz 95", 76.0, [(T0, 76.6, 76.0)]),
                     _marka("Aytemiz", "Kursunsuz 95", 76.0))
        self.assertEqual(_akis(ozet), {("Opet",): ("indirim", None, False)})

    def test_tek_markanin_gercek_indirimi_supheli_degil(self):
        ozet = _ozet(_marka("Opet", "Kursunsuz 95", 75.0, [(T0, 76.0, 75.0)]),
                     _marka("Aytemiz", "Kursunsuz 95", 76.0))
        self.assertEqual(_akis(ozet), {("Opet",): ("indirim", None, False)})

    def test_zammi_ilk_uygulayan_marka_supheli_degil(self):
        # Diğer markalar henüz uygulamadı: onların fiyatı Opet'in eski fiyatına eşit.
        ozet = _ozet(_marka("Opet", "Kursunsuz 95", 76.1, [(T0, 74.0, 76.1)]),
                     _marka("Aytemiz", "Kursunsuz 95", 74.0))
        self.assertEqual(_akis(ozet), {("Opet",): ("zam", None, False)})

    def test_butun_markalarin_zammi_supheli_degil(self):
        ozet = _ozet(_marka("Opet", "Kursunsuz 95", 76.1, [(T0, 74.0, 76.1)]),
                     _marka("Aytemiz", "Kursunsuz 95", 76.1, [(T0 + timedelta(hours=7), 74.0, 76.1)]))
        self.assertEqual(_akis(ozet), {("Aytemiz", "Opet"): ("zam", None, True)})

    def test_seviye_olay_anindaki_fiyattan_olculur(self):
        # Aytemiz olay anında 76'daydı, ertesi gün 78'e çıktı. Seviye bugünkü 78
        # olsaydı Opet'in 80 → 76 inişi düzeltme sayılmazdı. Önceki günkü küçük
        # değişim, Aytemiz istasyonlarının olay anında var olduğunu gösterir.
        ozet = _ozet(_marka("Opet", "Kursunsuz 95", 76.0, [(T0, 80.0, 76.0)]),
                     _marka("Aytemiz", "Kursunsuz 95", 78.0, [(T0 - timedelta(days=1), 75.8, 76.0),
                                                             (T0 + timedelta(days=1), 76.0, 78.0)]))
        self.assertEqual(_akis(ozet), {("Opet",): ("indirim", "duzeltme", False),
                                       ("Aytemiz",): ("zam", None, False)})

    def test_beklentiler_duzeltme_isaretli_piyasa_olaylariyla_belirlenir(self):
        """Bozuk fiyatın piyasaya dönmesi (düzeltme) LPG indirim beklentisini
        gerçekleştirmez; aynı koşudaki teyitli motorin zammı gerçekleştirir."""
        haberler = [{"baslik": f"{baslik} | {kaynak}", "kaynak": kaynak, "tarih": (T0 - timedelta(hours=saat)).isoformat()}
                    for baslik in ("LPG'ye indirim bekleniyor", "Motorine zam bekleniyor")
                    for kaynak, saat in (("Sabah", 6), ("Ekonomim", 5))]
        ozet = _ozet(_marka("Petrol Ofisi", "LPG", 47.0),
                     _marka("TotalEnergies", "LPG", 49.0, [(T0, 69.64, 49.0)]),
                     _marka("Opet", "Motorin", 89.0, [(T0, 87.0, 89.0)]),
                     _marka("Aytemiz", "Motorin", 89.0, [(T0 + timedelta(hours=1), 87.0, 89.0)]),
                     haberler=haberler)
        self.assertEqual(_akis(ozet)[("TotalEnergies",)], ("indirim", "duzeltme", False))
        self.assertEqual({(x["yakit"], x["yon"]): (x["durum"], x["gerceklesen_fark"]) for x in ozet["beklentiler"]},
                         {("LPG", "indirim"): ("yansimadi", None), ("Motorin", "zam"): ("gerceklesti", 2.0)})

    def test_ayni_kaynagin_birlikte_duzelmesi_zam_degildir(self):
        # EPDK zammı geç yansıttı: piyasa 76'dayken Shell ve Opet birlikte yetişti.
        ozet = _ozet(_marka("Aytemiz", "Kursunsuz 95", 76.0),
                     _marka("Shell", "Kursunsuz 95", 76.0, [(T0, 73.7, 76.0)]),
                     _marka("Opet", "Kursunsuz 95", 76.1, [(T0, 73.8, 76.1)]))
        self.assertEqual(_akis(ozet), {("Opet", "Shell"): ("zam", "duzeltme", False)})

    def test_teyitli_olaya_duzeltme_kurali_uygulanmaz(self):
        # İki bağımsız kaynağın birlikte değişmesi teyittir. Geri hesaplanan
        # seviyenin hatası teyitli gerçek bir zammı gizlememeli.
        ozet = _ozet(_marka("Petrol Ofisi", "LPG", 47.0),
                     _marka("TotalEnergies", "LPG", 47.2, [(T0, 52.0, 47.2)]),
                     _marka("Shell", "LPG", 47.0, [(T0 + timedelta(hours=1), 51.5, 47.0)]))
        self.assertEqual(_akis(ozet), {("Shell", "TotalEnergies"): ("indirim", None, True)})

    def test_olay_aninda_var_olmayan_istasyon_seviyeye_girmez(self):
        # 1 Aralık'ta eklenen TP istasyonları gibi: ilk kayıtlı değişimleri olaydan
        # sonra, olay anındaki fiyatları bilinmez. Girselerdi seviyeyi 78,5'e çeker
        # ve Shell'in düzelmesini gizlerdi.
        ozet = _ozet(_marka("Opet", "Kursunsuz 95", 76.0),
                     _marka("Türkiye Petrolleri", "Kursunsuz 95", 78.6, [(T0 + timedelta(days=1), 78.5, 78.6)], n=90),
                     _marka("Shell", "Kursunsuz 95", 76.0, [(T0, 78.5, 76.0)]))
        self.assertEqual(_akis(ozet), {("Shell",): ("indirim", "duzeltme", False)})

    def test_az_satirdan_seviye_olculmez(self):
        # Pencere olaydan kısa süre önce başladı: Aytemiz satırlarının ilk kaydı
        # olaydan sonra, seviyeye girmezler. Geriye kalan üç TotalEnergies
        # satırının bugünkü 76,1'i seviye sayılsaydı Opet'in gerçek zammı
        # "duzeltme" olarak işaretlenirdi.
        ozet = _ozet(_marka("Opet", "Kursunsuz 95", 76.1, [(T0, 74.0, 76.1)]),
                     _marka("Aytemiz", "Kursunsuz 95", 74.1, [(T0 + timedelta(days=1), 74.0, 74.1)]),
                     _marka("TotalEnergies", "Kursunsuz 95", 76.1, n=3))
        self.assertEqual(_akis(ozet), {("Opet",): ("zam", None, False)})

    def test_tek_kaynakli_yakitta_seviye_yoktur(self):
        # Bugün LPG'yi yalnızca PO veriyor: kıyaslanacak marka yok, olay olduğu gibi kalır.
        ozet = _ozet(_marka("Petrol Ofisi", "LPG", 44.0, [(T0, 47.0, 44.0)]),
                     _marka("TotalEnergies", "LPG", 69.64))
        self.assertEqual(_akis(ozet), {("Petrol Ofisi",): ("indirim", None, False)})


class _SahteSorgu:
    def __init__(self, istemci, satirlar):
        self.istemci = istemci
        self.satirlar = satirlar
        self.alt_sinir = None
        self.sinir = None

    def _kaydet(self, *cagri):
        self.istemci.cagrilar.append(cagri)
        return self

    def select(self, kolonlar):
        self.kolonlar = kolonlar.split(",")
        return self._kaydet("select", kolonlar)

    def gte(self, kolon, deger):
        return self._kaydet("gte", kolon, deger)

    def order(self, kolon):
        return self._kaydet("order", kolon)

    def gt(self, kolon, deger):
        self.alt_sinir = deger
        return self._kaydet("gt", kolon, deger)

    def limit(self, adet):
        self.sinir = min(adet, self.istemci.sunucu_siniri)
        return self._kaydet("limit", adet)

    def execute(self):
        uygun = sorted((s for s in self.satirlar if self.alt_sinir is None or s["id"] > self.alt_sinir),
                       key=lambda s: s["id"])
        # Canlıdaki gibi yalnız istenen kolonlar döner: sorgudan düşen kolon testte de eksik kalır.
        veri = [{k: s[k] for k in self.kolonlar if k in s} for s in uygun[:self.sinir]]
        self.istemci.sayfa_sonrasi()
        return SimpleNamespace(data=veri)


class _SahteIstemci:
    """Tablo adı → satırlar. `sunucu_siniri`: PostgREST'in max-rows ayarı."""

    def __init__(self, tablolar, sunucu_siniri=1000, sayfa_sonrasi=lambda: None):
        self.tablolar = tablolar
        self.sunucu_siniri = sunucu_siniri
        self.sayfa_sonrasi = sayfa_sonrasi
        self.cagrilar = []

    def table(self, ad):
        self.cagrilar.append(("table", ad))
        return _SahteSorgu(self, self.tablolar.get(ad, []))


class OkumaTest(unittest.TestCase):
    def test_sayfalar_son_idden_devam_eder_ve_bos_sayfada_durur(self):
        istemci = _SahteIstemci({"fiyat_gecmisi": [{"id": i} for i in range(5)]})
        satirlar = _hepsini_oku(istemci, "fiyat_gecmisi", "id", gte=("degisim_tarihi", "x"), sayfa=2)
        self.assertEqual([s["id"] for s in satirlar], [0, 1, 2, 3, 4])
        # Her sorgu süzgeci ve sırayı taşır; ilk sayfadan sonrakiler bir önceki sayfanın son id'sinden devam eder.
        sorgular = sum(1 for c in istemci.cagrilar if c[0] == "select")
        self.assertEqual(sum(1 for c in istemci.cagrilar if c == ("gte", "degisim_tarihi", "x")), sorgular)
        self.assertEqual(sum(1 for c in istemci.cagrilar if c == ("order", "id")), sorgular)
        self.assertEqual({c[2] for c in istemci.cagrilar if c[0] == "gt"} - {1, 3, 4}, set())

    def test_id_secilmese_de_eklenir(self):
        istemci = _SahteIstemci({"fiyatlar": [{"id": 1}]})
        _hepsini_oku(istemci, "fiyatlar", "istasyon_id,fiyat")
        self.assertIn(("select", "id,istasyon_id,fiyat"), istemci.cagrilar)

    def test_okuma_sirasinda_eklenen_satir_tekrar_uretmez(self):
        satirlar = [{"id": i} for i in range(10, 15)]
        eklendi = []

        def ekle():
            if not eklendi:
                eklendi.append(True)
                satirlar.append({"id": 0})  # ilk sayfadan sonra, okunanlardan küçük bir id

        istemci = _SahteIstemci({"fiyatlar": satirlar}, sayfa_sonrasi=ekle)
        okunan = [s["id"] for s in _hepsini_oku(istemci, "fiyatlar", "id", sayfa=2)]
        self.assertEqual(okunan, [10, 11, 12, 13, 14])

    def test_sunucu_siniri_sayfadan_kucukse_tablo_yarida_kesilmez(self):
        istemci = _SahteIstemci({"fiyatlar": [{"id": i} for i in range(5)]}, sunucu_siniri=2)
        self.assertEqual(len(_hepsini_oku(istemci, "fiyatlar", "id", sayfa=3)), 5)


class MainTest(unittest.TestCase):
    def setUp(self):
        self.klasor = tempfile.TemporaryDirectory()
        self.addCleanup(self.klasor.cleanup)
        self.cikti = os.path.join(self.klasor.name, "ozet.json")

    def _calistir(self, tablolar):
        with contextlib.redirect_stdout(io.StringIO()) as cikti:
            sonuc = main(["--gun", "1", "--cikti", self.cikti], istemci=_SahteIstemci(tablolar))
        return sonuc, cikti.getvalue()

    def test_bos_okuma_ozet_yazmaz(self):
        sonuc, metin = self._calistir({"istasyonlar": [{"id": "o1", "marka": "Opet", "il": "ANKARA"}]})
        self.assertEqual(sonuc, 1)
        self.assertIn("[FAIL]", metin)
        self.assertFalse(os.path.exists(self.cikti))

    def test_ozet_dosyaya_yazilir_ve_gecici_dosya_kalmaz(self):
        sonuc, metin = self._calistir({
            "istasyonlar": [{"id": "o1", "marka": "Opet", "il": "ANKARA", "aktif": True,
                             "visibility_status": "visible"}],
            "fiyatlar": [{"id": 1, **_fiyat("o1", "Motorin", 87.8)}],
        })
        self.assertEqual(sonuc, 0)
        self.assertIn("[WARN]", metin)
        with open(self.cikti, encoding="utf-8") as dosya:
            self.assertEqual(json.load(dosya)["iller"]["ANKARA"]["Motorin"][0]["fiyat"], 87.8)
        self.assertEqual(os.listdir(self.klasor.name), ["ozet.json"])

    def test_haberler_ayni_pencereyle_okunur_ve_beklentilere_girer(self):
        simdi = datetime.now(timezone.utc)
        # Benzin haberleri pencerenin ilk saatinde: küme pencere dışında başlamış
        # olabilir, akışa girmez.
        haberler = [(baslik, kaynak, tarih) for kaynak in "AB" for baslik, tarih in (
            ("Motorine zam bekleniyor", simdi - timedelta(hours=2)),
            ("Benzine zam bekleniyor", simdi - timedelta(days=5) + timedelta(hours=1)))]
        istasyon = {"id": "o1", "marka": "Opet", "il": "ANKARA", "aktif": True, "visibility_status": "visible"}
        istemci = _SahteIstemci({
            "istasyonlar": [istasyon],
            "fiyatlar": [{"id": 1, **_fiyat("o1", "Motorin", 87.8)}],
            "haberler": [{"id": i, "baslik": f"{baslik} | {kaynak}", "kaynak": kaynak, "tarih": tarih.isoformat()}
                         for i, (baslik, kaynak, tarih) in enumerate(haberler)],
        })
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--gun", "5", "--cikti", self.cikti], istemci=istemci), 0)
        with open(self.cikti, encoding="utf-8") as dosya:
            beklentiler = json.load(dosya)["beklentiler"]
        self.assertEqual([(x["yakit"], x["yon"], x["durum"]) for x in beklentiler], [("Motorin", "zam", "beklenen")])
        # Haber sorguları da fiyat geçmişiyle aynı başlangıç anından süzülür.
        tablo_sirasi = [c[1] for c in istemci.cagrilar if c[0] == "table"]
        haber_sorgusu = tablo_sirasi.count("haberler")
        filtreler = [c for c in istemci.cagrilar if c[0] == "gte"]
        self.assertGreaterEqual(haber_sorgusu, 1)
        self.assertEqual({c[1] for c in filtreler}, {"degisim_tarihi", "tarih"})
        self.assertEqual(len({c[2] for c in filtreler}), 1)

    def test_kisa_pencerede_beklenti_uyarisi(self):
        # Ölçüm (Fullet-plan/kapi/B8/b8b_gun_taramasi_cikti.txt): 10 günden kısa
        # pencerede önceden görünen olay azalıyor, 5 günde "yansımadı" hiç görünmüyor.
        self.assertEqual(ONERILEN_MIN_GUN, 10)
        for gun, uyari in ((ONERILEN_MIN_GUN - 1, True), (ONERILEN_MIN_GUN, False)):
            with self.subTest(gun=gun), contextlib.redirect_stdout(io.StringIO()) as cikti:
                main(["--gun", str(gun), "--cikti", self.cikti], istemci=_SahteIstemci({}))
            self.assertEqual(f"beklenti akışı {ONERILEN_MIN_GUN} günden kısa" in cikti.getvalue(), uyari)

    def test_gun_en_az_bir_olmali(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(["--gun", "0", "--cikti", self.cikti], istemci=_SahteIstemci({}))


if __name__ == "__main__":
    unittest.main()
