import unittest
from datetime import date, datetime, timedelta, timezone

import zam_beklentisi as zb
from zam_beklentisi import Iddia, basligi_coz
from zam_tespiti import PiyasaOlayi

T0 = datetime(2026, 12, 10, 6, 0, tzinfo=timezone.utc)
UTC = timezone.utc


def _haber(baslik, kaynak, saat=0.0):
    """Her yayının başlığı kendinindir: aynı başlık tek kaynak sayılır."""
    return {"baslik": f"{baslik} | {kaynak}", "kaynak": kaynak, "tarih": (T0 + timedelta(hours=saat)).isoformat()}


def _olay(yakit="Kursunsuz 95", yon="zam", saat=24.0, fark=2.1, supheli_neden=None, zaman=None):
    zaman = zaman or T0 + timedelta(hours=saat)
    return PiyasaOlayi(yakit, yon, fark, zaman, {"Opet": fark, "Petrol Ofisi": fark},
                       {"Opet": zaman, "Petrol Ofisi": zaman}, supheli_neden)


def _gercek(tarih, kaynak, baslik):
    return {"baslik": baslik, "kaynak": kaynak, "tarih": tarih}


class BaslikCozmeTest(unittest.TestCase):
    def test_acik_beklenti_ve_tutar(self):
        baslik = "YAKIT FİYATLARI SON DAKİKA: Benzine 2,10 TL zam kesinleşti! Mazota zam gelecek mi?"
        self.assertEqual(basligi_coz(baslik), [Iddia("Kursunsuz 95", "zam", 2.1)])

    def test_soru_olumsuz_ve_gerceklesmis_cumle_sayilmaz(self):
        for baslik in ("Benzine zam gelecek mi?",
                       "Motorine beklenen zam iptal edildi",
                       "Motorin ve Benzinde Beklenen Zam Freni: Akaryakıtta ÖTV Zammı İptal mi?",
                       "Motorine beklenen 2 liralık zam uygulanmayabilir",
                       "Benzine beklenen zam gelmeyebilir",
                       "Benzine zam geldi, yeni fiyatlar uygulandı",
                       "Benzine beklenen zam geldi",
                       "Benzinde yeni fiyatlar bekleniyor",
                       "Benzin ve motorine zam ya da indirim var mı? 8 Ekim"):
            with self.subTest(baslik=baslik):
                self.assertEqual(basligi_coz(baslik), [])

    def test_ayni_cumlede_iki_yon_ya_da_yakitsiz_cumle_sayilmaz(self):
        self.assertEqual(basligi_coz("Benzin ve motorine zam indirim karışık bekleniyor"), [])
        self.assertEqual(basligi_coz("Akaryakıta zam bekleniyor"), [])

    def test_iki_yonlu_cumle_parca_parca_okunur(self):
        # Gerçek başlıklar: 29-30 Kasım (3 Aralık'ta ikisi de gerçekleşti) ve 28 Aralık 2026.
        for baslik, beklenen in (
            ("Motorine çifte zam, benzin ve LPG'ye indirim bekleniyor",
             [Iddia("Kursunsuz 95", "indirim", None), Iddia("LPG", "indirim", None), Iddia("Motorin", "zam", None)]),
            # ÖTV zammının yakıtı yazılmamış: motorine sayılmaz.
            ("Motorine yeni yılın ilk günü indirim beklentisi, ÖTV zammı da kapıda",
             [Iddia("Motorin", "indirim", None)]),
            # Aynı yakıta iki yön, iki ayrı gün: önce olacak olan (yıl dönümünde de).
            ("Depoyu dolduracaklar dikkat! Motorine 1 Ocak'ta indirim, 4 Ocak'ta zam bekleniyor",
             [Iddia("Motorin", "indirim", None, (1, 1))]),
            ("Motorine 30 Aralık'ta indirim, 4 Ocak'ta 2,02 TL zam bekleniyor",
             [Iddia("Motorin", "indirim", None, (12, 30))]),
            # Gün yoksa hangisinin önce olacağı belli değildir.
            ("Motorine indirim, ardından bekleniyor: Motorine indirim, sonra zam bekleniyor", []),
        ):
            with self.subTest(baslik=baslik):
                self.assertEqual(basligi_coz(baslik), beklenen)

    def test_gun_yalnizca_ekli_tarihten_okunur(self):
        self.assertEqual(basligi_coz("Motorine 1 Ocak’ta indirim bekleniyor")[0].gun, (1, 1))
        self.assertIsNone(basligi_coz("23 Aralık 2026 motorine indirim bekleniyor")[0].gun)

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
        baslik = "Benzine 2 lira 10 kuruş zam geliyor! 50 litrelik deponun maliyeti 105 lira artacak"
        self.assertEqual(basligi_coz(baslik), [Iddia("Kursunsuz 95", "zam", 2.1)])
        self.assertEqual(basligi_coz("Motorine 2.5 TL indirim bekleniyor")[0].tutar, 2.5)
        self.assertEqual(basligi_coz("Motorine 75 kuruş zam bekleniyor")[0].tutar, 0.75)
        # Fiyat düzeyi tutar değildir.
        self.assertIsNone(basligi_coz("Benzine zam geliyor, litresi 90 lirayı aşacak")[0].tutar)
        self.assertIsNone(basligi_coz("Benzine 20 TL zam bekleniyor")[0].tutar)
        # Ondalığın içindeki tam sayı ayrı tutar değildir ("99,15 TL" içinde "15 TL").
        self.assertIsNone(basligi_coz("Motorine zam geliyor, litresi 99,15 TL olacak")[0].tutar)
        # Binlik ayırıcılı sayının parçası da tutar değildir ("1.010 lira" içinde "010 lira").
        self.assertIsNone(basligi_coz("Motorine zam geliyor, yıllık yakıt gideri 1.010 lira artacak")[0].tutar)

    def test_cumlede_birden_cok_tutar_her_yakita_kendi_tutari(self):
        # Gerçek başlıklar: Anka Haber 2 Ekim, GZT 11 Ağustos 2026.
        anka = "Akaryakıtta dev zam... Benzine 12,48 lira, motorine 3,60 lira, LPG’ye de 1,48 lira zam kapıda"
        self.assertEqual(
            basligi_coz(anka),
            [Iddia("Kursunsuz 95", "zam", 12.48), Iddia("LPG", "zam", 1.48), Iddia("Motorin", "zam", 3.6)])
        self.assertEqual(
            basligi_coz("Benzin ve motorin fiyatları ne kadar? Motorine 5,13 TL, benzine 1,50 TL zam geliyor"),
            [Iddia("Kursunsuz 95", "zam", 1.5), Iddia("Motorin", "zam", 5.13)])
        # Tek tutar bütün yakıtlarındır; birden çok tutarda kendi bölümünde tutarı
        # olmayan yakıtın tutarı boştur.
        self.assertEqual(basligi_coz("Benzin ve motorine 2 lira zam geliyor"),
                         [Iddia("Kursunsuz 95", "zam", 2.0), Iddia("Motorin", "zam", 2.0)])
        self.assertEqual(basligi_coz("Benzin ve motorine 2 lira, LPG'ye 1 lira zam geliyor"),
                         [Iddia("Kursunsuz 95", "zam", None), Iddia("LPG", "zam", 1.0),
                          Iddia("Motorin", "zam", 2.0)])

    def test_eki_olmayan_soru_sayilmaz(self):
        # Gerçek başlık (İstanbul Ticaret Gazetesi, 29 Eylül 2026). Bu kural
        # Ocak–Aralık 2026 arşivinde (2.311 başlık) 41, 20 Aralık'a kadarki 90
        # günde 31 iddiayı eliyor (Fullet-plan/kapi/B8/b8b_soru_sayimi_cikti.txt).
        self.assertEqual(basligi_coz("AKARYAKIT FİYATLARI SON DAKİKA: Benzin ve motorine ne kadar zam gelecek?"), [])

    def test_ardindan_oncesi_olmus_olani_anlatir(self):
        # Gerçek başlıklar; "ardından"dan önceki yakıt beklenti değildir.
        for baslik, beklenen in (
            ("Motorinin ardından benzine indirim geliyor, tabelalar değişiyor! 20 Kasım 2026 Cuma "
             "Benzine ne kadar indirim gelecek, mazot ne kadar oldu?",  # Habertürk, 21 Kasım
             [Iddia("Kursunsuz 95", "indirim", None)]),
            ("Motorinin ardından benzine de indirim geliyor: Ayrıntılar açıklandı",  # Cumhuriyet, 18 Haziran
             [Iddia("Kursunsuz 95", "indirim", None)]),
            ("Tarih belli oldu: Motorinin ardından benzine indirim geliyor",  # T24, 18 Haziran
             [Iddia("Kursunsuz 95", "indirim", None)]),
            ("Motorinin ardından benzine de zam geliyor: Sektör kaynakları tarihi açıkladı",  # GZT, 13 Temmuz
             [Iddia("Kursunsuz 95", "zam", None)]),
            ("Motorinin ardından LPG’ye de zam yolda: İşte 2 Eylül güncel LPG, benzin fiyatı ve "
             "motorin fiyatları",  # Ekonomim, 2 Eylül
             [Iddia("LPG", "zam", None)]),
        ):
            with self.subTest(baslik=baslik):
                self.assertEqual(basligi_coz(baslik), beklenen)

    def test_ardindan_sonrasi_tek_yonlu_cumle_olur(self):
        # T24, 24 Eylül: cümlenin bütünü iki yönlü olduğu için eskiden hiç sayılmıyordu.
        self.assertEqual(
            basligi_coz("Akaryakıtta tabela değişecek: Dün yapılan indirimin ardından motorine zam gelecek"),
            [Iddia("Motorin", "zam", None)])
        # Dünya Gazetesi, 10 Temmuz: yakıt "ardından"dan önce kaldığı için sayılmaz.
        # Kaynak eksik sayılır; bu güvenli taraftır (kodda yorumlu sınır).
        self.assertEqual(basligi_coz("Motorine zamların ardından indirim geliyor"), [])

    def test_once_sonra_iki_yakiti_da_bekler(self):
        # Kamudanhaber 28 Ekim, Yeni Şafak 11 Eylül. 28 Ekim'deki beklenti 1
        # Kasım'da ikisinde de zamla gerçekleşti (+4,09 / +3,59).
        for baslik in ("Sürücülere kötü haber: Önce benzin sonra motorine zam geliyor",
                       "Sürücülerin gözü bu tarihlerde: Önce benzin, sonra motorine zam bekleniyor"):
            with self.subTest(baslik=baslik):
                self.assertEqual(basligi_coz(baslik),
                                 [Iddia("Kursunsuz 95", "zam", None), Iddia("Motorin", "zam", None)])

    def test_tl_ve_kurus_tutari(self):
        # GZT, 24 Eylül.
        baslik = ("Motorine 2 TL 55 kuruş zam geliyor: 25 Eylül akaryakıt fiyatları! Güncel akaryakıt "
                  "fiyatları ne kadar? Benzine zam var mı? | Türkiye Ekonomisi Haberleri")
        self.assertEqual(basligi_coz(baslik), [Iddia("Motorin", "zam", 2.55)])

    def test_aralik_disi_tutar_yerini_kaplar(self):
        # "64 lira 50 kuruş" fiyat düzeyidir; içindeki "50 kuruş" zam tutarı değildir.
        self.assertIsNone(basligi_coz("Benzine zam geliyor, litresi 64 lira 50 kuruş olacak")[0].tutar)
        self.assertEqual(zb._tutarlar("litresi 64 lira 50 kuruş, zam 1,20 tl"), [(30, 1.2)])

    def test_tutarlar_konuma_gore_siralidir(self):
        # Desen önceliği (lira kuruştan önce okunur) sırayı belirlemez.
        self.assertEqual(zb._tutarlar("75 kuruş ya da 1 lira"), [(0, 0.75), (15, 1.0)])
        self.assertEqual(basligi_coz("Benzine 75 kuruş, depoya 12 lira zam geliyor")[0].tutar, 0.75)

    def test_ayni_iddianin_tutari_sonraki_tutarsiz_cumleyle_silinmez(self):
        self.assertEqual(basligi_coz("Benzine 2,10 TL zam geliyor! Benzine zam bekleniyor"),
                         [Iddia("Kursunsuz 95", "zam", 2.1)])


