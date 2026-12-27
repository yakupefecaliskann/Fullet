# Fullet — Google Play Yayın Checklist'i

**Son güncelleme:** 23 Aralık 2026
**Kapsam:** Play yayınının koşulları ve kontrolleri. Sürümlerin ne getirdiği
`RELEASE_NOTES.md`'de.

---

## 0. Durum — 23 Aralık 2026

| İş | Durum |
|---|---|
| Yayındaki sürüm | 1.0.7+10 (Kasım 2026'da onaylandı) |
| Hazırlanan sürüm | 1.1.0+11; gönderilmedi |
| Hassas konum beyanı (Politika → Uygulama içeriği) | Açık, son gün **27 Ocak 2027** |
| Veri güvenliği formu | 1.1.0 ile birlikte güncellenecek (bildirim kimliği) |
| Tablet görselleri | Mağazadakiler eski; 1.1.0 ile değişecek |
| Supabase eski anahtarları | 1.0.5 ve öncesi kurulumlar eriyince kapatılacak (2026 sonu) |
| Bellek ve DEX eşikleri | Şubat 2027; Android vitals'tan izlenir |
| Tacir beyanı | 10 Kasım 2026'da onaylandı ("tacir olmayan") |

Kapanan işlerin kaydı bu dosyanın git geçmişinde ve `KOD_DENETIM_ARSIVI.md`'de.

---

## 1. Mevcut Teknik Durum

| Alan | Değer |
|---|---|
| Paket adı | `com.fullet.app` |
| Sürüm | `fullet_flutter/pubspec.yaml`'daki `version` |
| minSdkVersion | **24** (Android 7.0) — 4 Ağu 2026'da 21'den yükseltildi, Android 5.x desteği bilinçli olarak bırakıldı |
| targetSdkVersion | **36** (Android 16) — Play'in 31 Ağustos 2026 eşiğini karşılar |
| compileSdkVersion | 36 |
| Android Gradle Plugin | 8.11.1 |
| Gradle | 9.2.1 (24 Kas 2026: Android Studio JDK 25 ile 8.14 çalışmıyor) |
| NDK | 27.0.12077973 |
| Kotlin | 2.3.10 |
| Play'e yüklenecek dosya | `fullet_flutter/build/app/outputs/bundle/release/app-release.aab` |

**Edge-to-edge:** Android 16'da kapatılamıyor. Uygulama `SystemUiMode.edgeToEdge`
ile her sürümde böyle çalışır; alt çubuk ve düğmeler sistem çubuğunun payını alır.

**Kod sağlığı:** `flutter analyze` ve bütün testler her PR'da CI'da koşar. R8
küçültme ve `--obfuscate` açık.

---

## 2. Yayından Önce Bloklayan İşler

### 2.1 Upload key reset (🔴 KRİTİK — Play Console'da yapılacak)

**Eski upload keystore kalıcı olarak kaybedildi.** (Depoda 31 Temmuz 2026 tarihli bir
AAB duruyordu ama o paket upload anahtarıyla değil, bir *Smoke Test* sertifikasıyla
imzalanmıştı — yani zaten yüklenebilir değildi.) 4 Ağustos 2026'da **yeni bir upload
keystore üretildi.**

| | Değer |
|---|---|
| Keystore | `fullet_flutter/android/upload-keystore.jks` (PKCS12, RSA 4096) |
| Alias | `fullet-upload` |
| Geçerlilik | 4 Ağu 2026 → **20 Ara 2053** |
| **SHA-1** | `49:7B:9C:C2:DF:7F:94:93:65:F6:B8:0A:35:CB:7F:94:44:CD:67:E2` |
| **SHA-256** | `60:EF:89:72:9C:88:DF:B9:2C:7C:65:2B:DE:F3:FE:AD:DB:37:CA:3C:C3:86:B3:DD:57:8C:4A:C2:75:96:B2:B7` |
| Play'e verilecek sertifika | `fullet_flutter/android/upload_certificate.pem` |

**Durum:** ✅ **KAPANDI.** Talep 4 Ağustos 2026'da gönderildi (Play Console →
*Release* → *Setup* → *App integrity* → *App signing* → *Request upload key reset*,
`upload_certificate.pem` yüklendi), Google onayladı ve sonraki AAB'ler kabul edildi.

