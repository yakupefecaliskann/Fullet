import unittest
from datetime import datetime, timedelta, timezone

import zam_beklentisi as b
from zam_beklentisi import Iddia, basligi_coz
from zam_tespiti import PiyasaOlayi

T0 = datetime(2026, 12, 10, 6, 0, tzinfo=timezone.utc)


def _haber(baslik, kaynak, saat=0.0):
    return {"baslik": baslik, "kaynak": kaynak, "tarih": (T0 + timedelta(hours=saat)).isoformat()}


def _olay(yakit="Kursunsuz 95", yon="zam", saat=24.0, fark=2.1, supheli_neden=None):
    zaman = T0 + timedelta(hours=saat)
    return PiyasaOlayi(yakit, yon, fark, zaman, {"Opet": fark, "Petrol Ofisi": fark},
                       {"Opet": zaman, "Petrol Ofisi": zaman}, supheli_neden)


class BaslikCozmeTest(unittest.TestCase):
    def test_acik_beklenti_ve_tutar(self):
        self.assertEqual(basligi_coz("YAKIT FİYATLARI SON DAKİKA: Benzine 2,10 TL zam kesinleşti! Mazota zam gelecek mi?"),
                         [Iddia("Kursunsuz 95", "zam", 2.1)])

    def test_soru_olumsuz_ve_gerceklesmis_cumle_sayilmaz(self):
        for baslik in ("Benzine zam gelecek mi?",
                       "Motorine beklenen zam iptal edildi",
                       "Benzine zam geldi, yeni fiyatlar uygulandı",
                       "Benzine beklenen zam geldi",
                       "Benzinde yeni fiyatlar bekleniyor",
                       "Benzin ve motorine zam ya da indirim var mı? 8 Ekim"):
            with self.subTest(baslik=baslik):
                self.assertEqual(basligi_coz(baslik), [])

    def test_ayni_cumlede_iki_yon_ya_da_yakitsiz_cumle_sayilmaz(self):
        self.assertEqual(basligi_coz("Benzine zam, motorine indirim bekleniyor"), [])
        self.assertEqual(basligi_coz("Akaryakıta zam bekleniyor"), [])

    def test_ayni_yakita_iki_yon_iddia_edilirse_yakit_atlanir(self):
        self.assertEqual(basligi_coz("Motorine zam bekleniyor. Benzine ve motorine indirim geliyor!"),
                         [Iddia("Kursunsuz 95", "indirim", None)])

    def test_yakit_esanlamlilari_ve_buyuk_harf(self):
        self.assertEqual(basligi_coz("BENZİN VE MAZOTA ZAM YOLDA! Otogaza indirim bekleniyor"),
                         [Iddia("Kursunsuz 95", "zam", None), Iddia("LPG", "indirim", None),
                          Iddia("Motorin", "zam", None)])

    def test_zaman_kelimesi_zam_sayilmaz(self):
        self.assertEqual(basligi_coz("Motorine indirim ne zaman gelecek, tarih verildi"),
                         [Iddia("Motorin", "indirim", None)])

    def test_tutar_bicimleri_ve_araligi(self):
        self.assertEqual(basligi_coz("Benzine 2 lira 10 kuruş zam geliyor! 50 litrelik deponun maliyeti 105 lira artacak"),
                         [Iddia("Kursunsuz 95", "zam", 2.1)])
        self.assertEqual(basligi_coz("Motorine 2.5 TL indirim bekleniyor")[0].tutar, 2.5)
        self.assertEqual(basligi_coz("Motorine 75 kuruş zam bekleniyor")[0].tutar, 0.75)
        # Fiyat düzeyi tutar değildir.
        self.assertIsNone(basligi_coz("Benzine zam geliyor, litresi 90 lirayı aşacak")[0].tutar)
        self.assertIsNone(basligi_coz("Benzine 20 TL zam bekleniyor")[0].tutar)

    def test_ayni_iddianin_tutari_sonraki_tutarsiz_cumleyle_silinmez(self):
        self.assertEqual(basligi_coz("Benzine 2,10 TL zam geliyor! Benzine zam bekleniyor"),
                         [Iddia("Kursunsuz 95", "zam", 2.1)])