class BeklentilerTest(unittest.TestCase):
    def test_iki_bagimsiz_kaynak_gerekir(self):
        tek = [_haber("Benzine zam bekleniyor", "Habertürk"), _haber("Benzine zam geliyor", "HABERTÜRK ", 3)]
        self.assertEqual(zb.beklentiler(tek), [])
        iki = tek + [_haber("Benzine zam yolda", "Ekonomim", 5)]
        [beklenti] = zb.beklentiler(iki)
        self.assertEqual((beklenti.yakit, beklenti.yon, beklenti.kaynaklar),
                         ("Kursunsuz 95", "zam", ("ekonomim", "haberturk")))
        self.assertEqual((beklenti.ilk_haber, beklenti.son_haber), (T0, T0 + timedelta(hours=5)))

    def test_iki_gunluk_haber_dalgasi_tek_beklentidir(self):
        """Aynı dalga 2-3 gün sürer (14-15 Aralık motorin indirimi); 48 saat arayla gelen iki kaynak tek beklentidir."""
        dalga = [_haber("Motorine indirim bekleniyor", "A"), _haber("Motorine indirim yolda", "B", 48)]
        [beklenti] = zb.beklentiler(dalga)
        self.assertEqual(len(beklenti.kaynaklar), 2)

    def test_kume_araligi(self):
        ara = zb.KUME_ARALIGI / timedelta(hours=1)
        zincir = [_haber("Benzine zam bekleniyor", "A"), _haber("Benzine zam bekleniyor", "B", ara)]
        self.assertEqual(len(zb.beklentiler(zincir)), 1)
        kopuk = [_haber("Benzine zam bekleniyor", "A"), _haber("Benzine zam bekleniyor", "B", ara + 0.1)]
        self.assertEqual(zb.beklentiler(kopuk), [])

    def test_karsi_kaynak_kurali_ve_payi(self):
        # Zam haberleri 0, 1 ve 2. saatte; iki kaynaklı kümenin son haberi 1. saatte.
        zam = [_haber("Motorine zam bekleniyor", k, i) for i, k in enumerate("ABC")]
        pay = zb.CELISKI_PAYI / timedelta(hours=1)
        sinirda = _haber("Motorine indirim bekleniyor", "D", 1 + pay)
        [beklenti] = [x for x in zb.beklentiler(zam + [sinirda]) if x.yon == "zam"]
        self.assertEqual(beklenti.karsi_kaynaklar, ("d",))
        # Üç kaynak bir karşı kaynağa yeter; iki kaynak yetmez (sınır dahil).
        self.assertEqual([x for x in zb.beklentiler(zam[:2] + [sinirda]) if x.yon == "zam"], [])
        # Pay dışındaki karşı iddia sayılmaz.
        uzak = _haber("Motorine indirim bekleniyor", "D", 1 + pay + 0.1)
        [beklenti] = [x for x in zb.beklentiler(zam[:2] + [uzak]) if x.yon == "zam"]
        self.assertEqual(beklenti.karsi_kaynaklar, ())

    def test_ortak_tutar_yalnizca_uyumlu_iki_kaynakla(self):
        def tutar(*basliklar):
            [beklenti] = zb.beklentiler([_haber(baslik, k, i) for i, (baslik, k) in enumerate(basliklar)])
            return beklenti.tutar

        self.assertEqual(tutar(("Benzine 2,10 TL zam geliyor", "A"), ("Benzine 2,40 TL zam geliyor", "B")), 2.25)
        self.assertIsNone(tutar(("Benzine 2,10 TL zam geliyor", "A"), ("Benzine 2,50 TL zam geliyor", "B")))
        self.assertIsNone(tutar(("Benzine 2,10 TL zam geliyor", "A"), ("Benzine zam geliyor", "B")))

    def test_bildirime_uygunluk(self):
        uc = [_haber("Benzine zam bekleniyor", k, i) for i, k in enumerate("ABC")]
        self.assertTrue(zb.beklentiler(uc)[0].bildirime_uygun)
        self.assertFalse(zb.beklentiler(uc[:2])[0].bildirime_uygun)
        karsili = uc + [_haber("Benzine indirim bekleniyor", "D", 1)]
        [beklenti] = [x for x in zb.beklentiler(karsili) if x.yon == "zam"]
        self.assertFalse(beklenti.bildirime_uygun)

    def test_bildirim_genis_taramada_tek_karsi_basliga_takilmaz(self):
        kat = zb.BILDIRIM_CELISKI_KATI
        karsi = [_haber("Benzine indirim bekleniyor", "Karşı", 1)]
        for sayi, beklenen in ((kat, True), (kat - 1, False)):
            zam = [_haber("Benzine zam bekleniyor", f"K{i}", i / 10) for i in range(sayi)]
            [beklenti] = [x for x in zb.beklentiler(zam + karsi) if x.yon == "zam"]
            self.assertEqual((len(beklenti.karsi_kaynaklar), beklenti.bildirime_uygun), (1, beklenen))

    def test_ajans_haberini_ayni_baslikla_verenler_tek_kaynaktir(self):
        def satir(baslik, kaynak, saat):
            return {**_haber("", kaynak, saat), "baslik": baslik}

        kopya = [satir("Motorine indirim bekleniyor", "Anka Haber", 0), satir("MOTORİNE İNDİRİM BEKLENİYOR!", "Haber 500", 1)]
        self.assertEqual(zb.beklentiler(kopya), [])
        [beklenti] = zb.beklentiler([*kopya, satir("Motorine indirim geliyor", "Sabah", 2)])
        self.assertEqual(beklenti.kaynaklar, ("anka", "sabah"))

    def test_beklenen_gun_cogunlugun_soyledigidir(self):
        def gun(*basliklar, saat=0):
            [x] = zb.beklentiler([_haber(b, f"K{i}", saat + i) for i, b in enumerate(basliklar)])
            return x.gun

        onu = "Benzine 12 Aralık'ta zam bekleniyor"
        self.assertEqual(gun(onu, onu), date(2026, 12, 12))
        self.assertEqual(gun(onu, onu, "Benzine 13 Aralık'ta zam bekleniyor"), date(2026, 12, 12))
        self.assertIsNone(gun(onu, "Benzine zam bekleniyor"))
        self.assertIsNone(gun(onu, "Benzine 13 Aralık'ta zam bekleniyor"))
        # Geçmiş ya da çok uzak gün okunmaz; ocak gelecek yıldır.
        self.assertIsNone(gun(*["Benzine 5 Aralık'ta zam bekleniyor"] * 2))
        self.assertIsNone(gun(*["Benzine 20 Ocak'ta zam bekleniyor"] * 2))
        self.assertEqual(gun(*["Benzine 1 Ocak'ta zam bekleniyor"] * 2, saat=24 * 15), date(2027, 1, 1))

    def test_ayni_yayinin_iki_adi_tek_kaynaktir(self):
        haberler = [_haber("Benzine zam bekleniyor", "Habertürk"), _haber("Benzine zam geliyor", "haberturk.com", 1),
                    _haber("Benzine zam yolda", "Sabah", 2)]
        [beklenti] = zb.beklentiler(haberler)
        self.assertEqual(beklenti.kaynaklar, ("haberturk", "sabah"))
        self.assertFalse(beklenti.bildirime_uygun)

    def test_kaynaksiz_ya_da_yazari_belirsiz_haber_kaynak_sayilmaz(self):
        haberler = [_haber("Benzine zam bekleniyor", ""), _haber("Benzine zam geliyor", "instagram.com", 1),
                    {"baslik": "Benzine zam yolda", "kaynak": None, "tarih": T0.isoformat()},
                    _haber("Benzine zam yolda", "Sabah", 2)]
        self.assertEqual(zb.beklentiler(haberler), [])

    def test_esit_ilk_haberde_siralama_girdiden_bagimsizdir(self):
        # Aynı anda başlayan zam (3 kaynak, karşısında 1) ve indirim (9 kaynak,
        # karşısında 3) beklentisi: ikisi de kurala uyar.
        zam = [_haber("Benzine zam bekleniyor", k, i / 2) for i, k in enumerate("ABC")]
        indirim = [_haber("Benzine indirim bekleniyor", "D")] + [
            _haber("Benzine indirim bekleniyor", k, 20 + i) for i, k in enumerate("EFGHIJKL")]
        for haberler in (zam + indirim, indirim + zam):
            self.assertEqual([x.yon for x in zb.beklentiler(haberler)], ["indirim", "zam"])

    def test_haber_sirasi_onemsizdir(self):
        """Canlıda haberler rastgele UUID sırasıyla okunur."""
        haberler = [_haber("Benzine zam bekleniyor", "A"), _haber("Benzine zam geliyor", "B", 1),
                    _haber("Benzine zam yolda", "C", 100), _haber("Benzine zam bekleniyor", "D", 101)]
        sirali = zb.beklentiler(haberler)
        self.assertEqual(len(sirali), 2)
        for sira in (haberler[::-1], [haberler[2], haberler[0], haberler[3], haberler[1]]):
            self.assertEqual(zb.beklentiler(sira), sirali)

    def test_19_aralik_celiskisi_gercek_basliklarla(self):
        haberler = [
            _gercek("2026-12-19T07:07:00+00:00", "Cumhuriyet",
                    "Akaryakıta yeni zam yolda! Tarih belli oldu: Motorinin litresi 90 lirayı aşacak"),
            _gercek("2026-12-19T07:14:00+00:00", "Ekonomim",
                    "Motorine zam geliyor: Tabelalar değişecek! İşte yeni zamlı fiyatlar"),
            _gercek("2026-12-19T07:17:00+00:00", "Haber3",
                    "Akaryakıta yine zam geliyor... Benzine ve motorine çifte zam yolda!"),
            _gercek("2026-12-19T07:38:41+00:00", "Diken", "Motorine 3 lira 15 kuruş indirim bekleniyor"),
            _gercek("2026-12-19T11:23:50+00:00", "Habertürk",
                    "Akaryakıt tabelaları değişiyor, motorine zam bekleniyor! Tarih belli oldu: Motorine ne kadar "
                    "zam gelecek? 19 Aralık 2026 güncel benzin, motorin ve LPG fiyatları"),
        ]
        # Sabah iki zam haberine karşı bir indirim haberi: akışta hiçbir şey yok.
        self.assertEqual(zb.beklentiler(haberler[:4]), [])
        # Öğlen üçüncü zam haberi geldi: zam beklentisi akışa girer, karşı
        # kaynağı olduğu için bildirime uygun değildir.
        [beklenti] = zb.beklentiler(haberler)
        self.assertEqual((beklenti.yakit, beklenti.yon, beklenti.kaynaklar, beklenti.karsi_kaynaklar),
                         ("Motorin", "zam", ("ekonomim", "haber3", "haberturk"), ("diken",)))
        self.assertFalse(beklenti.bildirime_uygun)

    def test_tarihsiz_ya_da_basliksiz_haber_atlanir(self):
        haberler = [{"baslik": "Benzine zam bekleniyor", "kaynak": "A", "tarih": None},
                    {"baslik": None, "kaynak": "B", "tarih": T0.isoformat()},
                    _haber("Benzine zam bekleniyor", "C")]
        self.assertEqual(zb.beklentiler(haberler), [])


