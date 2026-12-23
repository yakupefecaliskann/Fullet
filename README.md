# Fullet

Türkiye için Android akaryakıt fiyatı uygulaması. Yakındaki istasyonları
haritada gösterir; Petrol Ofisi, Opet, TotalEnergies, TP ve Aytemiz için
benzin ve motorin fiyatlarını (kaynağın yayımladığı yerde LPG'yi de)
markaların resmî kaynaklarından, Shell'in benzin ve motorin fiyatını EPDK'nın
resmî fiyat bildirimlerinden alır.

Fiyatlar **il bazlıdır**: markalar fiyatı il düzeyinde yayımlar (İstanbul'da
yakaya, bazı markalarda ilçeye göre ayrılır) ve uygulama bunu istasyon kartında
açıkça belirtir. Tahmini ya da kullanıcıdan toplanmış fiyat gösterilmez.

## Depo yapısı

| Klasör | Ne |
|---|---|
| `fullet_flutter/` | Mobil uygulama (Flutter, Android). Harita, istasyon listesi, sürüş modu, yerel bildirimler. |
| `scraper/` | Python veri botları ve testleri. Fiyat botları (`*_bot.py`), istasyon envanteri botları (`*_station_bot.py`), haber botu, orkestratör (`run_all_bots.py`), çapraz doğrulama kapısı (`sanity_gate.py`), sağlık raporları. |
| `supabase/migrations/` | Veritabanı şemasının tek doğruluk kaynağı (Postgres + PostGIS, RLS, RPC). |
| `database/` | Migration'a henüz alınmamış canlı yapıların kaynağı (pg_cron işleri, admin gözlem tabloları) ve canlı şemayı okuyan salt okur sorgu. `database/arsiv/` çalıştırılmaz. |
| `admin_panel/` | Yönetim ve gözlem paneli (Vite + React), GitHub Pages'te yayında. |
| `scripts/` | Yayın öncesi kontrol (`release_check.ps1`) ve AAB doğrulamaları: imza, işlemci türleri, ayar dosyası (`verify_aab_*.ps1`). |
| `.github/workflows/` | `otopilot.yml` veri otomasyonu, `tests.yml` testler, `android-release.yml` imzasız release derlemesi (R8 ve kaynak küçültme), `admin-panel-pages.yml` Pages yayını (durum uygulaması, /veri/v1 ve il fiyat sayfaları /fiyat). |
| `docs/` | Belgeler (aşağıda). |

## Veri akışı

1. GitHub Actions (`otopilot.yml`) fiyat botlarını günde dört kez (UTC 03:20,
   09:20, 15:20, 21:20), haber botunu iki kez, istasyon envanterini haftada bir
   (Pazar) çalıştırır. Koşuyu Supabase başlatır (`pg_cron` → `workflow_dispatch`);
   GitHub'ın kendi zamanlaması 40 dakika sonraki yedektir, çünkü saatlerce
   gecikebilir ya da hiç başlamayabilir.
2. Her fiyat botu kendi markasının resmî kaynağını okur. Yazmadan önce çapraz
   doğrulama kapısı değerleri diğer markaların medyanıyla ve satır içi oranlarla
   (ör. LPG/benzin) karşılaştırır; tutarsız satırı atar, sistematik bozuklukta
   yakıtın tamamını reddeder ve alarm açar.
3. Fiyatlar il/bölge düzeyinde eşleşen istasyonlara yazılır. Kaynakta artık
   bulunmayan fiyat `unknown` olur ve uygulamada gösterilmez.
4. Supabase'deki pg_cron işleri doğrulanmayan fiyatları yaşa göre `fresh` →
   `stale` → `unknown` olarak eskitir.
5. Koşu sonunda sağlık raporu (`ops_report.py`) marka başına istasyon tabanını
   ve beklenen yakıtların gösterilme kapsamını denetler; sorun `system_alerts`
   tablosuna ve Discord alarm kanalına düşer.
6. Fiyat ve haber koşularının sonunda zam akışı ve il fiyat özeti
   (`yayin_verisi.py`) durum uygulamasıyla birlikte Pages'te `/veri/v1`
   altında yayınlanır; zam ve indirim bildirimleri (`bildirim.py`) yayından
   sonra Firebase konularına gider (ayrıntı: `docs/BACKEND_RUNBOOK.md` B8).

## Testler

```text
cd scraper && .venv/Scripts/python -m unittest discover -p "test_*.py"
cd fullet_flutter && flutter analyze && flutter test
```

CI (`tests.yml`) her PR'da Python, Flutter ve panel testlerini çalıştırır;
`android-release.yml` uygulama değişince release derlemesini dener.
`scripts/release_check.ps1` yayın öncesi kontrolün tamamıdır.

## Belgeler

| Belge | Ne zaman okunur |
|---|---|
| `docs/BACKEND_RUNBOOK.md` | Canlı backend'i işletmek: şema, sağlık raporu, botlar, otomasyon, bilinen kesintiler. |
| `docs/RELEASE_QA_CHECKLIST.md` | Her sürümden önce. |
| `docs/GOOGLE_PLAY_LAUNCH_CHECKLIST.md` | Play gereksinimleri, imzalama ve AAB doğrulama (§2.1, §2.2). |
| `docs/RELEASE_NOTES.md` | Sürüm geçmişi. |
| `database/README.md` | Hangi SQL dosyası neden duruyor; açık şema soruları. |
| `docs/KOD_DENETIM_ARSIVI.md` | Geçmiş kod denetimleri ve kararların gerekçeleri (tarihsel). |
| `docs/arsiv/` | Bayatlamış belgeler; güncel değiller (bkz. `docs/arsiv/README.md`). |
