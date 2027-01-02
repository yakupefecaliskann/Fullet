import os
import tempfile
import unittest
import unittest.mock
from datetime import date

import epdk_sayfa as s

BAS, BIT = date(2026, 12, 12), date(2027, 1, 2)
F = "sorguForm"


def _secim(ad, *degerler):
    return f'<select id="{ad}" name="{ad}">' + "".join(f'<option value="{d}">{d}</option>' for d in degerler) + "</select>"


def _tr_lpg(i, il="ANKARA", unvan="X &amp; Y A.Ş."):
    return f'<tr data-ri="{i}">' + "".join(f"<td>{h}</td>" for h in (il, unvan, "Otogaz", "48.1", "03.12.2026")) + "</tr>"


SAYFA = (
    f'<form id="{F}"><input type="hidden" name="{F}" value="{F}" />'
    f'<input id="a" name="{F}:t1" type="text" size="10" aria-required="true" />'
    f'<input name="{F}:m_focus" type="text" autocomplete="off" />' + _secim(f"{F}:m", "Tümü", "OPET", "SHELL")
    + f'<input id="b" name="{F}:t2" type="text" size="10" aria-required="true" />'
    + _secim(f"{F}:b", "Tümü", "ADANA", "ANKARA") + _secim(f"{F}:y", "Tümü", "Motorin")
    + f'<button id="x" name="{F}:sor" type="submit"><span>Sorgula</span></button>'
    f'<button id="z" name="{F}:indir" type="submit"><span>Raporu İndir</span></button>'
    '<input type="hidden" name="javax.faces.ViewState" value="ilk&amp;durum" /></form>'
)


def _tr(i, il="ANKARA", marka="SHELL", yakit="Motorin", fiyat="85.5", tarih="01.01.2027"):
    return f'<tr data-ri="{i}" role="row">' + "".join(
        f'<td role="gridcell">{h}</td>' for h in (tarih, il, marka, yakit, fiyat)) + "</tr>"


def setUpModule():
    yama = unittest.mock.patch.object(s, "ISTEK_ARASI_SN", 0)
    yama.start()
    unittest.addModuleCleanup(yama.stop)


class SahteOturum:
    """Sitenin davranışı: sorgu ilk 10 satırı ve toplamı, sayfalama istenen 10 satırı verir."""

    def __init__(self, satirlar, toplam=None, sayfa=SAYFA):
        self.satirlar, self.toplam, self.sayfa = satirlar, len(satirlar) if toplam is None else toplam, sayfa
        self.istekler = []

    def _yanit(self, metin):
        return unittest.mock.Mock(text=metin, status_code=200)

    def get(self, adres, **_):
        return self._yanit(self.sayfa)

    def post(self, adres, data, **_):
        self.istekler.append(data)
        ilk = int(data.get(f"{s.TABLO}_first", 0))
        bas = "" if f"{s.TABLO}_first" in data else f"(Toplam Kayıt Sayısı: {self.toplam}) "
        durum = f'<update id="j:javax.faces.ViewState:0"><![CDATA[durum{len(self.istekler)}]]></update>'
        return self._yanit(bas + "".join(self.satirlar[ilk:ilk + 10]) + durum)


class SorgulaTest(unittest.TestCase):
    def _sor(self, oturum, **ek):
        return s.sorgula("SHELL", "Motorin", BAS, BIT, oturum=oturum, **ek)

    def test_butun_sayfalar_okunur_ve_servis_alanlarina_cevrilir(self):
        oturum = SahteOturum([_tr(i, il=f"IL{i}") for i in range(25)])
        satirlar = self._sor(oturum)
        self.assertEqual([x["Il"] for x in satirlar], [f"IL{i}" for i in range(25)])
        self.assertEqual(satirlar[0], {"Tarih": "2027-01-01", "Il": "IL0", "FirmaMarkasi": "SHELL",
                                       "YakitTipi": "Motorin", "Fiyat": "85.5"})
        self.assertEqual([x.get(f"{s.TABLO}_first") for x in oturum.istekler], [None, "10", "20"])

    def test_istek_dogru_alanlarla_ve_son_durumla_gider(self):
        oturum = SahteOturum([_tr(i) for i in range(11)])
        self._sor(oturum)
        ilk, ikinci = oturum.istekler
        self.assertEqual({k: ilk[f"{F}:{k}"] for k in ("t1", "t2", "m", "b", "y")},
                         {"t1": "12.12.2026", "t2": "02.01.2027", "m": "SHELL", "b": "Tümü", "y": "Motorin"})
        self.assertEqual(ilk["javax.faces.source"], f"{F}:sor")
        self.assertEqual((ilk["javax.faces.ViewState"], ikinci["javax.faces.ViewState"]), ("ilk&durum", "durum1"))

    def test_eksik_ya_da_yabanci_liste_kabul_edilmez(self):
        for ad, oturum in {
            "eksik": SahteOturum([_tr(i) for i in range(12)], toplam=30),
            "başka marka": SahteOturum([_tr(0, marka="OPET")]),
            "başka yakıt": SahteOturum([_tr(0, yakit="Gazyağı")]),
            "sütun": SahteOturum(['<tr data-ri="0"><td>01.01.2027</td></tr>']),
        }.items():
            with self.subTest(ad), self.assertRaises(ValueError):
                self._sor(oturum)

    def test_lpg_raporunda_dagitici_unvanla_bulunur_lisans_numarasiyla_sorulur(self):
        sayfa = (SAYFA.replace('<option value="SHELL">SHELL<', '<option value="LPG-DAĞ/1">X &amp; Y A.Ş.<')
                 .replace("Motorin", "Otogaz"))
        oturum = SahteOturum([_tr_lpg(0)], sayfa=sayfa)
        satir, = s.sorgula("X & Y A.Ş.", "Otogaz", BAS, BIT, rapor=s.LPG, oturum=oturum)
        self.assertEqual(satir, {"Il": "ANKARA", "FirmaMarkasi": "X & Y A.Ş.", "YakitTipi": "Otogaz",
                                 "Fiyat": "48.1", "Tarih": "2026-12-03"})
        self.assertEqual(oturum.istekler[0][f"{F}:m"], "LPG-DAĞ/1")

    def test_kayit_yoksa_bos_doner(self):
        self.assertEqual(self._sor(SahteOturum([])), [])

    def test_degisen_form_hata_verir(self):
        for eski, yeni in ((">Sorgula<", ">Ara<"), ("SHELL", "BASKA"), ('aria-required="true"', ""),
                           ("javax.faces.ViewState", "baska")):
            with self.subTest(eski), self.assertRaises(ValueError):
                self._sor(SahteOturum([_tr(0)], sayfa=SAYFA.replace(eski, yeni)))

    def test_sure_dolunca_yarim_liste_kullanilmaz(self):
        kalan = iter([False, False, True])
        with self.assertRaises(s.SureDoldu):
            self._sor(SahteOturum([_tr(i) for i in range(25)]), sure_doldu=lambda: next(kalan))


