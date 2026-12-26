"""Envanter botlarinin ortak guvenlik suzgeclerinin regresyon kilidi (F4).

Buradaki her testin arkasinda canli veride olculmus bir ariza var. Bu
suzgecler Opet (F4-1), Petrol Ofisi (F4-3) ve sonraki tum envanter
botlarinin ortak savunmasi — biri bozulursa hepsi bozulur.
"""
from __future__ import annotations

import contextlib
import importlib
import io
import unittest
import unittest.mock
from datetime import datetime, timedelta, timezone

import matching
import station_inventory_common as ortak
from models import SaveSummary
from normalization import normalize_city


def istasyon(kimlik, enlem, boylam, *, il="BOLU", marka="Opet", yok_ilk=None, kapanma=None):
    return {"id": kimlik, "marka": marka, "isim": kimlik, "il": il, "enlem": enlem, "boylam": boylam,
            "listede_yok_ilk": yok_ilk, "kapanma_tarihi": kapanma}


class KarantinaBandiTest(unittest.TestCase):
    """Karantina bandi ile envanter yaricapi arasinda BOSLUK olmamali.

    Envanter yazma yolu 75 m icindekini "ayni istasyon" sayar. Bant da 75 m'yi
    alt sinir kabul eder. Bu iki sayi ayrisirsa arada yazilmayan bir bant
    olusur ve supheli kayit sessizce EKLENIR — yani kopya uretir.
    """

    def test_alt_sinir_envanter_yaricapiyla_ayni(self):
        self.assertAlmostEqual(
            ortak.KARANTINA_ALT_KM * 1000,
            matching.STATION_MATCH_RADIUS_METERS,
            places=6,
            msg="Karantina alt siniri envanter eslestirme yaricapindan ayrildi; "
                "arada kalan kayitlar kopya olarak eklenir.",
        )

    def test_ust_sinir_alt_sinirdan_buyuk(self):
        self.assertGreater(ortak.KARANTINA_UST_KM, ortak.KARANTINA_ALT_KM)


class KarantinaKarariTest(unittest.TestCase):
    """<75 m yaz, 75 m - 1 km yazma, >1 km yaz.

    Canli olcum (Opet, 4 Agustos 2026):
        <75 m     387 kayit -> mevcut kayit guncellenir
        75m-1km    74 kayit -> SUPHELI, yazilmaz
        >1 km     785 kayit -> yeni istasyon, yazilir

    Ornek: API 'PURLU OTOMOTIV...' canli 'Opet Isparta Merkez'e 82 m uzakta.
    Ayni istasyon; korlemesine eklenseydi kopya olurdu.
    """

    BASE_LAT, BASE_LON = 39.90000, 39.80000

    def _indeksler(self):
        return ortak.yakinlik_indeksleri([(self.BASE_LAT, self.BASE_LON)], "Opet")

    def _karar(self, lat, lon):
        near, far = self._indeksler()
        return "karantina" if ortak.karantinada_mi(near, far, "Opet", lat, lon) else "yaz"

    def test_cok_yakin_kayit_yazilir(self):
        # ~11 m: kesinlikle ayni istasyon, yazma yolu gunceller.
        self.assertEqual(self._karar(self.BASE_LAT + 0.0001, self.BASE_LON), "yaz")

    def test_supheli_bant_yazilmaz(self):
        # ~82 m: canlida olculen 'Opet Isparta Merkez' vakasi.
        self.assertEqual(
            self._karar(self.BASE_LAT + 0.00074, self.BASE_LON), "karantina"
        )

    def test_supheli_bandin_ust_ucu_yazilmaz(self):
        # ~700 m: hala belirsiz.
        self.assertEqual(self._karar(self.BASE_LAT + 0.0063, self.BASE_LON), "karantina")

    def test_dogu_batida_da_bir_kilometre_aranir(self):
        # Boylam hucresi enlem hucresinden dardir: 970 m dogudaki kayit komsu hucrenin disinda kaliyordu.
        near, far = ortak.yakinlik_indeksleri([(40.7, 29.81999)], "Opet")
        self.assertTrue(ortak.karantinada_mi(near, far, "Opet", 40.7, 29.83150))

    def test_uzak_kayit_yeni_istasyon_olarak_yazilir(self):
        # ~2,2 km: kesinlikle ayri istasyon.
        self.assertEqual(self._karar(self.BASE_LAT + 0.02, self.BASE_LON), "yaz")

    def test_mevcut_kayit_yoksa_her_sey_yazilir(self):
        near, far = ortak.yakinlik_indeksleri([], "Opet")
        self.assertFalse(
            ortak.karantinada_mi(near, far, "Opet", self.BASE_LAT, self.BASE_LON)
        )

    def test_farkli_marka_karantinaya_sokmaz(self):
        """Yakinlik marka icinde anlamlidir; Shell'in yanindaki Opet kopya degil."""
        near, far = self._indeksler()
        self.assertFalse(
            ortak.karantinada_mi(
                near, far, "Shell", self.BASE_LAT + 0.00074, self.BASE_LON
            )
        )


