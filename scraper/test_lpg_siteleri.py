import contextlib
import io
import unittest
import unittest.mock
from datetime import datetime, timedelta

import aytemiz_arsiv as a
import lpg_siteleri as l
from http_utils import ErisimReddi

BUGUN = datetime.now(a.TSI).date()


def _yanit(metin="", veri=None, kod=200):
    return unittest.mock.Mock(text=metin, status_code=kod, json=lambda: veri)


class BolgeTest(unittest.TestCase):
    def test_istanbul_ilcenin_yakasina_gider(self):
        self.assertEqual([l.bolge_kodu("ISTANBUL ", ilce) for ilce in ("Kadıköy", "Şişli", "İstanbul / Avrupa")],
                         ["341", "342", None])
        self.assertEqual((l.bolge_kodu("K.MARAS ", "Afşin"), l.bolge_kodu("AFYON ", "")), ("46", "03"))


class AytemizTest(unittest.TestCase):
    def _oku(self, gunler, kod=200):
        sayfa = ("<select name=x id=ContentPlaceHolder1_C002_ddlLpg style=display:none>"
                 + "".join(f'<option value="{gun}">x</option>' for gun in gunler) + "</select>"
                 '<select id=ContentPlaceHolder1_C002_selCities><option value="">İl Se&#231;iniz '
                 "<option value=6>ANKARA <option value=34>ISTANBUL </select>")
        veri = {"6": [{"City": "Ankara", "County": "Akyurt", "Price1": 78.5, "Price10": 46.71},
                      {"City": "Ankara", "County": "Ayaş", "Price1": 78.5, "Price10": 0.0}],
                "34": [{"City": "Istanbul", "County": "Kadıköy", "Price10": 46.42},
                       {"City": "Istanbul", "County": "Şişli", "Price10": 46.71}]}
        istenen = []

        def get(adres, params=None, **_):
            if params is None:
                return _yanit(sayfa)
            istenen.append(params["date"])
            return _yanit(veri=veri[params["cityId"]], kod=kod)

        with unittest.mock.patch.object(a, "OTURUM", unittest.mock.Mock(get=get)):
            return l.aytemiz(), istenen

    def test_en_yeni_gunun_lpgsi_okunur_gelecek_gun_atlanir(self):
        dun = BUGUN - timedelta(days=1)
        fiyatlar, istenen = self._oku([BUGUN + timedelta(days=1), dun, dun - timedelta(days=8)])
        self.assertEqual(fiyatlar, {"06": 46.71, "341": 46.42, "342": 46.71})
        self.assertEqual(set(istenen), {dun.isoformat()})

    def test_birakilmis_liste_ve_ret_hata_verir(self):
        with self.assertRaises(ValueError):
            self._oku([BUGUN - a.MAX_LISTE_YASI - timedelta(days=1)])
        with self.assertRaises(ErisimReddi):
            self._oku([BUGUN], kod=403)


class MilangazTest(unittest.TestCase):
    def test_otogaz_urunu_ve_istanbulun_yakalari(self):
        sayfa = ('<select name="il" id="iller"><option value="" selected disabled>Seçiniz</option>'
                 '<option value="06" >ANKARA</option><option value="34" >İSTANBUL-ANADOLU</option>'
                 '<option value="134" >İSTANBUL-AVRUPA</option></select>')
        fiyat = {"06": 47.5, "34": 46.070000000000000284, "134": 47.43}

        def post(_, data, **__):
            return _yanit(veri=[{"productName": "TÜP 12 KG", "price": {"value": 900}},
                                {"productName": "OTOGAZ LPG", "price": {"value": fiyat[data["city_code"]]}}])

        with unittest.mock.patch.object(l, "_OTURUM", unittest.mock.Mock(get=lambda *_, **__: _yanit(sayfa), post=post)):
            self.assertEqual(l.milangaz(), {"06": 47.5, "341": 46.07, "342": 47.43})


class OkuTest(unittest.TestCase):
    def test_dusen_site_oburlerini_durdurmaz(self):
        def dusuk():
            raise ConnectionError("503")

        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(l.oku({"Shell": dusuk, "Aytemiz": lambda: {"06": 46.7}}), {"06": {"Aytemiz": 46.7}})


if __name__ == "__main__":
    unittest.main()