class EnYenileriOkuTest(unittest.TestCase):
    def _oku(self, bildirimler, baslangic=BAS):
        """`bildirimler`: bölge adı → gün listesi. (satırlar, sorulan aralıklar) döner."""
        araliklar = []

        def sor(marka, yakit, bas, bit, *_):
            araliklar.append((bas, bit))
            return [{"Il": il, "Tarih": gun.isoformat()} for il, gunler in bildirimler.items()
                    for gun in gunler if bas <= gun <= bit]

        return s.en_yenileri_oku("SHELL", "Motorin", baslangic, BIT, bool, s.AKARYAKIT, None, sor), araliklar

    def test_butun_bolgeler_bulununca_eski_gunler_sorulmaz(self):
        satirlar, araliklar = self._oku({f"IL{i}": [BIT, date(2026, 12, 20)] for i in range(s.BOLGE_SAYISI)})
        self.assertEqual((len(satirlar), araliklar), (s.BOLGE_SAYISI, [(date(2027, 1, 1), BIT)]))

    def test_eksik_bolge_icin_geriye_gidilir_ayni_gun_iki_kez_sorulmaz(self):
        iller = {f"IL{i}": [BIT] for i in range(s.BOLGE_SAYISI - 1)}
        satirlar, araliklar = self._oku({**iller, "VAN": [date(2026, 12, 25)]})
        self.assertEqual(len(satirlar), s.BOLGE_SAYISI)
        self.assertEqual(araliklar, [(date(2027, 1, 1), BIT), (date(2026, 12, 29), date(2026, 12, 31)),
                                     (date(2026, 12, 23), date(2026, 12, 28))])

    def test_hic_bulunmayan_bolgede_baslangicta_durulur(self):
        _, araliklar = self._oku({})
        self.assertEqual(araliklar[-1], (BAS, date(2026, 12, 22)))
        self.assertEqual(sum((bit - bas).days + 1 for bas, bit in araliklar), (BIT - BAS).days + 1)


class BildirimleriOkuTest(unittest.TestCase):
    def setUp(self):
        klasor = tempfile.TemporaryDirectory()
        self.addCleanup(klasor.cleanup)
        yama = unittest.mock.patch.object(s.tempfile, "gettempdir", return_value=klasor.name)
        yama.start()
        self.addCleanup(yama.stop)

    def _oku(self, hatalar):
        """`hatalar`: (marka, yakıt) → istisna. (satırlar, sorulan sorgular) döner."""
        sorulan = []

        def oku(marka, yakit, *_):
            sorulan.append((marka, yakit))
            if (marka, yakit) in hatalar:
                raise hatalar[(marka, yakit)]
            return [{"FirmaMarkasi": marka, "YakitTipi": yakit}]

        with unittest.mock.patch("builtins.print"):
            satirlar = s.bildirimleri_oku(["SHELL", "OPET"], ["Benzin", "Motorin"], BAS, BIT, oku=oku)
        return [tuple(x.values()) for x in satirlar], sorulan

    def test_dusen_sorgu_oburlerini_durdurmaz(self):
        satirlar, sorulan = self._oku({("SHELL", "Motorin"): ConnectionError("503")})
        self.assertEqual(satirlar, [("SHELL", "Benzin"), ("OPET", "Benzin"), ("OPET", "Motorin")])
        self.assertEqual(len(sorulan), 4)

    def test_ret_kalan_sorgulari_ve_sonraki_sureci_durdurur(self):
        ret = {("SHELL", "Motorin"): s.ErisimReddi("HTTP 418")}
        self.assertEqual(self._oku(ret), ([("SHELL", "Benzin")], [("SHELL", "Benzin"), ("SHELL", "Motorin")]))
        self.assertEqual(self._oku({}), ([], []))

    def test_eski_ret_yeniden_denemeyi_engellemez(self):
        self._oku({("SHELL", "Benzin"): s.ErisimReddi("HTTP 418")})
        eski = s.time.time() - s.RED_SURESI_SN - 1
        os.utime(s._red_kaydi(), (eski, eski))
        self.assertEqual(len(self._oku({})[0]), 4)

    def test_sure_dolunca_kalan_sorulmaz(self):
        self.assertEqual(len(self._oku({("SHELL", "Benzin"): s.SureDoldu("süre doldu")})[1]), 1)


if __name__ == "__main__":
    unittest.main()