class KonumDogrulamaTest(unittest.TestCase):
    """Kaynagin il alani her zaman il degil.

    Canli olcum: Opet API'sinin 1.246 kaydindan 3'unde il alani bozuktu ve
    ucu de yazilsaydi kalici cop kayit uretecekti — hicbir il eslesmesine
    giremedikleri icin fiyat alamaz, sonsuza kadar `hidden` kalirlardi.
    Ikisi canliya sizdi ve elle temizlendi.

        il='TAYAKADIN YASSIOREN CADDE'  (cadde adi, ilce ARNAVUTKOY)
        il='CARSAMBA'                   (ilce adi il alaninda)
        il='ISTANBUL' ilce='MERKEZ'     (Istanbul'da MERKEZ ilcesi yok)
    """

    def test_gecerli_il_kabul_edilir(self):
        self.assertTrue(ortak.gecerli_konum("BOLU", "MERKEZ"))
        self.assertTrue(ortak.gecerli_konum("Edirne", "MERİÇ"))

    def test_cadde_adi_il_sayilmaz(self):
        self.assertFalse(ortak.gecerli_konum("TAYAKADIN YASSIÖREN CADDE", "ARNAVUTKÖY"))

    def test_ilce_adi_il_sayilmaz(self):
        self.assertFalse(ortak.gecerli_konum("ÇARŞAMBA", "BEŞİKTAŞ"))

    def test_istanbul_taninmayan_ilce_reddedilir(self):
        self.assertFalse(ortak.gecerli_konum("İstanbul", "MERKEZ"))

    def test_istanbul_gercek_ilcesi_kabul_edilir(self):
        self.assertTrue(ortak.gecerli_konum("İstanbul", "KADIKÖY"))

    def test_istanbul_ilce_listesi_bos_degil(self):
        """Liste bosalirsa TUM Istanbul kayitlari elenir — sessiz felaket."""
        self.assertGreater(len(ortak.ISTANBUL_ILCELERI), 30)
        self.assertIn(normalize_city("BEŞİKTAŞ"), ortak.ISTANBUL_ILCELERI)


class KaynakKaydiTest(unittest.TestCase):
    """Envanter kaynaklari dogru kumede olmali.

    `normalize_station_inventory_item` OFFICIAL_STATION_SOURCES'ta olmayan
    kaynagi sessizce None dondurur: bot calisir, binlerce kayit ceker ve
    HICBIRI yazilmaz. Fiyat kumesine karismasi ise istasyon kayitlarini
    fiyat yazma yoluna sokar.
    """

    @staticmethod
    def _botlar():
        import run_all_bots
        return [importlib.import_module(ad.removesuffix(".py")) for ad in run_all_bots.STATION_BOTS]

    def test_alti_markanin_da_envanter_botu_var(self):
        """Liste disinda kalan bot hic kosmaz; envanter sessizce bayatlar."""
        import config
        self.assertEqual(len(self._botlar()), len(config.VALID_BRANDS))

    def test_kaynaklar_envanter_kumesinde(self):
        from config import OFFICIAL_STATION_SOURCES
        for bot in self._botlar():
            self.assertIn(bot.SOURCE, OFFICIAL_STATION_SOURCES, bot.__name__)

    def test_kaynaklar_bolgesel_fiyat_kumesinde_degil(self):
        from config import OFFICIAL_REGIONAL_SOURCES
        for bot in self._botlar():
            self.assertNotIn(bot.SOURCE, OFFICIAL_REGIONAL_SOURCES, bot.__name__)


