# Fullet Durum

Telefondan ve bilgisayardan takip edilen durum uygulaması (eski admin paneli).
Ana ekrana eklenebilir (PWA). Dört sekme; telefonda altta, geniş ekranda solda:

- **Özet**: genel karar, uyarılar, seçilen ilin fiyatları, zam ve beklentiler,
  kullanıcı ve sistem özeti.
- **Kullanıcılar**: etkin, yeni ve geri dönen cihazlar, günlük grafikler, sürümler.
- **Bildirimler**: son 30 günde gidenler ve Google'ın kabul ettiği sayı.
- **Sistem**: koşular, marka kapsamı, haber ve istasyon listeleri.

Canlı: https://yakupefecaliskann.github.io/Fullet/
Gizlilik politikası (Play Console'daki adres, yeri değişmemeli):
https://yakupefecaliskann.github.io/Fullet/privacy.html

## Telefona ekleme

Android'de Chrome ile adresi aç → giriş yap → menü → "Ana ekrana ekle".
Giriş bağlantısı e-postadan Chrome'da açılır; ana ekrandaki uygulama aynı
oturumu kullanır. Ekran açıkken 5 dakikada bir, arka plandan dönünce de veri
5 dakikadan eskiyse kendiliğinden yenilenir.

## Uyarı grupları

`src/uyarilar.js` açık alarmları ve panelin kendi hesaplarını sade dille üç
gruba ayırır. Kırmızı bütün panelde yalnız acil olandadır.

- **Acil** (kırmızı): kullanıcı şu an etkileniyor ya da sorun kendiliğinden düzelmez.
- **Takipte** (sarı): sonraki koşu yeniden dener ya da kullanıcı etkilenmiyor.
- **Biliniyor** (gri): kabul edilmiş durum. Genel kararı sarıya çekmez ve Özet'te
  değil Sistem sekmesinde durur. Bilinen arızanın `review_by` günü geçince
  yeniden "Takipte" olur.

Fiyat botu iki denemede de düşünce alarmı hemen "critical" açılır, ama çoğu
sonraki koşuda kapanır. Bu yüzden aciliyeti son başarılı koşunun yaşından
okunur: 12 saate kadar takip, sonrası acil. Tanınmayan alarm gizlenmez: hata
acile, uyarı takibe düşer.

### Bildirdim, hallettim, onarıldı

Her uyarıda numaralı adımlar ve iki düğme vardır (`src/takip.js`):

- **Claude'a bildir** hatanın metnini kopyalar ve uyarıyı "bildirdin" diye işaretler.
- **Hallettim, kontrol et** uyarıyı kapatmaz; sıradaki koşunun sonucunu bekler.
  Alarmı yalnız sistem kapatır (bot başarılı koşunca). Kapandıysa uyarı
  "Onarıldı" listesine geçer; kontrol geçtiği hâlde açıksa "henüz düzelmemiş" yazar.

İşaretler tarayıcının deposunda durur: telefonda yapılan işaret bilgisayarda
görünmez. "Onarıldı" listesi ise son 7 günde kapanan alarmlardan gelir ve her
cihazda aynıdır.

## Kurallar nereden geliyor

`src/ozet.js` scraper'daki kuralları uygular ve onlardan gevşek olamaz:
markalar, yalnızca konum markaları, istasyon tabanları, beklenen yakıtlar, %90
yakıt kapsamı, 18/48 saat tazelik (ops_report, freshness), koşu durumlarının
anlamı (telemetry), fiyat koşusu sessizlik eşiği (backend_health_check), bot
listeleri ve fiyat koşusu saatleri (run_all_bots, otopilot). `test/uyum.test.js`
bunları Python kaynaklarıyla karşılaştırır; biri değişip öbürü unutulursa CI
kırmızıya döner. Bilinçli farklar (panel daha erken uyarır) `src/ozet.js`'in
başında yazılıdır.

Sayımlar sunucuda yapılır (`count` + `head`); telefon satır indirmez. Tek
istisna son 30 günün cihaz satırlarıdır (sürümler, geri dönenler, yeni cihaz
grafiği; en çok 1.000). Günlük etkin cihaz `kullanim_gunluk` tablosundan gelir
(`20261228210000_kullanim_gunluk.sql`); tablo yokken grafik yerine not görünür.
İstasyon sayıları kullanıcının gördüğü (aktif ve görünür) istasyonlardır:
yönetici gizlenenleri de okuyabilir ama panel onları saymaz; gizlenen
istasyonları ops_report'un kapsam alarmı yakalar.

Okunamayan bölüm "temiz" sayılmaz, genel kararda "Okunamadı" olarak görünür;
önceki okumanın verisi varsa ne zamandan olduğu yazılarak gösterilir. Hiçbir
bölüm okunamazsa (ör. bağlantı yok) ekran sistemin değil bağlantının sorununu
söyler. Yalnızca yöneticiye açık tablolardan hiç kayıt dönmezse bu yetki kaybı
sayılır, "0 alarm" değil.

Uygulama verisi (`/veri/v1/ozet.json`, `bildirimler.json` ve `il/<il>.json`)
Supabase'den değil aynı Pages sitesinden okunur. Fiyat koşusunun eşikleriyle eskir (12 sa uyarı,
18 sa müdahale). Bildirim akışı yoksa o koşuda bildirim kararı düşmüştür. Özet
404 ise veri yayında değildir. `npm run dev` bu dosyaları sunmaz; bölüm orada
"okunamadı" görünür. CDN 10 dakikaya kadar eski kopya verebilir.