class IptalTest(unittest.TestCase):
    ZAM = [_haber("Benzine zam bekleniyor", "A"), _haber("Benzine ÖTV zammı kapıda", "B", 2)]
    IPTAL = [_haber("Akaryakıt fiyatları için ÖTV kararı! Zam yapılmayacak", "C", 20),
             _haber("Bakanlıktan ÖTV kararı: Akaryakıt zammı olmayacak", "D", 21)]

    def _durum(self, haberler, olaylar=()):
        [beklenti] = [b for b in zb.beklentiler(haberler) if b.yakit == "Kursunsuz 95"]
        return zb.durum_belirle(beklenti, olaylar, T0 + timedelta(hours=30))[0]

    def test_iptal_basliklari(self):
        tum = [(yakit, "zam") for yakit in ("Kursunsuz 95", "Motorin", "LPG")]
        for haber in self.IPTAL:
            self.assertEqual(zb.basligin_iptalleri(haber["baslik"]), tum)
        self.assertEqual(zb.basligin_iptalleri("Motorinde beklenen indirim iptal edildi! İşte gerekçesi"),
                         [("Motorin", "indirim")])
        for baslik in ("Benzin ve motorine ÖTV zammı yapılmayabilir", "Benzine zam yapılmayacak mı?",
                       "Benzine zam bekleniyor", "Doğal gaza zam yapılmayacak"):
            with self.subTest(baslik=baslik):
                self.assertEqual(zb.basligin_iptalleri(baslik), [])

    def test_iki_kaynak_iptal_derse_beklenti_biter(self):
        self.assertEqual(self._durum(self.ZAM), "beklenen")
        self.assertEqual(self._durum(self.ZAM + self.IPTAL[:1]), "beklenen")
        self.assertEqual(self._durum(self.ZAM + self.IPTAL), "yansimadi")

    def test_iptalden_sonra_iki_kaynak_yine_bekliyorsa_beklenti_surer(self):
        sonra = [_haber("Benzine zam geliyor", "E", 24), _haber("Benzine zam yolda", "F", 25)]
        self.assertEqual(self._durum(self.ZAM + self.IPTAL + sonra[:1]), "yansimadi")
        self.assertEqual(self._durum(self.ZAM + self.IPTAL + sonra), "beklenen")

    def test_beklentiden_onceki_iptal_sayilmaz(self):
        onceki = [_haber(h["baslik"], h["kaynak"], -5 - i) for i, h in enumerate(self.IPTAL)]
        self.assertEqual(self._durum(onceki + self.ZAM), "beklenen")

    def test_iptale_ragmen_gelen_zam_gerceklesti_olur(self):
        self.assertEqual(self._durum(self.ZAM + self.IPTAL, [_olay()]), "gerceklesti")