class SuzgecTest(unittest.TestCase):
    """Alti istasyon botunun ortak suzgeci."""

    def test_yalnizca_supheli_bozuk_ve_tekrar_kayitlar_elenir(self):
        def kayit(isim, enlem, **degisen):
            return {"istasyon_adi": isim, "il": "BOLU", "ilce": "MERKEZ", "adres": "A",
                    "enlem": enlem, "boylam": "30.0", **degisen}

        kaynak = [
            kayit("ayni", "40.0001"),          # ~11 m: mevcut istasyon
            kayit("supheli", "40.003"),        # ~330 m: karantina
            kayit("yeni", "40.02"),            # ~2 km: yeni istasyon
            kayit("YENI", "40.02"),            # kaynagin kendi kopyasi
            kayit("bozuk il", "40.05", il="CADDE"),
            kayit("konumsuz", ""),
        ]
        canli = [istasyon("a", 40.0, 30.0), istasyon("b", 40.05, 30.0, marka="Shell")]
        with contextlib.redirect_stdout(io.StringIO()):
            yazilacak, elenen = ortak.suzgecten_gecir(kaynak, "Opet", canli)
        self.assertEqual([(k["istasyon_adi"], k["enlem"]) for k in yazilacak], [("ayni", 40.0001), ("yeni", 40.02)])
        self.assertEqual(elenen, 2)


class KonumuTutanlarTest(unittest.TestCase):
    """Koordinati baska ile dusen kayit yazilmaz (canlida 6 kayit, 26 Aralik 2026)."""

    CANLI = [
        istasyon("bolu", 40.70, 31.60),
        istasyon("konya", 37.90, 32.50, il="KONYA"),
        istasyon("yanlis", 37.95, 32.50),  # il=BOLU, konumu Konya: ayiklanan kaydin bizdeki kopyasi
    ]

    def _tutanlar(self, *noktalar):
        kayitlar = [{"istasyon_adi": "X", "il": "Bolu", "enlem": e, "boylam": b} for e, b in noktalar]
        with contextlib.redirect_stdout(io.StringIO()):
            return [(k["enlem"], k["boylam"]) for k in ortak.konumu_tutanlar(kayitlar, "Opet", self.CANLI)]

    def test_baska_ilin_icindeki_kayit_ayiklanir_kendi_kopyasi_komsu_sayilmaz(self):
        self.assertEqual(self._tutanlar((37.95, 32.50), (40.71, 31.61)), [(40.71, 31.61)])

    def test_esikler_olculen_uclari_ayirir(self):
        """Canlida dogru kayitlarda oran en cok 3,8, yanlislarda en az 6 idi; 40 km altina hic bakilmaz."""
        # Bolu merkezinin guneyi (1 derece = 111,2 km): (kendi ilindeki en yakin km, oran, kalir mi)
        for km, oran, kalir in ((60, 3.8, True), (60, 6, False), (38, 10, True), (42, 10, False)):
            with self.subTest(km=km, oran=oran):
                enlem = 40.70 - km / 111.2
                canli = [istasyon("bolu", 40.70, 31.60),
                         istasyon("ankara", enlem - km / oran / 111.2, 31.60, il="ANKARA")]
                kayit = {"istasyon_adi": "X", "il": "Bolu", "enlem": enlem, "boylam": 31.60}
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(ortak.konumu_tutanlar([kayit], "Opet", canli), [kayit] if kalir else [])

    def test_yan_yana_baska_marka_komsu_sayilir(self):
        canli = [*self.CANLI, istasyon("shell", 40.205, 31.60, marka="Shell"), istasyon("ankara", 40.21, 31.62, il="ANKARA")]
        kayit = {"istasyon_adi": "X", "il": "Bolu", "enlem": 40.20, "boylam": 31.60}
        self.assertEqual(ortak.konumu_tutanlar([kayit], "Opet", canli), [kayit])

    def test_ilde_baska_istasyon_yoksa_karar_verilmez(self):
        kayit = {"il": "Kars", "enlem": 40.6, "boylam": 43.1}
        self.assertEqual(ortak.konumu_tutanlar([kayit], "Opet", self.CANLI), [kayit])


