# Fullet — Sürüm Notları

## 1.1.1 (versionCode 12)

- Yeni Haberler sekmesi: beklenen değişimler, gerçekleşenler ve kaynağı açılan haber başlıkları; yakıta göre süzülür.
- Beklenen değişimin günü yazılır ("1 Ocak için 10 haber kaynağı").

## 1.1.0 (versionCode 11)

### 📋 Play Console "Yenilikler" alanına yapıştırılacak metin

```text
Fullet baştan yazıldı.
• Yeni açılış ekranı: ilindeki benzin, motorin ve LPG fiyatları, son zam ve ne zaman doğrulandığı.
• Zam ve indirim bildirimi: ilini ve yakıtını seç, değişince haber verelim.
• Haberlerde beklenen zam ve indirimler.
• Defter: dolumlarını yaz, aylık harcamanı ve yaklaşık tüketimini gör. Kayıtlar telefonunda kalır.
• Ana ekran widget'ı.
• Hesap açma ve istasyon alarmı kaldırıldı.
```

### 🎯 Uzun sürüm (iç kullanım)

- Üç sekme: Fiyatlar (açılış), Harita, Defter. Pano teması, yeni ikon.
- Fiyatlar ve zam akışı GitHub Pages'teki yayından (`/veri/v1/`) okunur; son
  okunan kopya telefonda kalır, internetsiz de görünür.
- Bildirimler Firebase konularına aboneliktir (il × yakıt). Google girişi,
  istasyon fiyat alarmı, premium düğmesi, haber listesi, garaj ve akıllı skor
  kalktı. 1.0.x'in kurulu hatırlatıcıları ilk açılışta silinir.
- Açılış son okunan fiyatı ilk karede gösterir; Firebase ve Supabase arkadan kurulur.
- Harita: işaretçiler ekran yoğunluğuna göre çizilir, bağlantı kopunca
  istasyonlar kalır, konum engeli nedenini söyler ve ilgili ayarı açar.
- Google Play puan penceresi: en az beş ayrı gün kullanana, bir işini
  bitirince, dört ayda en çok bir kez.
- Analytics'in reklam kimliği izinleri kaldırıldı. Ayarlar'da kurulum kimliği
  var; veri silme talebi onunla eşlenir.

**Yayından önce şart:** GitHub'da `FIREBASE_SERVICE_ACCOUNT` sırrı (yoksa hiçbir
bildirim gitmez), yayının (`ozet.json`) canlıda olması, Play veri güvenliği
formuna bildirim kimliğinin eklenmesi, gizlilik sayfalarının yayında olması.

---

## 1.0.7 (versionCode 10) — Kasım 2026

### 📋 Play Console "Yenilikler" alanına yapıştırılacak metin

```text
Yakıt ve garaj hatırlatıcıları yeniden çalışıyor. Fiyatı yayınlanmayan
istasyonlarda gereksiz fiyat alarmı düğmesi kaldırıldı ve bilgi notu
sadeleştirildi.
```

### 🎯 Uzun sürüm (iç kullanım)

