# Fullet Durum

Telefondan takip edilen durum uygulaması (eski admin paneli). Tek ekranda:
genel karar ("Her şey yolunda" / "Bakılacak şey var" / "Müdahale gerekiyor"),
fiyat koşusu (bot başına son 8 koşu), açık alarmlar, marka kapsamı, kullanım
(tekil cihaz), haber/istasyon koşuları ve uygulamanın okuduğu yayın verisinin
(`/veri/v1`) tazeliği. Ana ekrana eklenebilir (PWA).

Canlı: https://yakupefecaliskann.github.io/Fullet/
Gizlilik politikası (Play Console'daki adres, yeri değişmemeli):
https://yakupefecaliskann.github.io/Fullet/privacy.html

## Telefona ekleme

Android'de Chrome ile adresi aç → giriş yap → menü → "Ana ekrana ekle".
Giriş bağlantısı e-postadan Chrome'da açılır; ana ekrandaki uygulama aynı
oturumu kullanır. Ekran açıkken 5 dakikada bir, arka plandan dönünce de veri
5 dakikadan eskiyse kendiliğinden yenilenir.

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
istisna sürüm dağılımıdır (son 30 günün cihaz satırları, en çok 1.000).
İstasyon sayıları kullanıcının gördüğü (aktif ve görünür) istasyonlardır:
istasyon tablosunun RLS'i yöneticiye de yalnızca bunları verir; gizlenen
istasyonları ops_report'un kapsam alarmı yakalar.

Okunamayan bölüm "temiz" sayılmaz, genel kararda "Okunamadı" olarak görünür;
önceki okumanın verisi varsa ne zamandan olduğu yazılarak gösterilir. Hiçbir
bölüm okunamazsa (ör. bağlantı yok) ekran sistemin değil bağlantının sorununu
söyler. Yalnızca yöneticiye açık tablolardan hiç kayıt dönmezse bu yetki kaybı
sayılır, "0 alarm" değil.

Uygulama verisi (`/veri/v1/ozet.json` ve `bildirimler.json`) Supabase'den değil
aynı Pages sitesinden okunur. Fiyat koşusunun eşikleriyle eskir (12 sa uyarı,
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

- `http://localhost:5173/?ornek`: sağlıklı gün
- `http://localhost:5173/?ornek=sorun`: başarısız bot, eksik kapsam, eski haber, duran istasyon botu, eski uygulama verisi
- `http://localhost:5173/?ornek=okunamadi`: bir bölüm okunamadı
- `http://localhost:5173/?ornek=baglanti`: hiçbir bölüm okunamadı (çevrimdışı)

`admin_panel/.env`:

```text
VITE_SUPABASE_URL=https://xhkvlwecsacfjpbtyqcc.supabase.co
VITE_SUPABASE_ANON_KEY=...
```

İkonlar `python admin_panel/scripts/ikon_uret.py` ile üretilir: uygulama
ikonunun pompası, ana ekranda onunla karışmasın diye ters renkte (kehribar
zeminde siyah).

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
- Yönetici verileri RLS ile korunur: bot_runs, system_alerts ve app_heartbeats
  yalnızca admin_emails'teki adrese açık.
- Giriş bağlantısı yeni kullanıcı oluşturmaz (`shouldCreateUser: false`).
- `app_heartbeats` tablosuna uygulama yalnızca RPC üzerinden anonim heartbeat yazar.