class ListeDenetimiTest(unittest.TestCase):
    """Listeden dusen istasyon iki hafta ust uste yoksa kapanmis sayilir."""

    def _denetle(self, canli, *, listede, yazma=True, kuru=False):
        istemci = unittest.mock.MagicMock()
        cikti = io.StringIO()
        ortam = {"FULLET_ALLOW_DB_WRITE": "1" if yazma else "0", "FULLET_DRY_RUN": "1" if kuru else "0"}
        with unittest.mock.patch.object(ortak, "supabase", istemci), unittest.mock.patch.dict("os.environ", ortam), \
                unittest.mock.patch.object(ortak, "create_system_alert") as self.alarm, \
                unittest.mock.patch.object(ortak, "resolve_system_alerts") as self.kapat, \
                contextlib.redirect_stdout(cikti):
            ortak.listeyi_denetle([e if isinstance(e, dict) else {"enlem": str(e), "boylam": "30.0"} for e in listede],
                                  "Opet", canli)
        guncelle = istemci.table.return_value.update
        idler = [c.args[1] for c in guncelle.return_value.in_.call_args_list]
        return list(zip([c.args[0] for c in guncelle.call_args_list], idler)), cikti.getvalue()

    @staticmethod
    def _gun_once(gun):
        return (datetime.now(timezone.utc) - timedelta(days=gun)).isoformat()

    def _dolu_liste(self, *ek):
        """20 istasyon listede; `ek` istasyonlar denetlenen durumdur."""
        return [istasyon(f"i{n}", 38 + n / 10, 30.0) for n in range(20)] + list(ek), [38 + n / 10 for n in range(20)]

    def test_ilk_hafta_yalniz_isaretlenir(self):
        canli, liste = self._dolu_liste(istasyon("yok", 41.5, 30.0))
        (degisen, idler), = self._denetle(canli, listede=liste)[0]
        self.assertEqual((list(degisen), idler), (["listede_yok_ilk"], ["yok"]))

    def test_ikinci_hafta_kapanir_alti_gun_dolmadan_kapanmaz(self):
        canli, liste = self._dolu_liste(istasyon("eski", 41.5, 30.0, yok_ilk=self._gun_once(7)),
                                        istasyon("yeni", 41.7, 30.0, yok_ilk=self._gun_once(5)))
        (degisen, idler), = self._denetle(canli, listede=liste)[0]
        self.assertEqual((list(degisen), idler), (["kapanma_tarihi"], ["eski"]))

    def test_listeye_donen_istasyon_acilir(self):
        canli, liste = self._dolu_liste(istasyon("donen", 41.5, 30.0, yok_ilk=self._gun_once(30), kapanma=self._gun_once(20)))
        yazilan, _ = self._denetle(canli, listede=[*liste, 41.505])  # ~550 m: eski kaydin koordinati kaba
        self.assertEqual(yazilan, [({"listede_yok_ilk": None, "kapanma_tarihi": None}, ["donen"])])

    def test_elle_gizlenen_istasyon_listede_olsa_da_acilmaz(self):
        canli, liste = self._dolu_liste(istasyon("elle", 41.5, 30.0, kapanma=self._gun_once(3)))
        self.assertEqual(self._denetle(canli, listede=[*liste, 41.5])[0], [])

    def test_konumu_bos_gelen_kayit_adiyla_listede_sayilir(self):
        canli, liste = self._dolu_liste(istasyon("Güney Petrol", 41.5, 30.0))
        konumsuz = {"istasyon_adi": "Güney  Petrol ", "il": "Bolu", "enlem": "", "boylam": None}
        self.assertEqual(self._denetle(canli, listede=[*liste, konumsuz])[0], [])

    def test_eksik_liste_kimseyi_isaretlemez(self):
        canli, liste = self._dolu_liste()
        yazilan, cikti = self._denetle(canli, listede=liste[:17])
        self.assertEqual(yazilan, [])
        self.assertIn("[WARN]", cikti)
        self.alarm.assert_called_once()
        self.kapat.assert_not_called()
        self._denetle(canli, listede=liste[:17], yazma=False)
        self.alarm.assert_not_called()

    def test_toplu_kapanma_alarm_acar_olagan_kosu_kapatir(self):
        for sayi, alarm in ((ortak.OLAGAN_KAPANMA, False), (ortak.OLAGAN_KAPANMA + 1, True)):
            with self.subTest(sayi=sayi):
                canli = [istasyon(f"i{n}", 36 + n / 50, 30.0) for n in range(200)]
                eski = [istasyon(f"e{n}", 41 + n / 50, 33.0, yok_ilk=self._gun_once(7)) for n in range(sayi)]
                (_, idler), = self._denetle(canli + eski, listede=[s["enlem"] for s in canli])[0]
                self.assertEqual(len(idler), sayi)
                self.assertEqual((self.alarm.called, self.kapat.called), (alarm, not alarm))

    def test_kapanmis_istasyonlar_listeyi_eksik_gostermez(self):
        kapali = [istasyon(f"k{n}", 41 + n / 10, 30.0, yok_ilk=self._gun_once(30), kapanma=self._gun_once(20)) for n in range(9)]
        canli, liste = self._dolu_liste(*kapali)
        yazilan, cikti = self._denetle(canli, listede=liste)
        self.assertEqual(yazilan, [])
        self.assertNotIn("[WARN]", cikti)

    def test_baska_marka_ve_yazma_kapaliyken_dokunulmaz(self):
        canli, liste = self._dolu_liste(istasyon("shell", 41.5, 30.0, marka="Shell"))
        self.assertEqual(self._denetle(canli, listede=liste)[0], [])
        canli, liste = self._dolu_liste(istasyon("yok", 41.5, 30.0))
        self.assertEqual(self._denetle(canli, listede=liste, yazma=False)[0], [])
        self.assertEqual(self._denetle(canli, listede=liste, kuru=True)[0], [])


