"""Envanter yazma yolu: kaynaktaki istasyon hangi kayda yazılır?

Üretimdeki arıza: aynı şirketin aynı ilçedeki iki istasyonu ad eşleşmesiyle tek
kayda düşüyor, `unique_isim_ilce_adres` kısıtı bütün partiyi reddediyor, koşu yine de
"success" görünüyordu. Opet envanteri Ağustos-Aralık 2026 arasında hiç yazılamadı.
"""

import contextlib
import io
import unittest
import unittest.mock
from types import SimpleNamespace

import database_writes
import db_utils
import matching

KAYNAK = "api.opet.com.tr/api/stations/v2"
# Boylamda 0,01 derece bu enlemde yaklaşık 850 m.
ENLEM, BOYLAM = 40.0, 30.0


class _Tablo:
    """`istasyonlar` tablosunun kısıtını da uygulayan bellek içi sahtesi."""

    def __init__(self, satirlar):
        self.satirlar = {s["id"]: dict(s) for s in satirlar}

    def table(self, _ad):
        return _Sorgu(self)

    def yaz(self, satirlar):
        yeni = {k: dict(v) for k, v in self.satirlar.items()}
        for satir in satirlar:
            kimlik = satir.get("id") or f"yeni-{len(yeni)}"
            yeni[kimlik] = {**yeni.get(kimlik, {}), **satir, "id": kimlik}
        # Kısıt NULLS NOT DISTINCT: iki boş adres de eşit sayılır.
        dortlu = [(s["isim"], s["il"], s["ilce"], s["adres"]) for s in yeni.values()]
        if len(set(dortlu)) != len(dortlu):
            raise RuntimeError("duplicate key value violates unique constraint unique_isim_ilce_adres")
        self.satirlar = yeni


class _Sorgu:
    def __init__(self, tablo):
        self.tablo = tablo
        self.marka = None
        self.yazilacak = None

    def select(self, *_):
        return self

    def eq(self, _alan, deger):
        self.marka = deger
        return self

    def order(self, *_):
        return self

    def range(self, *_):
        return self

    def upsert(self, satirlar, on_conflict):
        assert on_conflict == "id"
        self.yazilacak = satirlar
        return self

    def insert(self, satirlar):
        self.yazilacak = satirlar
        return self

    def execute(self):
        if self.yazilacak is not None:
            self.tablo.yaz(self.yazilacak)
            return SimpleNamespace(data=[])
        return SimpleNamespace(data=[s for s in self.tablo.satirlar.values() if s["marka"] == self.marka])


def _istasyon(isim="ŞİRKET PETROL", adres="A", boylam=BOYLAM, **degisen):
    return {"marka": "Opet", "isim": isim, "il": "BOLU", "ilce": "MERKEZ", "adres": adres,
            "enlem": ENLEM, "boylam": boylam, "veri_kaynagi": KAYNAK, **degisen}