class KaynakKimligiTest(unittest.TestCase):
    def test_ayni_yayinin_adlari_tek_kimliktir(self):
        # Eylül–Aralık 2026 verisinde aynı yayının geçtiği adlar.
        for adlar in (("Habertürk", "haberturk.com", "HABERTÜRK "), ("Yeni Şafak", "yenisafak.com"),
                      ("BirGün Gazetesi", "birgun.net"), ("Sözcü", "Sözcü Gazetesi", "sozcu.com.tr"),
                      ("Haber 7", "ekonomi.haber7.com"), ("Euronews.com", "tr.euronews.com"),
                      ("İstanbul Ticaret Gazetesi", "istanbulticaretgazetesi.com"),
                      ("Bursa TV", "bursa tv", "bursatv.com.tr"), ("Ülke TV - Haber", "Ülke TV")):
            with self.subTest(adlar=adlar):
                self.assertEqual(len({zb.kaynak_kimligi(ad) for ad in adlar}), 1)

    def test_farkli_yayinlar_ayri_kalir(self):
        adlar = ("tr.motor1.com", "tr.euronews.com", "Haber", "Haberton", "Sabah", "A Haber", "Ekonomim",
                 "TV5 Haber", "Haber3")
        self.assertEqual(len({zb.kaynak_kimligi(ad) for ad in adlar}), len(adlar))
        # Genel ekin kendisi olan ad boşa inmez (boş kimlik kaynak sayılmaz).
        self.assertEqual(zb.kaynak_kimligi("Haber"), "haber")