class EnvanteriIsleTest(unittest.TestCase):
    def _isle(self, kayitlar, **degisen):
        with unittest.mock.patch.object(ortak, "_canli_istasyonlar", return_value=[]), \
                unittest.mock.patch.object(ortak, "save_station_inventory_to_supabase",
                                           return_value=SaveSummary(stations_touched=1)), \
                unittest.mock.patch.object(ortak, "listeyi_denetle", **degisen) as denetle, \
                contextlib.redirect_stdout(io.StringIO()):
            return ortak.envanteri_isle(kayitlar, "Opet", "opet_station_bot.py"), denetle.called

    KAYIT = {"istasyon_adi": "A", "il": "BOLU", "ilce": "MERKEZ", "adres": "A", "enlem": 40.7, "boylam": 31.6}

    def test_basarili_kosu(self):
        self.assertEqual(self._isle([self.KAYIT]), (0, True))

    def test_bos_kaynak_hata_doner_ve_kimseyi_isaretlemez(self):
        self.assertEqual(self._isle([]), (1, False))

    def test_isaretler_yazilamazsa_kosu_kirmizi(self):
        self.assertEqual(self._isle([self.KAYIT], side_effect=RuntimeError("x"))[0], 1)

    def test_karantinadaki_kayit_listede_sayilir_yanlis_ildeki_sayilmaz(self):
        canli = [istasyon("bolu", 40.70, 31.60, marka="Shell"), istasyon("konya", 37.90, 32.50, il="KONYA", marka="Shell"),
                 istasyon("a", 40.75, 31.60), istasyon("b", 37.95, 32.50)]
        karantinalik = {**self.KAYIT, "istasyon_adi": "A", "enlem": 40.753}  # ~330 m
        yanlis_ilde = {**self.KAYIT, "istasyon_adi": "B", "enlem": 37.95, "boylam": 32.50}
        with unittest.mock.patch.object(ortak, "_canli_istasyonlar", return_value=canli), \
                unittest.mock.patch.object(ortak, "save_station_inventory_to_supabase",
                                           return_value=SaveSummary(stations_touched=1)) as yaz, \
                unittest.mock.patch.object(ortak, "listeyi_denetle") as denetle, \
                contextlib.redirect_stdout(io.StringIO()):
            ortak.envanteri_isle([karantinalik, yanlis_ilde], "Opet", "opet_station_bot.py")
        self.assertEqual(yaz.call_args.args[0], [])
        self.assertEqual([kayit["istasyon_adi"] for kayit in denetle.call_args.args[0]], ["A"])


class CanliIstasyonlarTest(unittest.TestCase):
    def test_yalniz_aktifler_ve_kuralin_okudugu_kolonlar_istenir(self):
        istemci = unittest.mock.MagicMock()
        satirlar = [istasyon("a", 40.0, 30.0), istasyon("konumsuz", None, None)]
        with unittest.mock.patch.object(ortak, "supabase", istemci), \
                unittest.mock.patch.object(ortak, "tum_satirlar", side_effect=lambda sorgu: (sorgu(), satirlar)[1]):
            self.assertEqual([satir["id"] for satir in ortak._canli_istasyonlar()], ["a"])
        sec = istemci.table.return_value.select
        self.assertEqual(set(sec.call_args.args[0].split(",")), set(satirlar[0]))
        sec.return_value.eq.assert_called_once_with("aktif", True)


if __name__ == "__main__":
    unittest.main()