class BeklentilerTest(unittest.TestCase):
    def test_iki_bagimsiz_kaynak_gerekir(self):
        tek = [_haber("Benzine zam bekleniyor", "Habertürk"), _haber("Benzine zam geliyor", "HABERTÜRK ", 3)]
        self.assertEqual(b.beklentiler(tek), [])
        iki = tek + [_haber("Benzine zam yolda", "Ekonomim", 5)]
        [beklenti] = b.beklentiler(iki)
        self.assertEqual((beklenti.yakit, beklenti.yon, beklenti.kaynaklar), ("Kursunsuz 95", "zam", ("ekonomim", "habertürk")))
        self.assertEqual((beklenti.ilk_haber, beklenti.son_haber), (T0, T0 + timedelta(hours=5)))

    def test_iki_gunluk_haber_dalgasi_tek_beklentidir(self):
        """Aynı dalga 2-3 gün sürer (14-15 Aralık motorin indirimi); 48 saat arayla gelen iki kaynak tek beklentidir."""
        dalga = [_haber("Motorine indirim bekleniyor", "A"), _haber("Motorine indirim yolda", "B", 48)]
        [beklenti] = b.beklentiler(dalga)
        self.assertEqual(len(beklenti.kaynaklar), 2)

    def test_kume_araligi(self):
        ara = b.KUME_ARALIGI / timedelta(hours=1)
        zincir = [_haber("Benzine zam bekleniyor", "A"), _haber("Benzine zam bekleniyor", "B", ara)]
        self.assertEqual(len(b.beklentiler(zincir)), 1)
        kopuk = [_haber("Benzine zam bekleniyor", "A"), _haber("Benzine zam bekleniyor", "B", ara + 0.1)]
        self.assertEqual(b.beklentiler(kopuk), [])

    def test_karsi_kaynak_kurali_ve_payi(self):
        # Zam haberleri 0, 1 ve 2. saatte; iki kaynaklı kümenin son haberi 1. saatte.
        zam = [_haber("Motorine zam bekleniyor", k, i) for i, k in enumerate("ABC")]
        pay = b.CELISKI_PAYI / timedelta(hours=1)
        sinirda = _haber("Motorine indirim bekleniyor", "D", 1 + pay)
        [beklenti] = [x for x in b.beklentiler(zam + [sinirda]) if x.yon == "zam"]
        self.assertEqual(beklenti.karsi_kaynaklar, ("d",))
        # Üç kaynak bir karşı kaynağa yeter; iki kaynak yetmez (sınır dahil).
        self.assertEqual([x for x in b.beklentiler(zam[:2] + [sinirda]) if x.yon == "zam"], [])
        # Pay dışındaki karşı iddia sayılmaz.
        uzak = _haber("Motorine indirim bekleniyor", "D", 1 + pay + 0.1)
        [beklenti] = [x for x in b.beklentiler(zam[:2] + [uzak]) if x.yon == "zam"]
        self.assertEqual(beklenti.karsi_kaynaklar, ())

    def test_ortak_tutar_yalnizca_uyumlu_iki_kaynakla(self):
        def tutar(*basliklar):
            [beklenti] = b.beklentiler([_haber(baslik, k, i) for i, (baslik, k) in enumerate(basliklar)])
            return beklenti.tutar

        self.assertEqual(tutar(("Benzine 2,10 TL zam geliyor", "A"), ("Benzine 2,40 TL zam geliyor", "B")), 2.25)
        self.assertIsNone(tutar(("Benzine 2,10 TL zam geliyor", "A"), ("Benzine 2,50 TL zam geliyor", "B")))
        self.assertIsNone(tutar(("Benzine 2,10 TL zam geliyor", "A"), ("Benzine zam geliyor", "B")))

    def test_bildirime_uygunluk(self):
        uc = [_haber("Benzine zam bekleniyor", k, i) for i, k in enumerate("ABC")]
        self.assertTrue(b.beklentiler(uc)[0].bildirime_uygun)
        self.assertFalse(b.beklentiler(uc[:2])[0].bildirime_uygun)
        karsili = uc + [_haber("Benzine indirim bekleniyor", "D", 1)]
        [beklenti] = [x for x in b.beklentiler(karsili) if x.yon == "zam"]
        self.assertFalse(beklenti.bildirime_uygun)

    def test_tarihsiz_ya_da_basliksiz_haber_atlanir(self):
        haberler = [{"baslik": "Benzine zam bekleniyor", "kaynak": "A", "tarih": None},
                    {"baslik": None, "kaynak": "B", "tarih": T0.isoformat()},
                    _haber("Benzine zam bekleniyor", "C")]
        self.assertEqual(b.beklentiler(haberler), [])


