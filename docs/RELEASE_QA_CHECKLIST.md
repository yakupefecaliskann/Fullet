# Fullet Release QA Checklist

Her yayın adayında bu liste bitmeden paket yüklenmez.

## Backend

Aşağıdakilerin hepsini `scripts\release_check.ps1` koşar; Python için
`scraper\.venv` ortamı gerekir.

- `backend_health_check.py` ve `ops_report.py`. Yayın betiği ikisini
  `FULLET_DRY_RUN=1` ile koşar: canlıda alarm açmaz. Sağlık kontrolü anonim
  yazmanın reddedildiğini canlıda dener. Elle koşarken aynı ayarı ver.
- Bütün Python testleri: `cd scraper; .venv\Scripts\python -m unittest discover -p "test_*.py"`
- Botlar DB yazmadan test edilecekse: `powershell -ExecutionPolicy Bypass -File .\scripts\release_check.ps1 -RunBotsDryRun`
- Canlıya yazmadan önce `FULLET_DRY_RUN=1` ile bot çıktıları kontrol edilmeli.
- Canlı yazma sadece `FULLET_ALLOW_DB_WRITE=1` ile bilinçli açılmalı.

## Flutter

- `flutter analyze`
- `flutter test`
- `flutter build apk --release`
- Play adayı: `scripts\release_check.ps1 -BuildAab`. `--target-platform`
  verilmez: üç işlemci türü de pakette olmalı (`verify_aab_abis.ps1`).
- Paketin `.env`'i dolu ve yönetici anahtarı içermiyor (`verify_aab_env.ps1`)

## Cihaz Smoke Test

- 1.0.x üstüne güncelleme: uygulama açılıyor, seçili yakıt ve favoriler duruyor,
  eski hatırlatıcı çalmıyor (`adb shell dumpsys alarm`).
- İlk açılış: il listeden ve konumdan seçiliyor, "Başla" bildirim iznini soruyor.
- Fiyatlar: il ve yakıt değişiyor; uçak modunda son fiyatlar ve uyarı görünüyor.
- Bildirimler: türler ve yakıtlar açılıp kapanıyor; gelen bildirime dokununca
  "Son bildirimler" açılıyor.
- Defter: ekleme, düzenleme, silme ve geri alma, dışa aktarma ve geri yükleme.
- Widget: ekleniyor, il ya da yakıt değişince uyuyor, dokununca uygulama açılıyor.
- Ayarlar: tema bütün uygulamaya ve açılış ekranına uygulanıyor.
- Harita: Benzin, Motorin, LPG geçişleri işaretçileri yeniliyor.
- Harita uzaklaştırılınca clusterlar sadece istasyon sayısı gösteriyor.
- Yakınlaşınca tek istasyon markerlarında gerçek fiyat görünüyor.
- Arama açılıyor, sonuç listesi geliyor, istasyon seçince panel açılıyor.
- Favori çalışıyor; favori ve son bakılan istasyon aramada öne geliyor.
- Marka çipleri haritayı süzüyor.
- Konum izni reddedilirse nedeni ve "İzin ver", kalıcı rette "Ayarlar", konum
  kapalıysa "Konumu aç" görünüyor; dönünce şerit kendiliğinden kalkıyor.
- Harita doluyken bağlantı kesilirse istasyonlar kalıyor, "Yeniden dene" çıkıyor.
- Sürüş takibi: en yakın istasyon görünüyor, telefon ekranı kapanmıyor.
- TalkBack: panel açılınca istasyonun adı okunuyor, durum şeritleri duyuruluyor.
- Yol tarifi butonu harici harita uygulamasını açıyor.

## Edge-to-Edge (Android 15+ / API 36 — targetSdk 36'dan beri zorunlu)

Bu blok **gerçek cihazda** koşulmalı; emülatör jest çubuğu yüksekliğini her zaman
doğru raporlamıyor. Hem **jest navigasyonu** hem **3 düğmeli navigasyon** ile bakılmalı.

- İstasyon detay paneli açıkken en alttaki buton (Yol tarifi) navigasyon çubuğunun
  ÜSTÜNDE; çubuk paneli kesmiyor.
- Panelin zemini çubuğun arkasına kadar uzanıyor (altta harita görünen boşluk yok).
- Alt gezinme çubuğu ve sağdaki düğmeler (konumum, sürüş) sistem çubuğuyla çakışmıyor.
- Üst arama çubuğu durum çubuğunun altında kalmıyor.
- Klavye açılıp kapandığında panel yukarı zıplamıyor / çubuğun altına kaymıyor.
- Koyu ve açık temada durum çubuğu ikonları okunabilir (zemine göre kontrast doğru).

## Play Store

- App Bundle üretildi: `fullet_flutter\build\app\outputs\bundle\release\app-release.aab`
- AAB **upload keystore** ile imzalandı — doğrulama komutu:
  `powershell -ExecutionPolicy Bypass -File .\scripts\verify_aab_signature.ps1`
  (script `[OK]` demeden paket yüklenmez; bkz. `GOOGLE_PLAY_LAUNCH_CHECKLIST.md` §2.1)
- Play Console'da **upload key reset** onaylandı (yeni anahtara geçiş, 4 Ağu 2026).
- Privacy policy URL hazır: `https://yakupefecaliskann.github.io/Fullet/privacy.html`
- Data safety formu uygulamadaki gerçek veri kullanımına göre dolduruldu.
- Google Maps API key paket adı + SHA-1 ile kısıtlandı.
- Store screenshots gerçek cihazdan alındı.
- Store açıklamasında fiyatların resmi kaynaklardan geldiği ve tahmini/sahte fiyat gösterilmediği yazıldı.
- Play icon kaynağı hazır: `fullet_flutter\assets\brand\fullet_play_icon_512.png`

## Yayın SONRASI doğrulama (yandan yükleme ile YAPILAMAZ)

> **Neden ayrı bir blok:** 11 Ağustos 2026'da Play'den kuran herkeste harita boş
> açıldı, çünkü Maps API anahtarında app signing SHA-1 eksikti. Yayın öncesi tüm
> cihaz testi yandan yüklemeyle yapılmıştı ve o yolda hata **yapısal olarak
> görünmez** — sideload edilen APK senin upload anahtarınla imzalıdır, Play'den
> gelen ise Google'ın app signing anahtarıyla. Detay: `GOOGLE_PLAY_LAUNCH_CHECKLIST.md` §2.2

Yayın canlıya çıktıktan sonra, uygulamayı cihazdan **tamamen kaldır** ve
**Play Store'dan indir**; ardından:

- Harita karoları geliyor (boş/gri/beyaz değil) — *app signing SHA-1 kontrolü*
- Zam bildirimi geliyor (Firebase konsolundan `il_<il>_<yakit>` konusuna deneme)
- İstasyon ve fiyat verisi yükleniyor
- Yol tarifi butonu harici harita uygulamasını açıyor