## Geliştirme

```powershell
npm install
npm test          # vitest: zaman, özet kuralları, ops_report uyumu
npm run dev       # http://localhost:5173
```

Oturum açmadan örnek veriyle görmek için (yalnızca `npm run dev`, üretim
derlemesine girmez):

- `http://localhost:5173/?ornek`: sağlıklı gün, yalnız bilinen konular
- `http://localhost:5173/?ornek=takip`: kendiliğinden düzelecek uyarılar
- `http://localhost:5173/?ornek=sorun`: acil sorunlar (gelmeyen marka, düşen bildirim gönderimi) ve çok sayıda uyarı
- `http://localhost:5173/?ornek=okunamadi`: bir bölüm okunamadı
- `http://localhost:5173/?ornek=baglanti`: hiçbir bölüm okunamadı (çevrimdışı)

`admin_panel/.env`:

```text
VITE_SUPABASE_URL=https://xhkvlwecsacfjpbtyqcc.supabase.co
VITE_SUPABASE_ANON_KEY=...
```

İkonlar `python admin_panel/scripts/ikon_uret.py` ile üretilir: uygulama
ikonunun pompası, ana ekranda onunla karışmasın diye ters renkte (beyaz
zeminde mavi).

## Kurulum (bir kez yapıldı)

1. `database/admin_observability.sql` (admin_emails, bot_runs, system_alerts,
   app_heartbeats ve RLS).
2. Yönetici e-postası `public.admin_emails` tablosunda.
3. Supabase Authentication → URL Configuration → Redirect URLs listesinde
   Pages adresi.

## Yayın

`.github/workflows/admin-panel-pages.yml` iki yoldan yayınlar: `main`'e
`admin_panel/**` değişikliği gelince (testler, derleme, yayın) ve otopilot'un
her fiyat ve haber koşusunun sonunda (uygulamanın okuduğu `/veri/v1` ile
birlikte). Push yayını veriyi son yayından taşır; ayrıntı
`docs/BACKEND_RUNBOOK.md` B8 bölümünde.

## Güvenlik

- Service-role anahtarı bu uygulamaya konulmaz; yalnızca anon anahtar.
- Yönetici verileri RLS ile korunur: bot_runs, system_alerts, app_heartbeats
  ve kullanim_gunluk yalnızca admin_emails'teki adrese açık.
- Giriş bağlantısı yeni kullanıcı oluşturmaz (`shouldCreateUser: false`).
- `app_heartbeats` tablosuna uygulama yalnızca RPC üzerinden anonim heartbeat yazar.