Aşağıdaki keystore bilgileri **hâlâ geçerli referanstır** — her yayında bu
anahtarla imzalanır.

> ⚠️ Bu bir kerelik bir işlem değil, **geri alınamaz bir kayıp deneyimi.** Yeni keystore
> ve parolası kaybolursa aynı süreç baştan gerekir. `key.properties` ve `.jks` git'e
> girmez (`.gitignore`'da) — bu doğru davranıştır, ama depo kopyalanınca/taşınınca da
> gelmez. **Her ikisinin de depo dışında, yedekli bir kopyası tutulmalıdır**
> (parola yöneticisi + ikinci fiziksel kopya).

- Kurulum şablonu: `fullet_flutter/android/key.properties.example`
- `key.properties` yoksa `flutter build appbundle --release` **imzasız** paket üretir
  (build.gradle bunu artık açık bir uyarıyla söylüyor) ve Play yüklemeyi reddeder.
- Üretilen paketi her zaman doğrula:
  `powershell -ExecutionPolicy Bypass -File .\scripts\verify_aab_signature.ps1`

### 2.2 Google Maps API key kısıtlaması

**Cloud projesi:** `Fullet` (`fullet-d59c7`) · **Hesap:** `fulletapp@gmail.com`
**İlgili anahtar:** Credentials listesinde **"API key 3"** — `AIzaSyAyLf20…` ile
başlar, `AndroidManifest.xml`'deki `com.google.android.geo.API_KEY` değeriyle
eşleşir. (Firebase'in otomatik ürettiği `Android key` / `Browser key` **bu değil**;
onlar `AIzaSyC4l4…` ile başlar.)

Anahtarda **iki** Android kısıtlaması bulunmalı, ikisi de `com.fullet.app` için:

| SHA-1 | Kim kullanır | Eklendi |
|---|---|---|
| `49:7B:9C:C2:DF:7F:94:93:65:F6:B8:0A:35:CB:7F:94:44:CD:67:E2` | **Upload key** — yerel derlemeler, yandan yükleme, `flutter run` | 4 Ağu 2026 |
| `7C:4E:9E:04:8E:AB:2D:13:CE:A9:47:CA:18:AF:8C:B7:4B:B7:BB:E4` | **App signing key** — Play'den kuran gerçek kullanıcılar | 11 Ağu 2026 |

> ⚠️ **İkisi de listede kalmalı.** Birini silmek ya senin yerel testlerini ya da
> canlı kullanıcıları kırar. Eski `40:9B:C1:...` değeri geçersizdir.

#### 🔥 Olay kaydı — 11 Ağustos 2026: canlıda boş harita

App signing SHA-1 eksikti ve **Play'den kuran herkeste harita boş/beyaz açıldı.**

Neden geç fark edildi: Play App Signing devredeyken kullanıcının telefonuna giden
APK, senin upload anahtarınla **değil**, Google'ın app signing anahtarıyla yeniden
imzalanır. Geliştirme cihazında (yandan yükleme) uygulama upload anahtarıyla imzalı
olduğu için harita **sorunsuz** görünür — hata yalnızca Play'den kurulumda ortaya
çıkar. Yayın öncesi cihaz testinin tamamı yandan yüklemeyle yapılmıştı.

**Ders:** Her yayından sonra doğrulama, mutlaka **Play'den kurulan** bir kopyayla
yapılmalı. Yandan yüklenmiş APK bu sınıf hataları yapısal olarak gösteremez.

**Çözüm:** Yukarıdaki app signing SHA-1 anahtara eklendi. Sunucu tarafı bir ayar
olduğu için yeni sürüm yayınlamak gerekmedi; değişiklik ~5 dakikada yayıldı.

Kalan alt maddeler:

- [x] **App signing SHA-1** eklendi — 11 Ağu 2026
- [x] API restrictions → yalnızca **Maps SDK for Android** (konsolda "1 API" olarak görünüyor)
- [ ] Kota + bütçe uyarısı ("sıfır maliyet" hedefi için sürpriz fatura riski)

### 2.3 Gizlilik politikası

- Canlı URL: `https://yakupefecaliskann.github.io/Fullet/privacy.html`
- Kaynak dosya: `admin_panel/public/privacy.html` (tek doğruluk kaynağı).
- Play; herkese açık, aktif, PDF olmayan ve düzenlenemez bir URL istiyor.
- Hesap + veri silme: `https://yakupefecaliskann.github.io/Fullet/data-deletion.html`

### 2.4 Store listing

- Kısa açıklama, uzun açıklama, kategori, iletişim e-postası.
- Görseller: ilk yayın seti (`play_store_assets/upload/`, telefon 6 + 7"/10"
  tablet) 20 Aralık 2026'da depodan çıkarıldı, depo dışında
  `C:\dev\Fullet-arsiv\magaza-gorselleri-2026-12\` altında; feature graphic
  1024×500, 512×512 ikon
  (`fullet_flutter/assets/brand/fullet_play_icon_512.png`).
- Açıklamada **"fiyatlar resmi/marka kaynaklarından; tahmini fiyat gösterilmez"**
  vurgusu bulunmalı.
- Sürüm notu metni: `RELEASE_NOTES.md`

> **11 Ağustos 2026:** Başlık zaten `arsiv/FULLET_GROWTH_STRATEGY.md` §5.2 önerisiyle
> uyumluydu (`Fullet: Akaryakıt Fiyatları`). Kısa açıklama (§5.3) ve uzun
> açıklama (Ek A) Play Console → Varsayılan mağaza girişi'nde güncellenip
> **taslak olarak kaydedildi**, **incelemeye gönderilmedi** — 1.0.4+7'nin
> devam eden Play incelemesini iptal edip yeniden başlatmamak için 1.0.4+7
> onaylanana kadar bekletiliyor. Ekran görüntüsü caption'ları (§5.5) henüz
> yapılmadı: yeni görsel üretimi gerekiyor.
> **11 Ağustos 2026 (kapanış):** 1.0.4+7 onaylandı, Üretim'de Etkin. Cihazdan
> alınan 6 taze ekran görüntüsü Canva'da §5.5 caption'larıyla 1080×1920
> vitrin görseline dönüştürüldü, eski 6 görsel silindi, doğru sırayla
> yüklendi. Kısa/uzun açıklama + 6 ekran görüntüsü tek seferde Google
> incelemesine gönderildi (1.0.4+7 zaten onaylı olduğu için risksiz).

### 2.5 Test süreci

- İlk adım **Internal testing**, sonra **Closed testing**.
- Hesap 13 Kasım 2023'ten sonra açıldıysa production için **12 tester × 14 gün
  kesintisiz opt-in** zorunlu.
- Production'a kademeli rollout (%20 → %50 → %100); ilk crash dalgası Crashlytics'te izlenir.

---

## 3. Data Safety Formu (kodla doğrulanmış)

> **1.1.0 ile değişenler** (tablo 1.0.7'yi anlatır). Form, dağıtımdaki bütün
> sürümlerin toplamını anlatmalıdır; bu yüzden eklenenler 1.1.0 gönderilirken,
> kalkanlar ancak 1.0.7 dağıtımdan kalkınca (1.1.0 %100 olunca) işlenir.
>
> 1.1.0 gönderilirken:
>
> - **Device or other IDs:** Firebase Cloud Messaging bildirim kimliği eklenir
>   (App functionality; bildirim açılmadan üretilmez). Tür "zorunlu" kalır:
>   kurulum kimliği otomatik gönderilir.
> - **Location:** aynı; ayrıca ili önermek için kullanılır (isteğe bağlı).
>
> 1.1.0 %100 olunca:
>
> - **Personal info (Name, Email) kalkar:** Google girişi yok. Hesap oluşturma
>   sorusu "hesap oluşturulmuyor" olur; eski hesaplar için silme sayfası kalır.
> - **App activity:** Search history kalkar (aranan metin analitiğe gitmez).
>   App interactions kalır.
> - **Reklam kimliği: Hayır.** `AD_ID` ve `ACCESS_ADSERVICES_*` izinlerini Firebase
>   Analytics ekliyordu; 1.1.0 manifesti kaldırır (`test/android/izinler_test.dart`).

**Genel:** Data shared with third parties = **No** (Firebase, hizmet sağlayıcı sıfatıyla
işler) · Data encrypted in transit = **Yes** (HTTPS) · Users can request data deletion =
**Yes** → `data-deletion.html` · Reklam SDK'sı / reklam kimliği = **Yok**.

| Data Safety kategorisi | Tür | Amaç | Zorunlu/İsteğe bağlı | Kaynak |
|---|---|---|---|---|
| **Location** | Approximate + Precise | App functionality | İsteğe bağlı (izin reddedilebilir) | `geolocator` + `get_nearby_stations` RPC. Konum geçmişi tutulmaz. |
| **Personal info** | Name, Email | App functionality, Account management | İsteğe bağlı (yalnızca Google ile giriş) | `auth_service.dart` → `fullet_users` |
| **App activity** | App interactions, Search history, Other UGC | Analytics | Zorunlu (otomatik) | `analytics_service.dart` (Firebase Analytics) |
| **App info & performance** | Crash logs, Diagnostics | Analytics, App functionality | Zorunlu (otomatik) | `firebase_crashlytics` (`main.dart`) |
| **Device or other IDs** | Device or other IDs | Analytics | Zorunlu (otomatik) | Firebase Analytics instance ID + `app_heartbeat_service.dart` |

- **Cihazda kalan (toplanmayan):** seçili yakıt, garaj bilgisi, favoriler, son bakılan
  istasyonlar → `shared_preferences`. Data Safety'de "toplanan" sayılmaz.
- **İçerik:** istasyon/fiyat/haber verisi resmi kaynaklardan toplanır, kullanıcıdan veri değildir.
- **Harici açılışlar:** yol tarifi için Google Maps, haberler için dış tarayıcı.

---

## 4. Backend Kırmızı Çizgileri (yayın öncesi)

- `python scraper\backend_health_check.py` temiz bitmeden yayın yok.
- Şema `supabase/migrations/` ile tanımlıdır; canlı `database/canli_sema_okuma.sql`
  ile okunur (bkz. `BACKEND_RUNBOOK.md` §1). `database/arsiv/` altındaki
  betikler çalıştırılmaz.
- `canli_sema_okuma.sql` çıktısında `istasyonlar` ve `fiyatlar` için RLS açık
  (`rls_acik_mi`) olmalı.
- Anon kullanıcı pasif istasyonları okuyamamalı (health check bunu fail eder).
- Fiyat ve istasyon verisi **sadece resmi kaynaklardan** gelmeli; tahmini fiyat
  canlıya yazılmaz.

---

## 5. Bot Otomasyonu

- Workflow: `.github/workflows/otopilot.yml`
- Fiyat botları: her gün ~06:20, 12:20, 18:20, 00:20 (TR saati)
- Haber botu: her gün ~08:50 ve 20:50 · İstasyon envanteri: pazar ~04:40
- Gerekli GitHub secrets: `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`
  (veya service-role taşıyan `SUPABASE_KEY`), `SUPABASE_ANON_KEY`
- `SUPABASE_ANON_KEY` yoksa botlar yazabilir ama RLS/public okuma health check'i kırmızıya düşer.
- **Bakım sınırı:** GitHub Actions zamanlanmış workflow'lar 60 gün repo aktivitesi
  olmazsa devre dışı kalır. Her ~8 haftada bir commit (veya manuel "Enable") gerekir.

---

## 6. Yayın Öncesi Komut

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\release_check.ps1 -BuildAab
```

Bu komut sırasıyla: backend health check → ops report → backend unit testleri →
`flutter analyze` → `flutter test` → obfuscate edilmiş release AAB → paketin
imzası, işlemci türleri ve ayar dosyası (`scripts/verify_aab_*.ps1`) çalıştırır. Herhangi bir adım kırmızıysa paket yüklenmez.

> **Sembol arşivi (zorunlu):** Release derlemesi `--obfuscate` kullanıyor.
> Sembol dosyaları `fullet_flutter/build/symbols/<sürüm>` altına yazılır ve
> **her yayınla birlikte arşivlenmelidir**. O klasör olmadan ilgili sürümün
> Crashlytics'teki Dart stack trace'leri kalıcı olarak okunamaz.

---

## 7. Resmi Referanslar

- Target API: https://support.google.com/googleplay/android-developer/answer/11926878
- Play App Signing: https://support.google.com/googleplay/android-developer/answer/9842756
- Data Safety: https://support.google.com/googleplay/android-developer/answer/10787469
- User Data / Privacy Policy: https://support.google.com/googleplay/android-developer/answer/9888076
- Yeni kişisel hesap test şartları: https://support.google.com/googleplay/android-developer/answer/14151465
