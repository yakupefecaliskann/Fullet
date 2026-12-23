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
        with mock.patch.object(news_bot, "RSS_URL", f"http://127.0.0.1:{sunucu.server_port}/"), \
                contextlib.redirect_stdout(io.StringIO()):
            return news_bot.scrape_fuel_news()

    def test_503ten_sonra_yeniden_denenir(self):
        self.assertEqual(self._calistir([503, 200]), [{
            "baslik": "Benzine zam geldi", "link": "https://ornek.test/1",
            "kaynak": "Örnek Haber", "tarih": "2026-12-23T08:00:00+00:00",
        }])

    def test_kalici_hata_bos_doner(self):
        self.assertEqual(self._calistir([404]), [])


if __name__ == "__main__":
    unittest.main()