1.0.6 Play'den kurulup Infinix X6528B'de (Android 13) test edilirken logcat'te
`flutter_local_notifications: RuntimeException: Missing type parameter` görüldü
(denetim §H-K5). R8 tam mod Gson'un `TypeToken` generic `Signature` bilgisini
siliyordu; `loadScheduledNotifications` düşüyor, her hatırlatıcıdan önce çağrılan
`cancel()` de onu kullandığı için **yakıt ve garaj hatırlatıcıları 1.0.3'ten
(R8'in açıldığı 4 Ağu 2026) beri hiçbir kullanıcıda kurulmadı** — `dumpsys alarm`
0 kayıt gösterdi, hata Dart tarafında `catch (_)` ile yutuluyordu.

- `proguard-rules.pro`: eklenti README'sinin işaret ettiği Gson kuralları +
  `com.dexterous.**` korunuyor; `res/raw/keep.xml` bildirim ikonunu koruyor.
- Konum istasyonu panelinde "Fiyat Alarmı Kur" gizlendi (alarm taze fiyat
  ister, hiç tetiklenemezdi); bant metni tek satıra sığacak şekilde kısaldı.

**Not:** Bu sürümden önceki büyüme/tutundurma analizlerinde N2/N3 hatırlatıcı
bildirimlerinin etkisi ölçülemez — hiç gönderilmediler.

---

## 1.0.6 (versionCode 9) — Kasım 2026

---

### 📋 Play Console "Yenilikler" alanına yapıştırılacak metin

```text
Shell istasyonları artık haritada: resmi fiyat kaynağı olmadığı için fiyatsız,
konum olarak görünüyor. Fiyat alarmı yalnızca fiyat gerçekten eşiğin altına
indiğinde haber veriyor. Yakıt hatırlatıcısı sabah 09:30'da geliyor. Veri
bulunmayan Şarj filtresi kaldırıldı. Ayarlar'dan hesabını tamamen
silebilirsin. Hata düzeltmeleri.
```

### 🎯 Uzun sürüm (iç kullanım)

24 Kasım 2026 denetiminin (`docs/KOD_DENETIM_ARSIVI.md` §H) uygulamaya düşen
maddeleri:

- **Shell haritada yoktu (H-K1).** 10 Kasım'da sunucu Shell'i "konum olarak
  görünür" yaptı ama 1.0.5 gösterilebilir fiyatı olmayan istasyonu haritadan
  süzüyordu; 1317 istasyon yalnızca aramada vardı. Aynı gün marka view'i Shell'i
  "veri var" saydığı için çip etkinleşmiş, dokununca boş harita + "haritayı
  kaydırarak ara" metni dönmüştü (F-K2 regresyonu). Artık `Station.isLocationOnly`
  istasyonları soluk pin olarak çiziliyor; en ucuz / en mantıklı / en yakın ve
  sürüş hedefi hesaplarına GİRMİYOR (o yakıtı satıp satmadıklarını bilmiyoruz).
  Panel "Fiyat teyit aşamasında" yerine kaynağın olmadığını söylüyor.
- **Fiyat alarmı yanlış tetikleniyordu (H-K3).** Eşik mevcut fiyatla
  dolduruluyor, koşul `<=` idi: kullanıcı eşiği değiştirmezse bir sonraki
  açılışta fiyat düşmeden "fiyatı düştü" bildirimi alıyordu. Koşul `<`.
  Diyalogdaki "sunucu tarafında tetiklenir" ve "1 ücretsiz alarm" metinleri
  gerçeği söylemiyordu; düzeltildi.
- **Hatırlatıcı 12:30'da çalıyordu (H-K4).** `timezone` paketi yerel konumu
  UTC'ye kuruyor; `Europe/Istanbul` açıkça ayarlandı.
- **Şarj çipi kaldırıldı (H-K2).** Hiçbir bot şarj fiyatı toplamıyor; çip
  her zaman boş harita döndürüyordu. Kayıtlı "Elektrik" seçimi Benzin'e taşınıyor.
- **Hesap silme (H-Y4).** "Verilerimi sil" artık Firebase hesabını da siliyor
  (gerekirse Google ile yeniden doğrulayarak); eskiden yalnızca Supabase
  satırlarını silip oturumu kapatıyordu.
- **Supabase yeni anahtar desteği (H-G1).** `.env` içinde
  `SUPABASE_PUBLISHABLE_KEY` varsa o kullanılıyor; eski `SUPABASE_ANON_KEY`
  geri düşüş olarak kalıyor.
- Küçükler: garaj bildirimindeki "eklemen" yazım hatası, onboarding'deki Shell
  fiyat vaadi, yan menüdeki "Fiyatlar kamudan alınır" metni.

Sunucu tarafında (sürüm beklemeden yayında): `terms.html` (yan menüdeki
"Kullanım Koşulları" 404 veriyordu), gizlilik politikası ve veri silme
sayfasına fiyat alarmları eklendi.

---

## 1.0.5 (versionCode 8) — Ekim 2026

---

### 📋 Play Console "Yenilikler" alanına yapıştırılacak metin

```text
Marka filtresini netleştirdik: fiyat verisi şu anda alınamayan bir marka artık
soluk görünüyor ve dokunduğunda sebebini söylüyor — boş bir haritayla baş başa
kalmıyorsun. Kaynak yeniden yayına girdiğinde o marka kendiliğinden geri
geliyor.
```

### 🎯 Uzun sürüm (iç kullanım)

14 Ekim 2026 genel sağlık taramasının (`docs/KOD_DENETIM_ARSIVI.md` §F) mobil
tarafa düşen tek maddesi. Shell'in fiyat kaynağı 9 Eylül'de öldü; zincirin her
halkası doğru çalıştı (fiyatlar `unknown` → cron istasyonları `hidden` → RLS
onları sakladı) ama **uygulama bunu bilemiyordu.**

Bilemeyişinin nedeni mimari: istasyonlar yalnızca harita görüş alanı için
çekiliyor, dolayısıyla istemci *"bu bölgede yok"* ile *"hiçbir yerde yok"*
ayrımını kendi verisinden yapamıyordu. Sonuç iki katmanlı bir kullanıcı
zararıydı:

1. Marka filtresindeki **ilk** çip (Shell) garanti boş harita döndürüyordu.
2. Boş-durum metni *"haritayı kaydırarak farklı bölgede ara"* diyerek
   kullanıcıyı **hiç var olmayan** istasyonları aramaya yönlendiriyordu.

#### Ne değişti

- Yeni `marka_kullanilabilirlik` view'i (Supabase) markaya göre **anon rolünün
  görebildiği** istasyon sayısını veriyor; `security_invoker = true` olduğu için
  RLS aynen uygulanıyor.
- Verisi olmayan marka çipi **gizlenmiyor, soluklaştırılıyor**; dokunulduğunda
  sebep söyleniyor ve filtre uygulanmıyor. Seçimi kaldırmak her zaman serbest.
- Boş-durum metni ayrıştırıldı: seçili markaların **tamamı** karanlıksa
  "kaydırmak sonucu değiştirmez", **kısmen** karanlıksa eski metin korunuyor
  (orada kaydırmak hâlâ işe yarar).
- Erişilebilirlik: soluklaştırma görsel bir sinyal olduğu için durum ayrıca
  `Semantics` etiketiyle sözle söyleniyor.

#### Tasarım kararları

- **Fail-open.** `fetchBrandAvailability()` `null` dönerse (sorgu başarısız ya
  da hiç satır yok) hiçbir çip kısıtlanmaz. Yanlış bir "veri yok" etiketi
  *çalışan* bir markayı kullanıcıdan saklar; eksik etiket yalnızca eski
  davranışa döner. Hata maliyeti asimetrik, davranış da öyle.
- **Sabit kodlu Shell istisnası YOK.** Kaynak dönünce istasyonlar `visible`
  olur, view onları saymaya başlar ve çip kendiliğinden etkinleşir. Geri
  alınacak geçici yama bırakılmadı; bu bir testle kilitli.

#### Bağımlılıklar

Mevcut kısıtlar içindeki 25 paket güncellendi (`shared_preferences`,
`url_launcher`, `xml` vb.). **`google_sign_in` 6→7 BİLİNÇLİ OLARAK ERTELENDİ:**
7.0 singleton + zorunlu `initialize()` + ayrılmış yetkilendirmeyle tam bir API
yeniden yazımı, cihazda test edilmesi gerekir ve zorlayıcı bir tarih yok
(changelog'daki deprecation web JS SDK'sıyla ilgili, Android'le değil). Acil
bir kullanıcı düzeltmesini test edilemeyen bir auth SDK geçişiyle paketlemek,
bilinen bir hatayı bilinmeyenle takas etmek olurdu. Aynı gerekçe
`firebase_*` 2.x→4.x için de geçerli.

#### Doğrulama

`scripts/release_check.ps1 -BuildAab` tam geçti: canlı backend health check,
`ops_report` (canlıya karşı), backend birim testleri, `flutter analyze`,
**50/50 Flutter testi**, obfuscate'li AAB derlemesi ve AAB imza doğrulaması.

---

## 1.0.4 (versionCode 7) — Ağustos 2026

---

### 📋 Play Console "Yenilikler" alanına yapıştırılacak metin

```text
Küçük ama önemli bir düzeltme: tanıtım ekranını "Atla" ile geçenlerde de artık
Garajım paneli açılıyor, aracını eklemek bir dokunuş uzağında. Akıllı öneri
metnini de netleştirdik: LPG'li veya dizel aracın varsa sana en uygun
istasyonu gösteririz.
```

### 🎯 Uzun sürüm (iç kullanım)

W1 taban ölçüm raporunda (`docs/arsiv/baseline.md`) `garage_vehicle_set` %18,3 ile kırmızı
alarm eşiğinin altında çıktı. Kök neden koddaydı: onboarding'te "Atla"ya
basanlarda `openGarageOnStart` bayrağı hiç set edilmiyordu, bu yüzden Garajım
paneli kimseye gösterilmiyordu. Onboarding'i bitirenlerin zaten **%75'i** araç
giriyor — panel iyi çalışıyor, sorun ona hiç ulaşılamamasıydı.

- `_skip()` artık haritaya `openGarageOnStart: true` ile geçiyor; Atla artık
  yalnızca tanıtım sayfalarını atlıyor, garaj adımını atlamıyor.
- 2. sayfadaki araç-değeri metni somut bir örnekle (LPG/dizel eşleşmesi)
  güçlendirildi.

#### Kök neden — kod kanıtı

Bulgu 7 Ağustos 2026'da W1 huni analizinden çıktı; `onboarding_completed` %30,7
ve `garage_vehicle_set` %18,3'ün **tek bir sorun** olduğu kod okumasıyla saptandı:

- `onboarding_screen.dart` — "Atla" butonu 3 sayfanın hepsinde sağ üstte, en
  görünür konumda duruyordu.
- `_skip()` — Atla'ya basınca `openGarageOnStart` hiç `true` olmuyordu, garaj
  bottom sheet'i hiç açılmıyordu. Atla, tanıtımı ve araç girme adımını aynı anda
  iptal ediyordu.
- `_complete()` — onboarding'i bitirenlerde `openGarageOnStart: true` ile harita
  açılıyor, garaj modalı otomatik tetikleniyordu (`modern_map_screen.dart`).
- Garaj adımı zaten tamamen opsiyonel bir bottom sheet (`garage_modal.dart`,
  dışarı tıklayıp kapatılabiliyor) — zorunlu hale getirmeye gerek yoktu, sadece
  gösterilmesi gerekiyordu.

#### Test notu (bilinçli kapsam kararı)

`flutter analyze` temiz, 45 unit testin tamamı geçiyor. Bu ekrana özgü otomatik
**widget testi eklenmedi**: `AnalyticsService`, `FirebaseAnalytics.instance`
üzerinden statik bir singleton'a bağlı ve repoda hiç widget-test altyapısı yok.
Doğru Firebase mock'unu (Pigeon kanalı) kurmak, 2 satırlık bir yönlendirme
düzeltmesine göre orantısız bir altyapı yatırımı olurdu. Değişiklik bunun yerine
gerçek cihazda elle doğrulandı (Atla → garaj paneli açılıyor).

#### Örneklem uyarısı

Düzeltme yapıldığında n çok küçüktü (28 kurulum/30 gün, 12 onboarding tamamlama).
Yön doğru görünüyor ama etkisi hakkında kesin sonuç çıkarmadan önce yayın
sonrası en az bir hafta gözlemlenmeli.

### 🔧 Teknik not — AAB hedef platformları

Bu sürüm `--target-platform android-arm,android-arm64` ile, x86_64 dışarıda
bırakılarak derlendi. **Bu bayrak bir daha kullanılmaz:** eklentilerin x86_64
kütüphaneleri pakette kaldığı için Play uygulamayı o cihazlara (Chromebook,
bazı tabletler) yine dağıtır ve uygulama açılışta çöker. 1.0.6 ve 1.0.7 de
böyleydi. Üç işlemci türü birlikte derlenir, `scripts/verify_aab_abis.ps1`
denetler.

---

## 1.0.3 (versionCode 6) — Ağustos 2026

---

### 📋 Play Console "Yenilikler" alanına yapıştırılacak metin

> Play Console'un **What's new** alanı dil başına **500 karakterle** sınırlıdır.
> Aşağıdaki metin bu sınıra göre yazıldı (≈470 karakter).

```text
Bu sürümde Fullet çok daha geniş bir haritayla geliyor.

• 6.000'i aşkın istasyon: envanter iki katından fazla büyüdü, çok daha fazla ilçede
  yakınındaki istasyonu görüyorsun.
• Tertemiz harita: aynı istasyonun tekrar eden kayıtları birleştirildi, kopya kalmadı.
• Şeffaf fiyat: her fiyatın kaynağı artık açıkça yazıyor — "Ankara geneli ilan fiyatı"
  gibi. Doğrulayamadığımız fiyatı göstermiyoruz.
• Android 16 uyumu, daha akıcı harita ve hata düzeltmeleri.
```

---

### 🎯 Uzun sürüm (store listing / basın / iç kullanım)

**Fullet 1.0.3 — Daha geniş harita, daha dürüst fiyat**

Bu sürümde tek bir şeye odaklandık: **haritadaki verinin doğru ve eksiksiz olması.**

#### ⛽ Envanter iki katından fazla büyüdü

Fullet artık Türkiye genelinde **6.000'i aşkın** akaryakıt istasyonu tanıyor. Opet,
Petrol Ofisi ve Aytemiz envanterleri baştan sona yeniden toplandı; daha önce yalnızca
birkaç yüz istasyonun göründüğü markalarda kapsam binlere çıktı. Küçük ilçelerde ve
şehirlerarası yollarda artık çok daha fazla seçenek görüyorsun.

#### 🧹 Kopya kayıtlar tarihe karıştı

Aynı istasyonun haritada iki-üç kez görünmesine yol açan yinelenen kayıtlar
birleştirildi ve kopya üretiminin kaynağı kapatıldı. Harita artık **sıfır kopya** ile
çalışıyor: gördüğün her pin gerçek ve tek bir istasyon.

#### 🔍 Fiyatın kaynağı artık açıkça yazıyor

En önemli yenilik bu. Türkiye'de akaryakıt fiyatları büyük ölçüde **il bazında** ilan
edilir; markanın tek tek istasyon fiyatı yayınlaması istisnadır. Eskiden ekranda
"Doğrulanmış fiyat" yazıyordu — bu, istasyona özel bir kesinlik ima ediyordu.

Artık her fiyatın yanında kapsamı yazıyor:

- **"✓ Ankara geneli ilan fiyatı"** → markanın o il için ilan ettiği fiyat
- **"✓ İstasyondan doğrulandı"** → gerçekten o istasyona ait fiyat

Ve şu kuralı değiştirmedik: **doğrulayamadığımız fiyatı hiç göstermiyoruz.** Bayat ya
da şüpheli bir fiyat, tahmin edilip gösterilmek yerine gizlenir. Fullet'in sana yanlış
istasyonu göstermemesi, çok istasyon göstermesinden daha önemli.

#### 🔎 Arama artık gerçekten "en yakın"ı gösteriyor

Yaygın markalarda (Shell, Opet, Petrol Ofisi) arama sonuçları, mesafeye göre
sıralanmadan önce kırpılıyordu. Sonuç: sana 2 km ötedeki istasyon, listede hiç
görünmeyebiliyordu — üstelik liste sıralı göründüğü için bunu fark etmen mümkün
değildi. Düzeltildi; artık listedeki 50 sonuç gerçekten en yakın 50 sonuç.

#### 📱 Android 16 uyumu ve arayüz iyileştirmeleri

- Android 16'nın yeni tam ekran (edge-to-edge) kurallarına tam uyum: istasyon detay
  paneli, yan menü ve harita düğmeleri sistem çubuklarının altında kalmıyor.
- Uzun sürüşlerde bellek kullanımı sabitlendi: harita ikonu önbelleği artık sınırlı.
- Çeşitli hata düzeltmeleri ve kararlılık iyileştirmeleri.

---

### 🔧 Teknik değişiklikler (kullanıcıya görünmeyen)

| Alan | Önce | Sonra |
|---|---|---|
| `minSdkVersion` | 21 (Android 5.0) | **24 (Android 7.0)** |
| `targetSdkVersion` | 35 | **36 (Android 16)** |
| Android Gradle Plugin | 8.2.1 | **8.11.1** |
| Gradle | 8.7 | **8.14** |
| Kotlin | 1.9.22 | **2.3.10** |
| NDK | 25.1.8937393 | **27.0.12077973** |
| Marker ikon önbelleği | sınırsız (bellek sızıntısı) | **300 girişli LRU** |
| Arama kırpması | sıralamadan önce (hatalı) | **sıralamadan sonra** |
| `flutter_lints` | ^2.0.0 | **^6.0.0** |
| `dart analyze` | 77 bulgu | **0 bulgu** |
| R8 küçültme / kaynak temizliği | kapalı | **açık** |
| Dart sembol gizleme | kapalı | **açık** (`--obfuscate`) |
| Async crash raporlama | yok | `PlatformDispatcher.onError` → Crashlytics |
| `google_maps_flutter` | 2.5.3 | **2.14.2** |
| Teşhis logları | `debugPrint` (release'de de yazıyordu) | `appLog()` → yalnızca debug |
| `android.enableJetifier` | true | kaldırıldı |

> ⚠️ **minSdkVersion 24:** Android 5.0 ve 5.1 çalıştıran cihazlar bu sürümden itibaren
> güncelleme alamaz. Bu karar bilinçli olarak verildi (4 Ağustos 2026).

---

### 📌 Yayın öncesi hatırlatma

Bu sürüm Play'e yüklenmeden önce `GOOGLE_PLAY_LAUNCH_CHECKLIST.md` içindeki bloklayan
işler tamamlanmalıdır — özellikle **upload keystore** ile imzalama.
