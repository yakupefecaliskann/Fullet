import contextlib
import io
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

import news_bot

RSS = """<rss><channel><item><title>Benzine zam geldi - Örnek Haber</title>
<link>https://ornek.test/1</link><source>Örnek Haber</source>
<pubDate>Wed, 23 Dec 2026 08:00:00 GMT</pubDate></item></channel></rss>""".encode()


class GeciciHataTest(unittest.TestCase):
    """Google News ara sıra 503 döndürüyor (21 ve 22 Aralık 2026)."""

    def _calistir(self, durumlar):
        class Sunucu(BaseHTTPRequestHandler):
            def do_GET(self):
                durum = durumlar.pop(0)
                self.send_response(durum)
                self.send_header("Content-Length", str(len(RSS) if durum == 200 else 0))
                self.end_headers()
                if durum == 200:
                    self.wfile.write(RSS)

            def log_message(self, *_):
                pass

        sunucu = HTTPServer(("127.0.0.1", 0), Sunucu)
        self.addCleanup(sunucu.server_close)
        self.addCleanup(sunucu.shutdown)
        threading.Thread(target=sunucu.serve_forever, daemon=True).start()
        with mock.patch.object(news_bot, "RSS_URL", f"http://127.0.0.1:{sunucu.server_port}/?q={{sorgu}}"), \
                contextlib.redirect_stdout(io.StringIO()):
            return news_bot.scrape_fuel_news()

    def test_503ten_sonra_yeniden_denenir(self):
        self.assertEqual(self._calistir([503, 200, 200, 200]), [{
            "baslik": "Benzine zam geldi", "link": "https://ornek.test/1",
            "kaynak": "Örnek Haber", "tarih": "2026-12-23T08:00:00+00:00",
        }])

    def test_kalici_hata_bos_doner(self):
        self.assertEqual(self._calistir([404]), [])

    def test_ek_arama_duserse_genel_arama_yazilir(self):
        self.assertEqual(len(self._calistir([200, 404, 404])), 1)


class GenisTaramaTest(unittest.TestCase):
    def test_ek_sonuclardan_yalniz_beklenti_bildirenler_alinir(self):
        def rss(*basliklar):
            return mock.Mock(content=("<rss><channel>" + "".join(
                f"<item><title>{b} - Yayın</title><link>{b}</link><source>Yayın</source></item>" for b in basliklar
            ) + "</channel></rss>").encode())

        genel = [f"Akaryakıt fiyatları {n}" for n in range(news_bot.GENEL_BASLIK)]
        yanitlar = [
            rss(*genel, "Güncel fiyatlar", "Benzine zam bekleniyor"),
            rss("Motorine indirim geliyor", "Benzine zam bekleniyor"),
            rss("Motorine zam geldi", "Motorine zam gelecek mi?"),
        ]
        with mock.patch.object(news_bot.HTTP, "get", side_effect=yanitlar), contextlib.redirect_stdout(io.StringIO()):
            haberler = news_bot.scrape_fuel_news()
        self.assertEqual([h["baslik"] for h in haberler], [*genel, "Benzine zam bekleniyor", "Motorine indirim geliyor"])
        self.assertIsNone(haberler[0]["tarih"])


class BaslikSiniriTest(unittest.TestCase):
    def test_uzun_baslik_ve_kaynak_kolona_sigar(self):
        rss = RSS.decode().replace("Benzine zam geldi", "Zam " * 80).replace("<source>", "<source>" + "Haber " * 20)
        yanit = mock.Mock(content=rss.encode())
        with mock.patch.object(news_bot.HTTP, "get", return_value=yanit), contextlib.redirect_stdout(io.StringIO()):
            [haber] = news_bot.scrape_fuel_news()
        self.assertTrue(haber["baslik"].startswith("Zam Zam") and haber["baslik"].endswith("…"))
        self.assertLessEqual(len(haber["baslik"]), 255)
        self.assertLessEqual(len(haber["kaynak"]), 100)


class YazmaTest(unittest.TestCase):
    HABERLER = [{"baslik": f"b{n}", "link": f"l{n}", "kaynak": "k", "tarih": None} for n in range(3)]

    def _kaydet(self, *sonuclar):
        tablo = mock.MagicMock()
        tablo.table.return_value.select.return_value.eq.return_value.limit.return_value.execute.return_value.data = []
        ekle = tablo.table.return_value.insert.return_value.execute
        ekle.side_effect = [s if isinstance(s, Exception) else mock.Mock(data=[{}]) for s in sonuclar]
        with mock.patch.object(news_bot, "supabase", tablo), \
                mock.patch.object(news_bot, "is_write_allowed", return_value=True), \
                mock.patch.dict("os.environ", {"FULLET_DRY_RUN": "0"}), contextlib.redirect_stdout(io.StringIO()):
            return news_bot.save_news(self.HABERLER), ekle.call_count

    def test_tek_dusen_yazma_kosuyu_dusurur_oburleri_yazilir(self):
        self.assertEqual(self._kaydet(1, RuntimeError("22001"), 1), (-1, 3))

    def test_hepsi_yazilirsa_sayi_doner(self):
        self.assertEqual(self._kaydet(1, 1, 1), (3, 3))


if __name__ == "__main__":
    unittest.main()
