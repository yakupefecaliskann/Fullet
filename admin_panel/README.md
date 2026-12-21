# Fullet Durum

Telefondan takip edilen durum uygulaması (eski admin paneli). Tek ekranda:
genel karar ("Her şey yolunda" / "Bakılacak şey var" / "Müdahale gerekiyor"),
fiyat koşusu (bot başına son 8 koşu), açık alarmlar, marka kapsamı, kullanım
(tekil cihaz) ve haber/istasyon koşuları. Ana ekrana eklenebilir (PWA).

Canlı: https://yakupefecaliskann.github.io/Fullet/
Gizlilik politikası (Play Console'daki adres, yeri değişmemeli):
https://yakupefecaliskann.github.io/Fullet/privacy.html

## Telefona ekleme

Android'de Chrome ile adresi aç → giriş yap → menü → "Ana ekrana ekle".
Giriş bağlantısı e-postadan Chrome'da açılır; ana ekrandaki uygulama aynı
oturumu kullanır. Ekran açıkken 5 dakikada bir, arka plandan dönünce de veri
5 dakikadan eskiyse kendiliğinden yenilenir.

## Kurallar nereden geliyor

`src/ozet.js` ops_report ile aynı kuralları uygular: markalar, yalnızca konum
markaları, aktif istasyon tabanları, beklenen yakıtlar, %90 yakıt kapsamı,
18/48 saat tazelik, bot listeleri ve fiyat koşusu saatleri. `test/uyum.test.js`
bunları `scraper/ops_report.py`, `scraper/freshness.py`,
`scraper/run_all_bots.py` ve `.github/workflows/otopilot.yml` ile karşılaştırır;
biri değişip öbürü unutulursa CI kırmızıya döner.

Sayımlar sunucuda yapılır (`count` + `head`); telefon satır indirmez.
Okunamayan bölüm "temiz" sayılmaz, genel kararda "Okunamadı" olarak görünür.

## Geliştirme

```powershell
npm install
npm test          # vitest: zaman, özet kuralları, ops_report uyumu
npm run dev       # http://localhost:5173
```

Oturum açmadan örnek veriyle görmek için (yalnızca `npm run dev`, üretim
derlemesine girmez):

- `http://localhost:5173/?ornek`: sağlıklı gün
- `http://localhost:5173/?ornek=sorun`: başarısız bot, eksik kapsam, eski haber
- `http://localhost:5173/?ornek=okunamadi`: bir bölüm okunamadı

`admin_panel/.env`:

```text
VITE_SUPABASE_URL=https://xhkvlwecsacfjpbtyqcc.supabase.co
VITE_SUPABASE_ANON_KEY=...
```

İkonlar `Fullet-plan/tasarim/f9_ikon/ikon_uret.py` ile logodan ("Beyaz pompa")
üretilir.

## Kurulum (bir kez yapıldı)

1. `database/admin_observability.sql` (admin_emails, bot_runs, system_alerts,
   app_heartbeats ve RLS).
2. Yönetici e-postası `public.admin_emails` tablosunda.
3. Supabase Authentication → URL Configuration → Redirect URLs listesinde
   Pages adresi.

## Yayın

`main`'e `admin_panel/**` değişikliği gelince `.github/workflows/admin-panel-pages.yml`
testleri koşar, derler ve Pages'e yayınlar.

## Güvenlik

- Service-role anahtarı bu uygulamaya konulmaz; yalnızca anon anahtar.
- Yönetici verileri RLS ile korunur: bot_runs, system_alerts ve app_heartbeats
  yalnızca admin_emails'teki adrese açık.
- Giriş bağlantısı yeni kullanıcı oluşturmaz (`shouldCreateUser: false`).
- `app_heartbeats` tablosuna uygulama yalnızca RPC üzerinden anonim heartbeat yazar.