class HaberAkisiTest(unittest.TestCase):
    def _akis(self, *satirlar):
        return zb.haber_akisi([{"baslik": b, "kaynak": k, "tarih": (T0 - timedelta(hours=saat)).isoformat(),
                                "link": f"https://ornek.test/{saat}"} for b, k, saat in satirlar], T0)

    def test_ilgili_basliklar_en_yeni_once_kopyalar_tek(self):
        akis = self._akis(
            ("MOTORİNE İNDİRİM GELİYOR", "Kopya", 1), ("Motorine indirim geliyor", "https://www.ntv.com.tr/", 5),
            ("Benzine zam geldi, motorine indirim yolda", "Aydın Haber, Son Dakika | aydin.com", 2),
            ("Akaryakıta zam var mı?", "Soru", 3), ("Benzin ve motorin fiyatları 10 Aralık", "Liste", 3),
            ("ABD'de akaryakıt indirimi", "Dış", 4),
            ("Asgari ücret öncesi zam: gıda ve akaryakıt", "Genel", 4), ("Akaryakıta zam bekleniyor", "Eski", 24 * 8))
        self.assertEqual([(h["kaynak"], h["yon"], h["yakitlar"]) for h in akis],
                         [("Aydın Haber", None, ["Kursunsuz 95", "Motorin"]), ("ntv.com.tr", "indirim", ["Motorin"])])
        self.assertEqual(akis[1]["tarih"], "2026-12-10T01:00:00Z")

    def test_sinir_ve_guvenli_baglanti(self):
        self.assertEqual(len(self._akis(*((f"Benzine {n} TL zam geldi", "A", n) for n in range(60)))), zb.HABER_SINIRI)
        self.assertEqual(zb.haber_akisi([{"baslik": "Benzine zam geldi", "kaynak": "A", "tarih": T0.isoformat(),
                                          "link": "javascript:alert(1)"}], T0), [])


