import contextlib
import io
import json
import re
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import yedek_kosu as y
from is_akisi_metni import is_blogu, oku

SIMDI = datetime(2026, 12, 23, 22, 5, tzinfo=timezone.utc)
FIYAT = "0 4,10,16,22 * * *"


def _kosu(dakika_once=45, **degisen):
    baslangic = SIMDI - timedelta(minutes=dakika_once)
    return {"event": "workflow_dispatch", "head_branch": "main", "display_title": "Otopilot prices",
            "status": "completed", "conclusion": "success", "html_url": "https://github.com/o/r/1",
            "created_at": baslangic.strftime("%Y-%m-%dT%H:%M:%SZ"), **degisen}


class KarsilayanKosuTest(unittest.TestCase):
    def _karsilar(self, *kosular, zamanlama=FIYAT):
        return any(map(y.isi_yapti, y.baslatilan_kosular(kosular, zamanlama, SIMDI)))

    def test_basarili_ya_da_suren_kosu_karsilar(self):
        self.assertTrue(self._karsilar(_kosu()))
        for durum in ("in_progress", "queued"):
            self.assertTrue(self._karsilar(_kosu(status=durum, conclusion=None)), durum)

    def test_isi_yapmamis_kosu_karsilamaz(self):
        for ad, degisen in {
            "düştü": {"conclusion": "failure"},
            "iptal": {"conclusion": "cancelled"},
            "başka mod": {"display_title": "Otopilot news"},
            "dry-run": {"display_title": "Otopilot prices (dry-run)"},
            "yedek": {"event": "schedule"},
            "başka dal": {"head_branch": "deneme"},
        }.items():
            with self.subTest(ad):
                self.assertFalse(self._karsilar(_kosu(**degisen)))
        self.assertFalse(self._karsilar())

    def test_dusenden_sonraki_basarili_kosu_bulunur(self):
        self.assertTrue(self._karsilar(_kosu(10, conclusion="failure"), _kosu(40)))

    def test_onceki_dilimin_kosusu_sayilmaz(self):
        # 22:00 yedeği için önceki dilim 15:20'dir: en erken 6 sa 40 dk önce.
        self.assertTrue(self._karsilar(_kosu(5 * 60 + 59)))
        self.assertFalse(self._karsilar(_kosu(6 * 60 + 40)))

    def test_dusen_kosu_da_baslatilmis_sayilir(self):
        # Zamanlayıcı çalışıyor; işi yedek yapar ama zamanlayıcı alarmı açılmaz.
        [kosu] = y.baslatilan_kosular([_kosu(conclusion="failure")], FIYAT, SIMDI)
        self.assertFalse(y.isi_yapti(kosu))

    def test_geriye_bakis_onceki_dilime_uzanmaz(self):
        aralik = {"prices": timedelta(hours=6, minutes=40), "news": timedelta(hours=12, minutes=40),
                  "stations": timedelta(days=7)}
        for mod, bakis in y.YEDEKLER.values():
            self.assertLess(bakis, aralik[mod])


class MainTest(unittest.TestCase):
    def _cikti(self, kosular):
        cikti = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO(json.dumps({"workflow_runs": kosular}))), \
                contextlib.redirect_stdout(cikti), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(y.main(["karar", "--zamanlama", FIYAT]), 0)
        return cikti.getvalue()

    def test_yalnizca_github_output_satiri_basilir(self):
        simdi = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        dustu = _kosu(created_at=simdi, conclusion="failure")
        self.assertEqual(self._cikti([]), "gerekli=evet\nbaslatildi=hayir\n")
        self.assertEqual(self._cikti([dustu]), "gerekli=evet\nbaslatildi=evet\n")
        self.assertEqual(self._cikti([_kosu(created_at=simdi)]), "gerekli=hayir\nbaslatildi=evet\n")


class AlarmTest(unittest.TestCase):
    def _guncelle(self, baslatildi):
        acilan, kapanan = [], []
        y.alarmi_guncelle(baslatildi, "https://github.com/o/r/1",
                          lambda **a: acilan.append(a), lambda **a: kapanan.append(a))
        return acilan, kapanan

    def test_kimlikler_degismez(self):
        # system_alerts'te açık alarm (source, title) ile bulunur: değişirse kapanmaz.
        self.assertEqual((y.KAYNAK, y.BASLIK), ("zamanlayici", "Otopilot zamanında başlatılamadı"))

    def test_supabase_baslatmadiysa_acilir(self):
        [alarm], kapanan = self._guncelle(False)
        self.assertEqual((alarm["severity"], alarm["source"], alarm["title"], kapanan),
                         ("warning", y.KAYNAK, y.BASLIK, []))

    def test_baslattiysa_kapanir(self):
        self.assertEqual(self._guncelle(True), ([], [{"source": y.KAYNAK, "title": y.BASLIK}]))


class SozlesmeTest(unittest.TestCase):
    """Saatler üç yerde yazılı: iş akışı, bu modül ve migration."""

    def test_is_akisi_saatleri(self):
        metin = oku("otopilot.yml")
        self.assertEqual(set(re.findall(r'- cron: "([^"]+)"', metin)), set(y.YEDEKLER))
        cozulen = re.findall(
            r'github\.event\.schedule \}\}" = "([^"]+)" \]; then\n\s+MODE="(\w+)"', metin)
        self.assertEqual(dict(cozulen), {z: mod for z, (mod, _) in y.YEDEKLER.items()})

    def test_kosu_basligi(self):
        self.assertIn("format('Otopilot {0}{1}', inputs.mode, "
                      "inputs.dry_run == '1' && ' (dry-run)' || '')", oku("otopilot.yml"))
        self.assertEqual(y.kosu_basligi("prices"), "Otopilot prices")

    def test_karar_verilemezse_kosu_yapilir(self):
        blok = is_blogu(oku("otopilot.yml"), "scrape")
        self.assertIn("if: ${{ !cancelled() && needs.yedek.outputs.gerekli != 'hayir' }}", blok)

    def test_alarm_adimi_bilinmeyen_durumda_kosmaz(self):
        blok = is_blogu(oku("otopilot.yml"), "scrape")
        self.assertIn("needs.yedek.outputs.baslatildi != ''", blok)
        self.assertIn("github.event_name == 'workflow_dispatch' && 'evet' || needs.yedek.outputs.baslatildi", blok)

    def test_supabase_kirk_dakika_once_baslatir(self):
        # Ada göre sıralı: aynı işi sonradan değiştiren migration geçerlidir.
        yollar = sorted(Path(__file__).parents[1].glob("supabase/migrations/*.sql"))
        isler = dict((mod, saat) for yol in yollar for saat, mod in re.findall(
            r"cron\.schedule\('[^']+', '([^']+)', \$\$SELECT private\.otopilot_tetikle\('(\w+)'\)",
            yol.read_text(encoding="utf-8")))

        def dakikalar(cron):
            dakika, saatler, *gun = cron.split()
            return [int(s) * 60 + int(dakika) for s in saatler.split(",")], gun

        self.assertEqual(set(isler), {mod for mod, _ in y.YEDEKLER.values()})
        for zamanlama, (mod, _) in y.YEDEKLER.items():
            (yedek, gun), (asil, asil_gun) = dakikalar(zamanlama), dakikalar(isler[mod])
            self.assertEqual([a + 40 for a in asil], yedek, mod)
            self.assertEqual(gun, asil_gun)


if __name__ == "__main__":
    unittest.main()