class EnvanterYazmaTest(unittest.TestCase):
    def _kaydet(self, canli, kaynak):
        tablo = _Tablo(canli)
        cikti = io.StringIO()
        yama = unittest.mock.patch.object
        with yama(db_utils, "supabase", tablo), yama(database_writes, "supabase", tablo), \
                yama(matching, "supabase", tablo), yama(db_utils, "is_dry_run", return_value=False), \
                yama(db_utils, "is_write_allowed", return_value=True), contextlib.redirect_stdout(cikti):
            ozet = db_utils.save_station_inventory_to_supabase(kaynak, default_brand="Opet")
            kod = db_utils.finish_bot_run("opet_station_bot.py", scraped=len(kaynak), summary=ozet)
        return tablo.satirlar, ozet, kod

    def test_ayni_adli_iki_istasyon_kendi_kaydina_yazilir(self):
        """Opet vakası: aynı şirket, aynı ilçe, 8,5 km arayla iki istasyon."""
        canli = [_istasyon(id="dogu", adres="Eski doğu", boylam=BOYLAM + 0.1),
                 _istasyon(id="bati", adres="Eski batı")]
        kaynak = [_istasyon(adres="Yeni batı"), _istasyon(adres="Yeni doğu", boylam=BOYLAM + 0.1)]
        satirlar, ozet, kod = self._kaydet(canli, kaynak)
        self.assertEqual((ozet.write_errors, kod), (0, 0))
        self.assertEqual({k: s["adres"] for k, s in satirlar.items()},
                         {"dogu": "Yeni doğu", "bati": "Yeni batı"})

    def test_uzaktaki_adas_yeni_istasyondur(self):
        satirlar, _, _ = self._kaydet([_istasyon(id="a")], [_istasyon(adres="B", boylam=BOYLAM + 0.1)])
        self.assertEqual(satirlar["a"]["boylam"], BOYLAM)
        self.assertEqual(len(satirlar), 2)

    def test_yakindaki_adas_ayni_istasyondur(self):
        """Konumu 75 m'den fazla ama 1 km'den az düzelen kayıt adıyla bulunur."""
        satirlar, _, _ = self._kaydet([_istasyon(id="a")], [_istasyon(boylam=BOYLAM + 0.005)])
        self.assertEqual({k: s["boylam"] for k, s in satirlar.items()}, {"a": BOYLAM + 0.005})

    def test_konumu_uzaga_duzelen_kayit_adresiyle_bulunur(self):
        """Yeni istasyon sayılsaydı kısıt bütün partiyi (öbür yeni istasyonu da) reddederdi."""
        kaynak = [_istasyon(boylam=BOYLAM + 0.1), _istasyon("BAŞKA PETROL", "C", BOYLAM + 0.3)]
        satirlar, ozet, kod = self._kaydet([_istasyon(id="a")], kaynak)
        self.assertEqual((ozet.write_errors, kod, len(satirlar)), (0, 0, 2))
        self.assertEqual(satirlar["a"]["boylam"], BOYLAM + 0.1)

    def test_adresi_bos_uzak_adas_kaydi_tasimaz_kosuyu_dusurur(self):
        """Aynı istasyon olduğu bilinemez: tahminle taşınmaz, kısıt reddeder ve bot alarm açar."""
        satirlar, ozet, kod = self._kaydet(
            [_istasyon(id="a", adres=None)], [_istasyon(adres="", boylam=BOYLAM + 0.1)])
        self.assertEqual({k: s["boylam"] for k, s in satirlar.items()}, {"a": BOYLAM})
        self.assertEqual((ozet.write_errors, kod), (1, 1))

    def test_bos_alan_bilineni_silmez(self):
        satirlar, _, _ = self._kaydet([_istasyon(id="a")], [_istasyon(adres="", ilce="")])
        self.assertEqual((satirlar["a"]["adres"], satirlar["a"]["ilce"]), ("A", "MERKEZ"))

    def test_kaynagin_yakin_kopyasi_tek_istasyon_olur(self):
        """Aynı istasyon kaynakta ~40 m arayla iki kez, farklı adresle."""
        satirlar, _, _ = self._kaydet([], [_istasyon(), _istasyon(adres="B", boylam=BOYLAM + 0.0005)])
        self.assertEqual(len(satirlar), 1)

    def test_konumsuz_kayit_adiyla_bulunur(self):
        satirlar, _, _ = self._kaydet([_istasyon(id="a", enlem=None, boylam=None)], [_istasyon()])
        self.assertEqual({k: s["boylam"] for k, s in satirlar.items()}, {"a": BOYLAM})

    def test_konumla_eslenen_kayit_adasina_verilmez(self):
        """İkinci istasyon ilk istasyonun kaydını adıyla kapamamalı, sıra ne olursa olsun."""
        ilk, ikinci = _istasyon(), _istasyon(adres="B", boylam=BOYLAM + 0.005)
        for kaynak in ([ilk, ikinci], [ikinci, ilk]):
            satirlar, ozet, _ = self._kaydet([_istasyon(id="a")], kaynak)
            self.assertEqual(ozet.write_errors, 0)
            self.assertEqual((satirlar["a"]["adres"], len(satirlar)), ("A", 2))

    def test_reddedilen_parti_kosuyu_basarisiz_yapar(self):
        canli = [_istasyon(id="a", marka="Shell")]  # kısıt markaya bakmaz
        satirlar, ozet, kod = self._kaydet(canli, [_istasyon()])
        self.assertEqual((ozet.stations_touched, ozet.write_errors, kod), (0, 1, 1))
        self.assertEqual(satirlar, {"a": canli[0]})


if __name__ == "__main__":
    unittest.main()