class KumeKesmeTest(unittest.TestCase):
    def test_gerceklesen_olaydan_sonraki_iddia_yeni_beklentidir_sinir_dahil(self):
        pay = zb.KESME_PAYI / timedelta(hours=1)
        once = [_haber("Benzine zam bekleniyor", "A"), _haber("Benzine zam geliyor", "B", 1)]
        sinirda = [_haber("Benzine zam yolda", "C", 10 + pay)]  # olaydan tam KESME_PAYI sonra
        sonra = [_haber("Benzine zam bekleniyor", k, 10 + pay + 0.1 + i) for i, k in enumerate("DE")]
        haberler = once + sinirda + sonra
        self.assertEqual([x.kaynaklar for x in zb.beklentiler(haberler, [_olay(saat=10)])],
                         [("a", "b", "c"), ("d", "e")])
        self.assertEqual(len(zb.beklentiler(haberler)), 1)

    def test_supheli_ya_da_baska_yon_yakit_olayi_kesmez(self):
        haberler = [_haber("Benzine zam bekleniyor", "A"), _haber("Benzine zam geliyor", "B", 30)]
        for olay in (_olay(saat=5, supheli_neden="duzeltme"), _olay(saat=5, yon="indirim"),
                     _olay(saat=5, yakit="Motorin")):
            with self.subTest(olay=olay):
                self.assertEqual(len(zb.beklentiler(haberler, [olay])), 1)

    def test_kesme_payi_erken_gerceklesme_payindan_kisa_olamaz(self):
        """Kısa olsaydı olaydan sonra başlayan yeni beklenti az önceki olayla
        "gerçekleşti" sayılırdı: 6 saatlik payla 21 Kasım'daki benzin beklentisi
        20 Kasım indirimiyle gerçekleşmiş görünüyordu (b8b_kesme_olcum_cikti.txt)."""
        self.assertGreaterEqual(zb.KESME_PAYI, zb.ERKEN_GERCEKLESME_PAYI)

    def test_kasim_motorin_indirimleri_gercek_basliklarla(self):
        """19-25 Kasım 2026. İlk indirim 19'u gece gerçekleşti. 23-25 Kasım'da beş
        kaynak ikinci indirimi bekledi (25'i gece −4,20). Habertürk'ün 21 Kasım
        "Motorinin ardından benzine indirim geliyor" başlığı motorin kaynağı
        değildir: motorin indirimi o sırada olmuştu. T24'ün "önce indirim sonra
        zam" başlığı iki yönlüdür, sayılmaz. Küme ilk olayda kesilmeseydi ikinci
        beklenti ilkinin içinde kalır, akışta olaydan önce yalnızca
        "gerçekleşti" görünürdü."""
        haberler = [
            _gercek("2026-11-19T05:56:48+00:00", "Sabah", "AKARYAKIT FİYATLARI SON DAKİKA | Motorine indirim "
                    "geliyor: 19 Kasım güncel motorin, benzin, LPG fiyatları"),
            _gercek("2026-11-19T06:52:26+00:00", "Diken", "Motorine 6 lira 58 kuruş indirim bekleniyor"),
            _gercek("2026-11-20T08:11:52+00:00", "Habertürk", "Motorine indirim geldi, tabelalar değişti! "
                    "20 Kasım 2026 Motorine ne kadar indirim geldi, mazot fiyatı ne kadar oldu?"),
            _gercek("2026-11-21T07:53:26+00:00", "Habertürk", "Motorinin ardından benzine indirim geliyor, "
                    "tabelalar değişiyor! 20 Kasım 2026 Cuma Benzine ne kadar indirim gelecek, mazot ne kadar oldu?"),
            _gercek("2026-11-23T17:47:22+00:00", "Yeni Şafak", "Petrolde sert gerileme: Benzin ve motorin "
                    "fiyatlarında yeni indirim beklentisi güçlendi"),
            _gercek("2026-11-24T13:17:00+00:00", "T24",
                    "Tarih belli oldu: Benzin ve motorine önce indirim sonra zam gelecek"),
            _gercek("2026-11-24T16:22:55+00:00", "Haberton", "Motorin ve benzine indirim bekleniyor! 26 Kasım’da "
                    "akaryakıt fiyatları ne kadar olacak?"),
            _gercek("2026-11-25T05:32:25+00:00", "Mynet Finans",
                    "Motorin ve benzine indirim bekleniyor! Tabela yine değişecek"),
            _gercek("2026-11-25T06:11:00+00:00", "Ekonomim",
                    "Motorine büyük indirim geliyor: Yeni fiyatlar ne kadar olacak?"),
            _gercek("2026-11-25T09:47:24+00:00", "CNN Türk", "MOTORİNE DEV İNDİRİM GELİYOR! Motorin Ne Kadar? "
                    "Son Dakika Akaryakıt Haberleri: 25 Kasım Benzin, Motorin, LPG Ne Kadar? "
                    "Tabelalar Yeniden Değişecek"),
        ]
        ilk = _olay("Motorin", "indirim", fark=-6.5, zaman=datetime(2026, 11, 19, 22, 41, tzinfo=UTC))
        ikinci = _olay("Motorin", "indirim", fark=-4.2, zaman=datetime(2026, 11, 25, 23, 40, tzinfo=UTC))

        def motorin(akis):
            return [(x["durum"], x["kaynak_sayisi"], x["bildirime_uygun"], x["gerceklesen_fark"])
                    for x in akis if x["yakit"] == "Motorin"]

        # İkinci indirimden bir saat önce akış: yeni beklenti 5 kaynakla bekleniyor.
        akis = zb.beklenti_akisi(haberler, [ilk], ikinci.zaman - timedelta(hours=1))
        self.assertEqual(motorin(akis), [("beklenen", 5, True, None), ("gerceklesti", 2, False, -6.5)])
        # Sonradan ikisi de kendi olayıyla gerçekleşmiş görünür.
        akis = zb.beklenti_akisi(haberler, [ikinci, ilk], ikinci.zaman + timedelta(days=5))
        self.assertEqual(motorin(akis), [("gerceklesti", 5, False, -4.2), ("gerceklesti", 2, False, -6.5)])


