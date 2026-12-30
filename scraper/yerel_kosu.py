"""Sunucudan okunamayan kaynakların haftalık koşusu (run_all_bots.YEREL_BOTLAR).

Windows Görev Zamanlayıcı penceresiz çalıştırır (scripts/opet_gorevi_kur.ps1).
Anahtarlar scraper/.env'den gelir. Oradaki varsayılan kuru mod elle denemeler
içindir; bu koşu canlıya yazar, o yüzden iki bayrağı içe aktarmadan önce açar.
"""
import os
import sys

os.environ["FULLET_DRY_RUN"] = "0"
os.environ["FULLET_ALLOW_DB_WRITE"] = "1"

from run_all_bots import main  # noqa: E402

if __name__ == "__main__":
    sys.argv = [sys.argv[0], "--mode", "yerel"]
    raise SystemExit(main())