class DurumTest(unittest.TestCase):
    def setUp(self):
        [self.beklenti] = b.beklentiler([_haber("Benzine zam bekleniyor", "A"),
                                         _haber("Benzine zam bekleniyor", "B", 6)])
        self.sure = b.GERCEKLESME_SURESI / timedelta(hours=1)

    def test_pencere_icindeki_olay_gerceklestirir_sinirlar_dahil(self):
        pay = b.CELISKI_PAYI / timedelta(hours=1)
        for saat in (-pay, 24, 6 + self.sure):
            with self.subTest(saat=saat):
                durum, olay = b.durum_belirle(self.beklenti, [_olay(saat=saat)], T0 + timedelta(days=30))
                self.assertEqual((durum, olay.zaman), ("gerceklesti", T0 + timedelta(hours=saat)))

    def test_pencere_disi_supheli_ya_da_baska_yakit_yon_sayilmaz(self):
        pay = b.CELISKI_PAYI / timedelta(hours=1)
        olaylar = [_olay(saat=-pay - 0.1), _olay(saat=6 + self.sure + 0.1), _olay(supheli_neden="duzeltme"),
                   _olay(yakit="Motorin"), _olay(yon="indirim")]
        simdi = T0 + timedelta(hours=6 + self.sure + 1)
        self.assertEqual(b.durum_belirle(self.beklenti, olaylar, simdi), ("yansimadi", None))
        self.assertEqual(b.durum_belirle(self.beklenti, olaylar, T0 + timedelta(hours=6 + self.sure)),
                         ("beklenen", None))

    def test_akis_en_yeni_basta_ve_json_alanlari(self):
        haberler = [_haber("Benzine 2,10 TL zam bekleniyor", "A"), _haber("Benzine 2,10 TL zam geliyor", "B", 2),
                    _haber("Motorine indirim bekleniyor", "A", 100), _haber("Motorine indirim yolda", "B", 101),
                    _haber("Motorine indirim geliyor", "C", 102)]
        akis = b.beklenti_akisi(haberler, [_olay(saat=20)], T0 + timedelta(hours=110))
        self.assertEqual([(x["yakit"], x["durum"]) for x in akis],
                         [("Motorin", "beklenen"), ("Kursunsuz 95", "gerceklesti")])
        self.assertEqual(akis[0]["bildirime_uygun"], True)
        self.assertEqual(akis[1], {
            "yakit": "Kursunsuz 95", "yon": "zam", "tutar": 2.1, "kaynak_sayisi": 2,
            "karsi_kaynak_sayisi": 0, "bildirime_uygun": False,
            "ilk_haber": "2026-12-10T06:00:00Z", "son_haber": "2026-12-10T08:00:00Z",
            "durum": "gerceklesti", "gerceklesen_fark": 2.1, "gerceklesme": "2026-12-11T02:00:00Z",
        })


if __name__ == "__main__":
    unittest.main()