class DurumTest(unittest.TestCase):
    def setUp(self):
        [self.beklenti] = zb.beklentiler([_haber("Benzine zam bekleniyor", "A"),
                                         _haber("Benzine zam bekleniyor", "B", 6)])
        self.sure = zb.GERCEKLESME_SURESI / timedelta(hours=1)

    def test_pencere_icindeki_olay_gerceklestirir_sinirlar_dahil(self):
        pay = zb.ERKEN_GERCEKLESME_PAYI / timedelta(hours=1)
        for saat in (-pay, 24, 6 + self.sure):
            with self.subTest(saat=saat):
                durum, olay = zb.durum_belirle(self.beklenti, [_olay(saat=saat)], T0 + timedelta(days=30))
                self.assertEqual((durum, olay.zaman), ("gerceklesti", T0 + timedelta(hours=saat)))

    def test_pencere_disi_supheli_ya_da_baska_yakit_yon_sayilmaz(self):
        pay = zb.ERKEN_GERCEKLESME_PAYI / timedelta(hours=1)
        olaylar = [_olay(saat=-pay - 0.1), _olay(saat=6 + self.sure + 0.1), _olay(supheli_neden="duzeltme"),
                   _olay(yakit="Motorin"), _olay(yon="indirim")]
        simdi = T0 + timedelta(hours=6 + self.sure + 1)
        self.assertEqual(zb.durum_belirle(self.beklenti, olaylar, simdi), ("yansimadi", None))
        self.assertEqual(zb.durum_belirle(self.beklenti, olaylar, T0 + timedelta(hours=6 + self.sure)),
                         ("beklenen", None))

    def test_soylenen_gun_gelmeden_yansimadi_denmez(self):
        [beklenti] = zb.beklentiler([_haber("Benzine 20 Aralık'ta zam bekleniyor", k) for k in "AB"])
        gece = datetime(2026, 12, 20, tzinfo=zb.TSI)
        self.assertEqual(zb.durum_belirle(beklenti, [], gece + zb.GUN_PAYI)[0], "beklenen")
        self.assertEqual(zb.durum_belirle(beklenti, [], gece + zb.GUN_PAYI + timedelta(minutes=1))[0], "yansimadi")
        self.assertEqual(zb.durum_belirle(beklenti, [_olay(zaman=gece)], gece)[0], "gerceklesti")

    def test_iki_olaydan_en_erkeni_secilir(self):
        olaylar = [_olay(saat=30, fark=1.5), _olay(saat=20, fark=2.35)]
        durum, olay = zb.durum_belirle(self.beklenti, olaylar, T0 + timedelta(days=30))
        self.assertEqual((durum, olay.fark), ("gerceklesti", 2.35))

    def test_bildirime_uygunluk_yalnizca_beklenirken(self):
        uc = [_haber("Benzine zam bekleniyor", k, i) for i, k in enumerate("ABC")]
        simdi = T0 + timedelta(hours=30)
        self.assertTrue(zb.beklenti_akisi(uc, [], simdi)[0]["bildirime_uygun"])
        self.assertFalse(zb.beklenti_akisi(uc, [_olay(saat=20)], simdi)[0]["bildirime_uygun"])
        self.assertFalse(zb.beklenti_akisi(uc, [], T0 + timedelta(days=10))[0]["bildirime_uygun"])

    def test_pencerenin_ilk_kume_araliginda_baslayan_beklenti_atlanir(self):
        ara = zb.KUME_ARALIGI / timedelta(hours=1)
        simdi = T0 + timedelta(days=5)

        def akis(ilk_saat, pencere=T0):
            haberler = [_haber("Benzine zam bekleniyor", k, ilk_saat + i) for i, k in enumerate("AB")]
            return zb.beklenti_akisi(haberler, [], simdi, pencere)

        self.assertEqual(akis(ara), [])
        self.assertEqual(len(akis(ara + 0.1)), 1)
        self.assertEqual(len(akis(ara, pencere=None)), 1)

    def test_akis_en_yeni_basta_ve_json_alanlari(self):
        haberler = [_haber("Benzine 2,10 TL zam bekleniyor", "A"), _haber("Benzine 2,10 TL zam geliyor", "B", 2),
                    _haber("Motorine indirim bekleniyor", "A", 100), _haber("Motorine indirim yolda", "B", 101),
                    _haber("Motorine indirim geliyor", "C", 102)]
        akis = zb.beklenti_akisi(haberler, [_olay(saat=20, fark=2.35)], T0 + timedelta(hours=110))
        self.assertEqual([(x["yakit"], x["durum"]) for x in akis],
                         [("Motorin", "beklenen"), ("Kursunsuz 95", "gerceklesti")])
        self.assertEqual(akis[0]["bildirime_uygun"], True)
        self.assertEqual(akis[1], {
            "yakit": "Kursunsuz 95", "yon": "zam", "tutar": 2.1, "kaynak_sayisi": 2,
            "karsi_kaynak_sayisi": 0, "bildirime_uygun": False, "beklenen_gun": None,
            "ilk_haber": "2026-12-10T06:00:00Z", "son_haber": "2026-12-10T08:00:00Z",
            "durum": "gerceklesti", "gerceklesen_fark": 2.35, "gerceklesme": "2026-12-11T02:00:00Z",
        })


if __name__ == "__main__":
    unittest.main()
