# Fullet Backend Runbook

Bu dosya canlı Supabase backend'ini güvenli çalıştırmak için kısa operasyon rehberi.

## 1. Şema ve Migration

Şemanın tek doğruluk kaynağı `supabase/migrations/`. Yeni değişiklik oraya
zaman damgalı dosya olarak yazılır ve Supabase Dashboard > SQL Editor'da
çalıştırılır (yerelde Supabase CLI yok).

Canlıyı okumak için `database/canli_sema_okuma.sql` kullanılır: salt okurdur ve
tek bir JSON hücresi döndürür. Dosyalar canlının kanıtı değildir; şema hakkında
bir iddiada bulunmadan önce canlıyı okuyun.

Migration'a henüz alınmamış canlı yapılar (pg_cron işleri, admin gözlem
tabloları) `database/` altındadır. Liste ve
açık sorular (ör. tazelik eşiği canlıda 12 mi 18 saat mi) `database/README.md`'de.

**`database/arsiv/` altındaki hiçbir betiği çalıştırmayın.** Bu bölüm eskiden
`production_hardening.sql` → `add_status_columns.sql` → `create_postgis_rpc.sql`
→ `rls_policies.sql` sırasını öneriyordu. O betikler kaldırılmış `push_tokens`
tablosunu geri kurar ve harita RPC'lerini `search_path` sabitlemeden yeniden
tanımlar; 20 Aralık 2026'da arşivlendi.


## 2. Health Check

```powershell
$env:FULLET_DRY_RUN = "1"   # elle koşu canlı alarmları açıp kapatmasın
python scraper\backend_health_check.py
```

Beklenen final:

```text
[OK] backend health: all checked items passed
```

## 3. Operasyon Raporu

Marka marka aktif istasyon, fiyat ve son güncelleme durumunu görmek için:

```powershell
$env:FULLET_DRY_RUN = "1"   # elle koşu canlı alarmları açıp kapatmasın
python scraper\ops_report.py
```

Beklenen final:

```text
[OK] Live data operations report is clean.
```

### Hangi sayıya güvenilir: `Shown` vs `Active`

Tablonun **ilk** sütunu `Shown` ve bu kasıtlı — raporu okuyanın güvenmesi
gereken sayı budur:

| Sütun | Ne söyler |
|---|---|
| **`Shown`** | **Kullanıcının gerçekten görebildiği** istasyon sayısı (`visibility_status` RLS allowlist'inde) |
| `Active` | Veritabanındaki `aktif=true` satır sayısı |

İkisi ayrışabilir ve ayrıştığında alt tarafta şu satır çıkar:

```text
  -> 1309 aktif istasyon KULLANICIYA GÖRÜNMÜYOR (envanterin %18,7'i; ...)
```

**Neden bu ayrım var:** 14 Ekim 2026 denetimine kadar rapor yalnızca `Active`
basıyordu. Shell kaynağı 9 Eylül'de ölünce cron 1309 istasyonu `hidden` yaptı,
ama rapor 33 gün boyunca `Total active stations: 6992` demeye devam etti — yani
ürünün beşte biri karanlıkken bakılan rakam sakin görünüyordu
(bkz. `docs/KOD_DENETIM_ARSIVI.md` §F-Y1).

Bir markanın `Shown` değeri **0** olup `Active` değeri pozitifse uyarı açılır.
**Kısmi** fark uyarı üretmez (olağan dalgalanma; her koşuda basmak sahte alarm
gürültüsü olurdu) — bu durumda sayıya `Shown` sütunundan bakın.

> `USER_VISIBLE_STATUSES` (`scraper/models.py`) harita RPC'lerinin ve canlıdaki
> "public read istasyonlar" politikasının durum listesiyle **birebir aynı** olmak
> zorundadır. `test_ops_report.py` RPC'leri tanımlayan migration'larla
> karşılaştırır. Politikanın durum listesi yalnızca canlıda ve `database/arsiv`'de
> var; migration'daki politika `aktif = TRUE` ile yetinir.

## 4. Botları Test Et

Veritabanına yazmadan tüm botları dene:

```powershell
$env:FULLET_DRY_RUN='1'
$env:FULLET_ALLOW_DB_WRITE='0'
python scraper\run_all_bots.py
```

## 5. Canlı Veri Yaz

Canlı yazma bilinçli kilitli. Gerçek resmi veriyi yazmak için:

```powershell
$env:FULLET_DRY_RUN='0'
$env:FULLET_ALLOW_DB_WRITE='1'
python scraper\run_all_bots.py --mode prices
```

## 6. Otomasyon Planı

GitHub Actions dosyası: `.github/workflows/otopilot.yml`

- Fiyat botları: günde 4 kez, Türkiye saatiyle yaklaşık `00:20`, `06:20`, `12:20`, `18:20`.
- Haber botu: günde 2 kez, Türkiye saatiyle yaklaşık `08:50`, `20:50`.
- İstasyon envanteri: haftada 1 kez, pazar yaklaşık `04:40`.
- Manuel çalıştırma: GitHub Actions > Fullet Data Automation > Run workflow.

**Koşuları kim başlatır:** Supabase (`pg_cron` → `private.otopilot_tetikle` →
GitHub `workflow_dispatch`, migration `20261223130000`). GitHub'ın kendi
zamanlaması 40 dakika sonraki yedektir ve saatlerce gecikebilir; Supabase'in
başlattığı koşu başarılıysa ya da sürüyorsa kendini atlar (`yedek_kosu.py`).

Kurulum, SQL Editor'da sırayla:

1. GitHub → Settings → Developer settings → Fine-grained tokens: yalnızca bu depo,
   yalnızca "Actions: Read and write", süre 1 yıl.
2. `select vault.create_secret('<anahtar>', 'github_dispatch_token');`
3. Migration `20261223130000`.
4. Deneme: `select private.otopilot_tetikle('health');` Actions'ta birkaç saniyede
   "Otopilot health" görünmeli.
5. İş akışını (yeni saatler ve `yedek` işi) hemen ardından main'e alın. Önce
   alınırsa alarm SQL kurulana dek açık kalır; geç alınırsa her dilim iki kez koşar.

Sonraki dilimde bakılacaklar: "Otopilot prices" dilimden sonraki 5 dakika içinde
başlar, yedek koşuda `scrape` atlanır, alarm açılmaz,
`select jobname, schedule from cron.job where jobname like 'fullet-otopilot-%';`
üç satır döndürür.

"Otopilot zamanında başlatılamadı" alarmını yedek koşu açar. Nedeni bulmak için:

```sql
select private.otopilot_tetikle('health');   -- hata verirse neden mesajdadır
-- birkaç saniye sonra:
select status_code, error_msg, content from net._http_response order by id desc limit 1;
select status, return_message, start_time from cron.job_run_details
where jobid in (select jobid from cron.job where jobname like 'fullet-otopilot-%')
order by start_time desc limit 5;
```

`204` (ya da `200`) başarıdır. `401`: anahtarın süresi dolmuş; yenisini üretip
`select vault.update_secret((select id from vault.secrets where name = 'github_dispatch_token'), '<anahtar>');`
çalıştırın. `403` ya da `404`: anahtarın depo ya da Actions izni eksik.
Alarm, Supabase'in (ya da elle) başlattığı sonraki koşuda kapanır.

Zamanlayıcıyı durdurmak:
`select cron.unschedule(jobname) from cron.job where jobname like 'fullet-otopilot-%';`

**Bekçi** (migration `20261226120000`, son hâli `20261226230000`): öbür alarmları GitHub koşuları açar; GitHub
hiç koşu başlatmazsa haber verecek kimse kalmazdı. pg_cron her yarım saatte
`private.bekci()` ile son fiyat koşusunun yaşına bakar, 8 saati geçerse alarm açar.
Discord mesajı için adres Vault'ta durur; yoksa alarm yalnızca Fullet Durum'da görünür:
`select vault.create_secret('<webhook adresi>', 'discord_webhook_url');`

```sql
select private.bekci();   -- 'calisiyor' beklenir

-- Bekçi ya da Discord adresi değişirse: koşular durmuş gibi dene. Hata vererek biter, bu yüzden
-- her şey geri alınır (alarm kalmaz, mesaj gitmez). Beklenen: "alarm açıldı, Discord'a gönderildi";
-- "gönderilemedi" Vault'taki adresin bozuk olduğunu söyler. "Gönderildi" yalnızca kuyruğa
-- alındı demektir; gerçek bir alarmdan sonra Discord'un yanıtı (204 olmalı;
-- yanıtlar birkaç saat sonra silinir). Bekçi alarmı zaten açıksa deneme adresi sınamaz:
--   select status_code, error_msg, created from net._http_response order by created desc limit 5;
do $$
begin
  update public.bot_runs set started_at = started_at - interval '1 day' where started_at > now() - interval '1 day';
  raise exception 'deneme sonucu: %', private.bekci();
end $$;
```

Alarm açıldıysa GitHub Actions'ın açık olduğuna ve "Otopilot prices" koşularına bakın.
Durdurmak: `select cron.unschedule('fullet-bekci');`

GitHub Actions secrets:

```text
SUPABASE_URL
SUPABASE_SERVICE_ROLE_KEY
SUPABASE_ANON_KEY
DISCORD_WEBHOOK_URL          (alarm kanalı, §10.6)
FIREBASE_SERVICE_ACCOUNT     (zam bildirimleri, B8; isteğe bağlı)
```

`FIREBASE_SERVICE_ACCOUNT`: Firebase konsolu → Proje ayarları → Hizmet hesapları
→ "Yeni özel anahtar oluştur" ile inen JSON dosyasının **tamamı**, tek değer
olarak. `project_id`, `client_email` ve `private_key` alanları gerekir. Hesabın
rolü yalnızca bildirim göndermeye yetmeli ("Firebase Cloud Messaging API Admin").
Secret yokken bildirim kararları gönderimsiz ("kuru") yazılır. Secret varken
bozuksa kararlar "planlandi" yazılır, gönderim kırmızıya döner ve mesajlar hâlâ
doğruysa sonraki karara kalır: ekledikten sonraki ilk zam bildirimini izleyin.

`SUPABASE_KEY` eski uyumluluk için fallback olarak kullanılabilir. Bu değer
service-role key ise botlar yazabilir; anon key ise canlı yazma doğrulaması
fail eder. RLS health check için `SUPABASE_ANON_KEY` ayrıca eklenmelidir.

Manuel modlar:

```powershell
python scraper\run_all_bots.py --mode prices
python scraper\run_all_bots.py --mode stations
python scraper\run_all_bots.py --mode news
python scraper\run_all_bots.py --mode all
```

Haberler `prices` kipinde de okunur (günde altı kez); orada haberin düşmesi koşuyu
başarısız saymaz.

### Yayın verisi (B8): zam akışı ve il fiyat özeti

Fiyat ve haber koşularının sonunda `scraper/yayin_verisi.py` veritabanından
okur ve uygulamanın ve web sayfalarının okuyacağı durağan dosyaları üretir (alan
tanımları modülün başında). Shell, Aytemiz ve TotalEnergies'in il LPG fiyatını dağıtıcıların
sitelerinden (`lpg_siteleri.py`), okunamayanı EPDK'dan (`epdk_lpg.py`) ekler; veritabanına yalnızca bu okumanın alarmını yazar:

- `ozet.json`: zam akışı, haberden beklenen değişimler, il listesi;
- `il/<il>.json`: il × yakıt × marka fiyatı, son değişim, son doğrulama.

Dosyalar `https://yakupefecaliskann.github.io/Fullet/veri/v1/` altında
yayınlanır: otopilot'un `pages` işi `admin-panel-pages.yml`'yi çağırır, site
durum uygulamasıyla birlikte yeniden derlenir. `yayin-verisi` artifact'ı
(7 gün) koşunun kopyasıdır. 78'den az il okunursa dosya üretilmez, otopilot
koşusu kırmızıya döner ve site bir önceki veriyle kalır. Anon anahtar yetmez:
`fiyat_gecmisi` taraması anon rolünün sorgu süre sınırına takılır; bu yüzden
service anahtarıyla otopilot işinde üretilir.

Aynı yayında `scraper/il_sayfalari.py` bu veriden arama motorları için 81 ilin
sayfasını (`/fiyat/<il>/`) ve `sitemap.xml`'i üretir. Adım düşerse iş yeşil kalır,
önbellekteki önceki sayfalar yayınlanır ve "İl sayfaları üretilemedi" alarmı açılır:
"Build province pages" adımına bakın.

Aynı koşuda `scraper/bildirim.py karar` zam ve indirim bildirimlerini seçer
(kurallar, konu adları ve dosya biçimleri modülün başında):

- `v1/bildirimler.json` yayının içindedir: uygulamanın bildirim akışı ve bir
  sonraki kararın "bunu zaten bildirdim" kaydı.
- `gonderilecek.json` yayının dışındadır: Firebase'e gidecek mesajlar.
- Önceki akış son yayının Actions önbelleğinden okunur. Anahtar
  `yayin-v1-s<SURUM>-<run_id>-<run_attempt>`; `s<SURUM>` bildirimler.json
  biçiminin sürümüdür (bildirim.py `SURUM`, test_bildirim iki iş akışıyla
  eşleştiğini denetler). Canlı siteden okunmaz: Pages CDN'i 10 dakika önbelleğe
  alır ve sorgu dizesini yok sayar. Önbellekte kayıt yoksa ilk kurulumdur: o
  anki olaylar gönderilmeden yazılır (en kötü hâl bir bildirimin kaçması; çift
  bildirim değil) ve uygulamadaki bildirim geçmişi sıfırlanır.
- 22:00–08:00 arasında (TSİ) karar verilmez: önceki akış olduğu gibi yayınlanır,
  günlükte "Sessiz saatler" yazar. Gece uygulanan zammın bildirimini 08:50 haber
  koşusu gönderir (yaklaşık 08:54); o koşu düşerse sonraki koşu gönderir.
- Denenen her gönderimde Google'ın kaç mesajı kabul ettiği `bot_runs`'a yazılır (`bildirim.py`,
  `targets_ok`/`targets_total`; boş `targets_ok`: iş yarıda düştü,
  sonuç bilinmiyor; yeniden çalıştırma kayıt yazmaz). Fullet Durum "Son bildirim
  gönderimi" satırı bunu okur. Kabul, telefona ulaştı demek değildir.
- `FIREBASE_SERVICE_ACCOUNT` yoksa kararlar `"gonderim": "kuru"` yazılır, mesaj
  üretilmez.
- Karar düşerse (önceki akış okunamaz ya da bozuk) fiyat verisi yine yayınlanır;
  bildirim akışı yayınlanmaz, hiçbir şey gönderilmez, adım kırmızı kalır.
  Sonraki koşu akışı önbellekte bulamaz ve ilk kurulum gibi karar verir; bozuk
  kayıt böylece kendiliğinden düzelir.
- Gönderim Pages iş akışının ayrı `gonder` işindedir (npm yok, bağımlılıklar
  hash'li `requirements-bildirim.txt`). Yalnızca yayın başarılı olduktan ve
  önbellek kaydı doğrulandıktan sonra koşar. Kayıt doğrulanamazsa iş kırmızıya
  döner ve hiçbir şey gönderilmez; sonraki koşu yeniden karar verir.
- Gönderim yarıda düşerse iş kırmızıya döner. Telefona gitmediği kesin olan
  mesajlar (denenmeyen, bağlantı kurulamayan, 400, 404 ve 504 dışındaki HTTP hatası)
  `bildirim-kalan-v1-<run_id>-<run_attempt>` önbelleğine yazılır; sonraki karar
  hâlâ doğru olanları güncel fiyatla gönderir. Yanıtı gelmeyen istek yeniden
  denenmez (Firebase almış olabilir). İş gönderim adımından önce düşerse (ör.
  kurulum), koşucu ölürse ya da önbellek kaydı yazılamazsa kalan kaydı oluşmaz;
  o bildirimler kaybolur.
  **Pages işini ya da gonder işini yeniden çalıştırmak bir şey göndermez:**
  karar ile gönderimin deneme numarası farklıysa ya da karar 2 saatten eskiyse
  bildirim.py reddeder (ilk denemede giden konulara ikinci kez giderdi). Bütün
  otopilot koşusu yeniden çalıştırılırsa karar o denemede yeniden verilir ve
  önceki akışa göre yalnızca gitmemiş olanlar gider.
- Eski bir koşunun Pages işi yeniden çalıştırılırsa verisi son yayından eskidir
  (`ozet.json` `olusturma`); yayın durur.
- Durum uygulamasının kendi yayını (`admin_panel/**` push'u ya da elle) veriyi
  önbellekteki son yayından taşır. Önbellekte kayıt yok ama canlıda veri varsa
  yayın durur (veriyi silmemek için): bir fiyat koşusunu bekleyin ya da
  otopilot'u `prices` modunda çalıştırın.
- Bütün Pages yayınları tek sırada (`fullet-pages`). Sırada bekleyen yayın
  daha yenisiyle değişir; düşen otopilot yayınının kararını sonraki koşu verir.
- otopilot, Pages iş akışını `uses:` ile çağırır: `admin-panel-pages.yml`'deki
  bir hata (ör. izinlerin `pages` işininkini aşması) otopilot'un **hiç
  başlamamasına** yol açar; botlar, sağlık kontrolü ve alarm da koşmaz. O
  dosyayı değiştiren her birleştirmeden sonra sonraki otopilot koşusunu izleyin.

Alarmlar (`scraper/yayin_alarmi.py`, otopilot'un `yayin_alarmi` işi): yayın
verisinin üretilmeye çalışıldığı her koşudan sonra beş adımın sonucuna bakar.
`system_alerts`'e (kaynak `yayin`) yazar; Fullet Durum'da görünür, Discord'a
yalnızca alarm yeni açıldığında düşer. Her adımın kendi alarmı var ve o adım
düzelince kapanır; alarm mesajındaki koşuyu açıp kırmızı adıma bakın.

- "Yayın verisi üretilemedi" (hata): veri üretilemedi (ör. 78'den az il) ya da
  artifact yüklenemedi. Site önceki veriyle kaldı, bildirim kararı yayınlanmadı.
- "Bildirim kararı verilemedi" (uyarı): veri bildirimsiz yayına gönderildi. O
  yayın başarılıysa sonraki koşu ilk kurulum gibi karar verir. Tekrarlıyorsa
  önbellek kaydına bakın (aşağıda Kurtarma).
- "Uygulama verisi yayınlanamadı" (hata): Pages iş akışının `deploy` işi düştü.
  - Kırmızı adım yayından (deploy-pages) önce ya da yayının kendisiyse site
    önceki veriyle kaldı.
  - Kırmızı adım kayıt doğrulamasıysa site YENİ veriyle yayında ama önbellekte
    kaydı yok: sonraki `admin_panel` push'u eski veriyi geri koyar. Bir sonraki
    başarılı fiyat ya da haber koşusu düzeltir; o zamana kadar push yayını
    yapmayın.
- "Bildirim gönderimi başarısız" (hata): `gonder` işi düştü ya da süresi doldu.
  Bildirimlerin bir kısmı gitmiş olabilir; kalan kaydı yazılabildiyse gitmeyenleri
  sonraki karar gönderir (gece düşerse sabah 08:50). Neden sürüyorsa (ör. bozuk Firebase anahtarı) alarm açık kalır.
- "İl sayfaları üretilemedi" (uyarı): `/fiyat/<il>/` sayfaları önceki yayındaki
  hâliyle kaldı; uygulama verisi etkilenmez.

Bilinen sınırlar:

- LPG zammı yalnızca Petrol Ofisi'nden izlenir: o kaynağın tek koşuluk bir hatası
  81 il konusuna bildirim olarak gider. zam_tespiti'nin şüpheli kuralı (oran)
  büyük sıçramayı ayırır, küçük bir hatayı ayıramaz.
- İkinci marka olaya 34 saatten (bir gün ve sessiz saatler) sonra katılırsa olay
  bildirilmez (bildirim.py).
- Bildirim gittiği anda CDN 10 dakikaya kadar eski `ozet.json` verebilir;
  uygulama bildirime dokunulunca bunu hesaba katmalı.
- Zamanlanmış koşu hiç başlamazsa (GitHub atlarsa) hiçbir iş koşmaz. Fiyat koşuları
  8 saat durursa Bekçi alarm açar; kaçan haber ve istasyon koşusu alarm açmaz,
  `/veri/v1` tazeliğini Fullet Durum gösterir. Koşuyu Supabase pg_cron
  başlatır, otopilot.yml'deki cron'lar 40 dakika sonraki yedektir.
- `deploy` işinin zaman aşımı GitHub'da "cancelled" görünürse sırada
  değiştirilen yayından ayırt edilemez: alarm açılmaz, tazelik gösterir.

Kurtarma:

- Önbellek kaydını silmek (ör. bozuk bir kayıt ya da biçim değişikliği):
  `gh cache list --key yayin-v1-` ile bakın, `gh cache delete <anahtar>` ile
  silin. Sonraki koşu ilk kurulum gibi davranır; push yayını o koşuya kadar
  durur (canlıda veri var, önbellekte yok).
- Geri alma: bu değişikliğin birleştirme commit'ini `git revert` edin. Revert
  Pages iş akışına dokunduğu için push yayınını kendisi tetikler: site eski iş
  akışıyla `/veri`'siz yayınlanır, `/veri/v1` hemen kalkar. Uygulama
  `/veri/v1`'i okumaya başladıktan sonra geri alma uygulamayı bozar.
- Alarm işi geri alınırsa açık kalmış `yayin` alarmlarını kapatacak kimse
  kalmaz. SQL Editor'de kapatın:
  `update public.system_alerts set status = 'resolved', resolved_at = now()
  where source = 'yayin' and status = 'open';`

Yerelde (salt okuma; karar yerel klasöre yazar, hiçbir şey göndermez):

```powershell
cd scraper
python yayin_verisi.py --gun 14 --klasor ..\yayin\v1  # --onceki <klasör>: okunamayan LPG'yi önceki yayından taşır
# -f: canlıda akış yoksa 404 sayfası dosyaya yazılmaz, karar ilk kurulum olur
curl.exe -sf -o ..\yayin\onceki.json https://yakupefecaliskann.github.io/Fullet/veri/v1/bildirimler.json
python bildirim.py karar --klasor ..\yayin --onceki-dosya ..\yayin\onceki.json --kalan-dosya ..\yayin\kalan.json
```

## 6.1 Bakım Araçları (elle çalıştırılır, otomasyonda yoktur)

Bu iki araç zamanlanmış workflow'un parçası **değildir** ve hiçbir yerden
çağrılmaz — kodda referansları olmadığı için "ölü kod" sanılmaya açıktırlar,
silmeyin. İkisi de varsayılan olarak DRY-RUN'dır; yazmak için
`FULLET_ALLOW_DB_WRITE=1` gerekir.

```powershell
python scraper\purge_inactive_stations.py   # 30+ gündür dokunulmamış pasif istasyon kayıtlarını siler
python scraper\merge_duplicate_stations.py  # aynı istasyonun yinelenen kayıtlarını birleştirir
```

`purge_inactive_stations.py` neden gerekli: elle pasife alınan (`aktif=False`) ve
hiçbir botun yeniden dokunmadığı kayıtlar sonsuza kadar birikir. 30 gün eşiği,
haftalık envanter koşusunun dört turudur. Botlar istasyonu pasife çekmez.

**`aktif=False` yazmak istasyonu kalıcı olarak kapatmaz.** Fiyat yazma yolları
pasif kaydı da hedef alır: iline fiyat gelen istasyon sonraki fiyat koşusunda
yeniden açılır.

## 7. Kaynak Kuralı

Fullet canlıya sahte fiyat veya tahmini istasyon basmaz. Fiyatlar resmi
kaynaklardan, koordinatlar resmi istasyon envanteri/locator kaynaklarından
gelmelidir.

## 7.1 Ölen Bir Kaynak — `scraper/known_outages.py`

Bir kaynak sitesi kalıcı olarak kapandığında (Shell `/pompatest/`, 9 Eyl 2026)
kodda düzeltilecek bir şey yoktur, ama düzeltilmeden bırakmak da olmaz: bot her
koşuda başarısız olur ve **pipeline kalıcı kırmızıya döner**. Kırmızı sabitlenince
sinyal olmaktan çıkar — başka bir bot kırılsa kimse fark etmez (bkz.
`docs/KOD_DENETIM_ARSIVI.md` Bölüm E).

Çözüm, botu "tolere edilenler" listesine atmak **değildir** (o liste tam bu
yüzden boşaltıldı). Bunun yerine `scraper/known_outages.py`'ye bir kayıt eklenir:

```python
KnownOutage(
    bot="ornek_bot.py", brand="Örnek",
    url="https://...", reason="Kaynak neden öldü, hangi alternatifler elendi",
    since=date(2026, 9, 9), review_by=date(2026, 10, 31),
)
```

Kaydın üç sınırı vardır ve üçü de kasıtlıdır:

1. Yalnızca botun **çalışma anında doğruladığı** ölü kaynağı (`EXIT_SOURCE_GONE`)
   susturur. Parser kırılıp 0 kayıt dönerse pipeline yine kırmızıdır.
2. `review_by` geçince susturmayı bırakır; sağlık kontrolü yeniden kırmızı olur.
3. Bot iyileşirse sağlık kontrolü kırmızıya döner ve **kaydın silinmesini** ister.

Bot rotasyondan ÇIKARILMAZ: rotasyonda kaldığı sürece her koşuda kaynağı yoklar,
yani "kaynak geri döndü mü?" tespiti de sürer. Kaynak dönerse
`database/auto_price_staleness.sql` JOB 5b gizlenen istasyonları bir saat içinde
kendiliğinden `visible` yapar.

## 7.1.1 Fiyat kaynağı düşerse otomatik yedek — `scraper/yedek_fiyat.py`

EPDK servisi her yanıtında Petrol Ofisi, TotalEnergies, Aytemiz, Türkiye
Petrolleri ve (2 Ocak 2027'den beri) Shell'in bildirimlerini de verir; `epdk_bot.py` bunları dosyaya yazar. Servis
kapalıysa sorgu sayfasına yalnızca botu düşen marka sorulur. Bu markalardan birinin botu iki denemede
de düşerse (ya da kaynağı `known_outages.py`'de kapalıysa) `run_all_bots.py` aynı
koşuda benzin ve motorinini EPDK'dan sürdürür. Bot düzelince sonraki koşu kendi
kaynağına döner; elle bir şey yapılmaz. Bot düştüyse koşu yine kırmızı biter: yedek,
arızayı gizlemez (`known_outages.py`'deki bilinen arıza koşuyu kırmızı yapmaz).

Yazma kuralları modülün başındadır. 25 Aralık 2026 provası (dört bot birden düşmüş
gibi, canlı veri, yazmadan): hiçbir fiyat değişmedi; taze kalan satır PO %96,
TotalEnergies %95, Aytemiz %98, TP %52. Yedeği olmayanlar:

- PO ve Aytemiz Çanakkale, PO ve TotalEnergies Balıkesir, Aytemiz Yalova: EPDK il
  fiyatı ana karanınkinden yüksek, atlanır.
- TP'nin EPDK'da bildirimi olmayan illeri (yalnızca 29 bölge var).
- EPDK 24-27 Aralık 2026 gecelerinin dördünde de en geç 00:25:30 sularında kısa süre kesildi. Bot
  bölgeleri beşerli sorar ki 00:20 koşusu kesintiden önce bitsin; kaçan bölge sonraki sağlam koşuda tazelenir.
- Opet: asıl kaynağı EPDK. EPDK 48 saat kapalı kalırsa fiyatı gizlenir.

**Petrol Ofisi LPG'si** (istasyona yazılan tek LPG) kendi sitesinden 11 saattir doğrulanamadıysa
EPDK'nın LPG tarifesinden sürer: önce servis, olmazsa sorgu sayfası (`po_lpgsini_surdur`). Site
düşmüş de olabilir, LPG'si kapıda reddedilmiş de. Ölçüm (2 Ocak 2027): 82 bölgenin 82'si ve 2.591
istasyonun tamamı sitedeki fiyatla birebir. Dünden beri değişmiş kayıtlı fiyat ezilmez; hiç LPG'si
yazılmamış istasyona LPG eklenmez.

Aynı bildirim, botu çalışan markada **ikinci kaynaktır**: kayıtlı fiyatlar her fiyat
koşusunda EPDK ile karşılaştırılır (koşu günlüğünde `[IKINCI-KAYNAK]`). Bot bazı
illeri getiremediyse yalnızca o illerin 11 saattir doğrulanmayan fiyatları EPDK'dan
sürdürülür (`[YEDEK]`). Bot çalışıp fiyatı çapraz doğrulamayı geçemezse de düşmüş
sayılır ve yedek devreye girer. Opet'in kaynağı zaten EPDK olduğu için ikinci kaynağı yoktur.

**Aytemiz'in iki sayfası.** 2 Ocak 2027 akşamı sitenin "Benzin Fiyatları" sayfası aylar öncesinin
listesini gösterdi (64,79 TL); çapraz doğrulama yazdırmadı, fiyat EPDK'dan sürdü. Aynı sitenin
arşivi güncel: 158 il × yakıtın 158'i yayındakiyle birebirdi. Bot artık sayfanın Ankara fiyatını
arşivle karşılaştırır; %8'den çok saparsa ya da tablo yoksa bütün illeri arşivden okur
(`aytemiz_arsiv.py`). Fark %8'in altındaysa sayfa geçerli sayılır.

**Arıza provası.** `scraper/ariza_provasi.py` gerçek botları sahte siteler ve
bellekteki bir veritabanıyla koşturur; ağa ve canlı veriye dokunmaz. Senaryolar
`test_ariza_provasi.py`'dedir ve CI'da çalışır: 403, 418, 503, aynı anda düşen
kaynaklar, yarım sayfa, yer değiştiren sütun, tek ilde bozuk fiyat, zam gecesi,
veritabanı hatası. Yeni bir kaynak ya da kural eklenince senaryosu da eklenir.

Provanın gösterdiği, kapanmamış sınırlar (2 Ocak 2027):

- Opet'in EPDK dışında kaynağı yok: sitesi, fiyat API'si ve `llms.txt`'si GitHub'ın beş ayrı
  sunucusunda da 403 verdi (2 Ocak 2027). Servis ve sayfa 48 saat kapalı kalırsa fiyatı gizlenir.
- PO LPG'sinde yanlış sütun oran bandından geçerse (kalorifer yakıtı, 59,45 TL)
  yazılır; yayın adımı EPDK tarifeleriyle karşılaştırıp uyarı açar, durdurmaz: gerçek zam da
  bu kadar olabiliyor (2 Kasım 2026: %23).
- Servis kapalıyken beş markanın ikinci kaynak karşılaştırması yapılamaz.
- Bir ildeki %10'un altında kalan bozuk fiyat ayırt edilemez.

## 7.1.2 Kapanan ve yanlış konumlu istasyonlar — `scraper/station_inventory_common.py`

Her pazar istasyon botları markanın listesini bizdekilerle karşılaştırır. Listede 1 km içinde karşılığı
olmayan istasyon ilk hafta işaretlenir (`listede_yok_ilk`), sonraki hafta da yoksa kapanmış sayılır
(`kapanma_tarihi`) ve JOB 5 onu bir saat içinde gizler. **Hiçbir kayıt silinmez**; listeye dönen istasyon
kendiliğinden açılır. Koordinatı başka ilin içine düşen kayıt listede yokmuş gibi işlenir.

Güvenlik sınırı: markanın istasyonlarının %90'ından azı listede bulunursa liste eksik sayılır, kimse
işaretlenmez ve alarm açılır (kaynak `istasyon_listesi`). Tek koşuda 15'ten çok istasyon kapanırsa da aynı
alarm açılır; sonraki olağan koşu onu kapatır, bu yüzden gizlenenlere panelden bakılır. Opet'in listesi GitHub'dan okunamadığı için Opet bu kuralın dışındadır.

Değişenler Fullet Durum'daki "İstasyon değişimleri" bölümünde görünür (grup başına 50 kayıt; hepsi için
`SELECT marka, isim, il FROM public.istasyonlar WHERE kapanma_tarihi IS NOT NULL`). Elle gizlenende yalnız
`kapanma_tarihi` doldurulur: kural ona dokunmaz, istasyon listede dursa da gizli kalır. Listeye dönünce
kendiliğinden açılsın isteniyorsa iki sütun birden doldurulur.

```sql
UPDATE public.istasyonlar SET listede_yok_ilk = NULL, kapanma_tarihi = now() WHERE id = '...';  -- gizle
-- geri al
UPDATE public.istasyonlar SET listede_yok_ilk = NULL, kapanma_tarihi = NULL WHERE id = '...';
```

Kuralın bütün kararlarını geri almak (elle gizlenenlere dokunmaz; kod geri alınırsa bu da çalıştırılır):

```sql
UPDATE public.istasyonlar SET listede_yok_ilk = NULL, kapanma_tarihi = NULL WHERE listede_yok_ilk IS NOT NULL;
```

Fiyat koşusu görünürlük yazmaz: fiyatı uzun bir kesintiden sonra geri gelen istasyonu JOB 5 en geç bir saat
içinde açar, il özetine bir sonraki yayında girer.

Migration `20261227120000`, bot kodundan önce uygulanmalıdır: botlar bu iki sütunu okur.

## 7.2 Dashboard "Database Webhooks" kullanmayın

18 Eyl 2026'da Dashboard arayüzüyle kurulmuş tek bir webhook kaldırıldı ve
veritabanının **%70'ini** geri kazandırdı (336 MB → 101 MB). Arayüzün ürettiği
tetikleyicinin üç kalıcı sorunu var:

1. **`Authorization` başlığına `service_role` anahtarını DÜZ METİN gömüyor.**
   Anahtar `pg_get_triggerdef` ile okunabilir ve her `pg_dump`'a girer.
2. **Her çağrıyı `supabase_functions.hooks`'a yazıyor ve kimse temizlemiyor.**
   330.919 satır / 44 MB birikmişti.
3. **`FOR EACH ROW` kuruluyor.** Toplu yazan bir bota bağlanırsa tek koşuda
   binlerce HTTP isteği doğurur (bizde tek zam = 9.028 istek), `net._http_response`
   da onunla birlikte şişer (191 MB).

Bir şeyin DB değişikliğine tepki vermesi gerekiyorsa: `FOR EACH STATEMENT`
kullanın ya da işi kazıma sonrasında uygulama katmanında yapın; sırrı Vault'ta
tutun (`supabase_vault` kurulu). Denetimde bakılacaklar:

```sql
-- Sır sızdıran tetikleyici var mı? (0 olmalı)
SELECT count(*) FROM pg_trigger
WHERE NOT tgisinternal AND pg_get_triggerdef(oid) ~ 'eyJhbGciOi';

-- Sessizce büyüyen altyapı tabloları + katman sınırı (ücretsiz: 500 MB)
SELECT pg_size_pretty(pg_database_size(current_database())) AS db,
       pg_size_pretty(pg_total_relation_size('supabase_functions.hooks')) AS hooks,
       pg_size_pretty(pg_total_relation_size('net._http_response')) AS pg_net;
```

## 8. Admin Panel ve Observability

Admin panel için önce Supabase SQL Editor içinde çalıştır:

```text
database/admin_observability.sql
supabase/migrations/20261223120000_kullanim_sayaci_sertlestirme.sql
```

Ardından kendi giriş e-postanı admin listesine ekle:

```sql
INSERT INTO public.admin_emails (email)
VALUES ('senin-emailin@example.com')
ON CONFLICT DO NOTHING;
```

Panel klasörü:

```text
admin_panel
```

Lokal çalışma:

```powershell
cd admin_panel
npm install
npm run dev
```

Bot çalışmaları `bot_runs`, açık sorunlar `system_alerts`, anonim cihaz
heartbeat kayıtları `app_heartbeats` tablosundan takip edilir.

Kullanım sayacı (`record_app_heartbeat`) herkese açıktır ve taklit edilebilir. İki
sınır var:

- Saatte yaklaşık 60 yeni cihaz (migration `20261223120000`; değiştirmek yeni bir
  migration ister). Sınıra takılan gerçek cihaz sonraki çağrısında (15 dakika sonra
  ya da yeniden açılışta) kaydolur.
- Son 24 saatte 30 yeni cihaz (`kullanim_denetimi.GUNLUK_YENI_CIHAZ_ESIGI`): aşılınca
  "Olağandışı yeni cihaz artışı" alarmı açılır, altına inince kapanır.

Alarmda önce Play Console'daki kurulumlara bakın. Orada da artış varsa gerçek
büyümedir, iki sınırı da yükseltin; reklam kampanyasından önce de yükseltin. Artış
yoksa sayaç şişiriliyordur: sınırı yükseltmeyin, o günlerin kullanım sayısına
güvenmeyin.

Migration'dan sonra bakılacaklar: "Usage counter check" adımı yeşil, kayıtlı
cihazların `last_seen`'i ilerliyor.

## 9. `public.spatial_ref_sys` güvenlik uyarısı — ✅ 24 Kasım 2026'da kapandı

PostGIS `extensions` şemasına taşındı
(`supabase/migrations/20261124120000_postgis_extensions_semasina_tasindi.sql`);
tablo artık Data API'de yok (`/rest/v1/spatial_ref_sys` 404). Ayrıntı §10.4.

**`DROP EXTENSION postgis` komutunu tek başına çalıştırmayın:** istasyonların
konum kolonu ve harita RPC'leri PostGIS'e bağlı. Yeni bir RPC ya da tetikleyici
yazarken `search_path`'e `extensions` eklenmeli.

---

## 10. Açık Elle İşler — 14 Ekim ve 10 Kasım 2026 Denetimleri

**23 Aralık 2026 durumu: 10.1–10.6 kapandı. 10.7'de tek iş kaldı: eski anahtarları
panodan kapatmak.** Aşağıdaki 14 Ekim notu tarihsel kayıttır. İlk ikisi kod tarafında kapatıldı ama
üretimde elle uygulanması gerekiyor: Claude Code'un auto-mode classifier'ı
üretimde yıkıcı DDL'i (DROP) engelliyor, Supabase MCP'sinde de
`delete_edge_function` yok. Yani bunlar bilinçli olarak insan onayına bırakılmış
eylemler, eksik kalmış işler değil. Ayrıntılar: `docs/KOD_DENETIM_ARSIVI.md` §F.

İkisi de **acil değil**: ne kullanıcıyı ne de veri akışını etkiliyorlar.
Birikmiş teknik borcun kapanışı.

### 10.1 Ölü şemayı düşür (`user_profiles` / `user_favorites`) — ✅ 10 Kasım 2026'da düşürüldü

Migration dosyası hazır ve gerekçesi içinde:
`supabase/migrations/20261014120100_olu_kullanici_semasi_kaldirildi.sql`

Supabase Dashboard → SQL Editor'da:

```sql
DROP TABLE IF EXISTS public.user_favorites;
DROP TABLE IF EXISTS public.user_profiles;
```

**Sıra önemli** (`user_favorites.user_id → user_profiles.id` FK'si var) ve
`CASCADE` kullanılmamalı. Düşürme öncesi doğrulanmıştı: her ikisi de 0 satır,
depoda tek kod referansı yok. Yedek bilinçli olarak alınmadı — 0 satırlık yedek
tablo veri taşımaz ama RLS'siz kaldığı için linter'da kalıcı ERROR üretir.

### 10.2 Yetim Edge Function'ı sil (`fiyat-push`) — ✅ 10 Kasım 2026'da silindi

Fonksiyon üretimde hâlâ `ACTIVE` (v4) ama kesin ölü: düşürülmüş `push_tokens`
tablosunu okuyor, onu çağıran trigger kaldırıldı, yalnızca Expo token'larına
gönderiyor (proje Firebase'de). Çağrılsa anında patlar.

```powershell
npx supabase login
npx supabase functions delete fiyat-push --project-ref xhkvlwecsacfjpbtyqcc
```

Ya da Dashboard → Edge Functions → `fiyat-push` → Delete.

Kaynağı kaybolmuyor: commit `224d200` içinde duruyor
(`supabase/functions/fiyat-push/index.ts`, 3 Ağustos 2026'da depodan silinmişti).

### 10.3 Shell fiyat kaynağı — ✅ kendi sitesi (2 Ocak 2027), yedeği EPDK

`shell_bot.py`, Shell'in halka açık pompa fiyat listesini (`pompafiyat.turkiyeshell.com`;
shell.com.tr'nin "Akaryakıt Pompa Satış Fiyatları" sayfası buraya götürüyor) iki istekle
ilçe ilçe okur. Ölçüm (2 Ocak 2027): 81 il, 450 ilçe; EPDK'dan gelen canlı fiyatla 2.654
satırın 2.594'ü birebir, kalanı Muğla'da 10–20 kuruş (EPDK yalnızca il fiyatı verir). Liste
21 günden eskiyse okunmaz. Bot düşerse §7.1.1'deki yedek EPDK'dan sürdürür; yedek Shell
bildirimi yalnızca Opet'inkiyle kıyaslanır. Aşağısı 20 Aralık – 2 Ocak arasındaki EPDK dönemidir.


Shell'in benzin ve motorin fiyatı `epdk_bot.py` ile EPDK'nın açık web servisinden
(sorgu 72, il × marka) geliyor; kaynak etiketi `epdk.gov.tr/bildirim/shell`.
Doğrulama (20 Ara 2026): EPDK'nın PO, TotalEnergies, Opet ve Aytemiz değerleri
bu markaların kendi sitelerinden aldığımız fiyatlarla 8 ilde 0–4 kuruş içinde;
Shell'in 5 Eylül beyanı, Shell'in kapanan kendi sitesinden aldığımız son
fiyatlarla 162 il × yakıtın 158'inde birebir (kalan 4: Muğla ve Mersin'de bazı
ilçeler il fiyatının 11–24 kuruş altındaydı; EPDK yalnızca il fiyatı verir).
`ops_report.LOCATION_ONLY_BRANDS` boş, Shell için benzin ve motorin kapsamı
denetleniyor. LPG yazılmıyor: EPDK'da Shell & Turcas otogaz tarifesi var ama
hangi Shell istasyonunun LPG sattığı envanterde yok.

**Sıra: önce SQL, sonra birleştirme.** `epdk_bot.py` main'e girdiği anda bir
sonraki otopilot koşusu Shell'e fiyat yazar. Ondan önce canlıya üç değişiklik
uygulanmış olmalı; hepsi tek dosyada, tek işlemde: `database/b9_canliya_hazirlik.sql`
(Dashboard → SQL Editor → tamamını yapıştır → Run). Dosyanın sonundaki tablo
`tetikleyici = yeni`, `tetikleyici_bagli = 1`, `shell_eski_gecmis = 0`,
`arsivde ≈ 84468`, `arsiv_erisimi = yok` göstermeli.

1. `20261221120000`: gösterilmeyen `unknown` fiyatın yenilenmesi fiyat geçmişine
   "değişim" diye yazılmaz. Yoksa Shell'in Eylül fiyatından bugüne her istasyonda
   sahte "↓ -3,00 TL · 0 saat önce" görünür. Betik canlı tanımı ve nitelikleri
   (SECURITY DEFINER, search_path) önce kontrol eder, beklenmedikse hiçbir şeyi
   değiştirmez.
2. `20261221120100`: 4 İstanbul Shell istasyonunun ilçesi (yakası tanınmayan
   istasyon fiyat alamaz).
3. `20261221120200`: Shell'in 3 Mayıs – 9 Eylül 2026 fiyat geçmişi (84.468 satır)
   `arsiv.shell_fiyat_gecmisi_eylul_2026`'ya taşınır. Uygulama istasyon başına en
   yeni 20 kaydı yaşına bakmadan çizer; taşınmazsa fiyat düştüğü hâlde kırmızı
   "Yükseliyor" görünür. `arsiv` şeması Data API'de açık değil, anon ve
   authenticated'ın erişimi kaldırıldı.

`epdk_bot.py`, güncel fiyatı çıkmayan bölgeleri listeler (`[WARN] EPDK Opet:
güncel fiyatı olmayan ...`); tek bir eksik bölge bile kapsamı %100'ün altına düşürür ve
uyarı alarmı açar (`db_utils.MIN_TARGET_COVERAGE_BY_BOT`). Bir ilin fiyatı
iller medyanından %10'dan fazla saparsa (`AYKIRI_ORAN`) ya da bir yakıtın son
bildirimi 21 günden eskiyse (`MAX_BILDIRIM_YASI`) o il bu koşuda hiç yazılmaz
(`tam_kayitlar`) ve kapsamda eksik görünür. Yalnızca kalan yakıt yazılsaydı yazma
yolu eksik yakıtı o ilin bütün istasyonlarında hemen `unknown`'a çekerdi.

**Birleştirmeden sonra kontrol listesi.** Birleştirmeyi bir fiyat koşusundan
(03:20, 09:20, 15:20, 21:20 UTC) hemen önceye koyun; pazar 03:20'deki istasyon
koşusundan önceye değil. İlk koşudan sonra:

| Ne | Beklenen |
|---|---|
| `bot_runs` epdk_bot.py | `success`, 82/82 hedef, ~300–350 sn (Opet eklenince 164/164) |
| Shell Kurşunsuz 95 ve Motorin | ikisinde de 1.326 `fresh` (1.296 güncelleme + 30 yeni satır) |
| Shell LPG | 868 `unknown` (dokunulmaz) |
| Shell'in yeni `fiyat_gecmisi` satırı | 0 (önceki fiyat `unknown`'dı) |
| Alarmlar | `sanity_gate:Shell`, `bot:epdk_bot.py` ve ops_report Shell alarmı yok |
| `backend_health_check` | `bot silence epdk_bot.py` OK |
| Yayın (`/veri/v1`) | il dosyalarında Shell var, `son_degisim` boş; `zam_akisi`'nde Shell yok; Shell kaynaklı bildirim yok |

**Geri alma.** Shell fiyatlarını durdurmak için PR'ın main'deki squash commit'i
geri alınır (`git revert`); yazılmış fiyatlar tazelik kuralıyla 18 saatte `stale`,
48 saatte `unknown` olur. SQL değişiklikleri bundan bağımsızdır ve zararsızdır;
yine de geri almak gerekirse `database/b9_geri_alma.sql`: tetikleyiciyi eski
tanımına döndürür, arşivdeki geçmişi geri taşır (bu arada silinmiş istasyonların
satırları arşivde kalır, aynı satır iki kez eklenmez). İlçe düzeltmesi geri
alınmaz.

Migration `20261110130000`'daki `marka = 'Shell'` görünürlük istisnaları bilerek
yerinde: Shell fiyat aldıkça zaten görünür; EPDK servisi düşerse Shell yine
haritadan kaybolmaz, fiyatsız konum olarak kalır. Kaldırmak bir DB değişikliğidir
ve ayrı onay ister.

#### Opet de EPDK'da (25 Aralık 2026)

Opet'in fiyat API'si (`api.opet.com.tr/api/fuelprices/allprices`) 24 Aralık 21:20
UTC'den beri GitHub sunucularına 403 dönüyor; istasyon ucu da öyle. Red dolanılmaz
(vekil sunucu, başka adres yok). `opet_bot.py` silindi, Opet'in benzin ve motorini
aynı EPDK yanıtından okunuyor; kaynak etiketi `epdk.gov.tr/bildirim/opet`.

Ölçüm (25 Ara 2026, 82 bölge, iki yakıt, Opet'in kendi il listesiyle): EPDK her
bölgede var, hiçbir yerde listeden ucuz değil. 164 değerin 158'inde fark 0–5 kuruş;
kalan 6 değer üç ilde: Muğla (benzin +26, motorin +18 kuruş), Balıkesir (+12, +22),
Çanakkale (+13, +13). Bu illerde liste merkez ilçeyi verir, EPDK il fiyatını.
Geçişteki değişim zam tespitinin 0,50 TL eşiğinin altında: sahte zam ya da bildirim
çıkmaz; fiyat geçmişine kuruşluk bir satır düşer (günlük kıpırtı da öyle yazılır).

- Hedef marka × bölge: Shell 2 Ocak 2027'de ayrılınca 82.
- Servis kapalıysa (ilk kez 2 Ocak 2027, 503) aynı bildirimler EPDK'nın herkese açık
  sorgu sayfasından okunur: `epdk_sayfa.py`. 2 Ocak ölçümü: 82 bölge, iki marka, iki
  yakıt, 328 fiyatın 328'i birebir. Uyarı "EPDK servisi kapalı, fiyatlar yedekten
  geliyor" açılır ve servis dönünce kapanır. LPG'nin yedeği EPDK'nın LPG sorgu
  sayfasıdır (`epdk_lpg.sayfadan_oku`); taşınan fiyat 11 saat eskimeden sorulmaz.
- Sayfanın yükü (2 Ocak 2027 ölçümü): koşu başına ~750 istekten 40'a, Shell ayrılınca 20'ye
  indi. Yalnızca Opet (ve botu düşen marka) sorulur, son günlerden başlanır, bütün bölgeler bulununca durulur; istekler tek
  tek ve aralıklı gider.
- Sayfa ya da servis isteği reddederse (401, 403, 418, 429) kalan sorgular gönderilmez ve aynı
  koşuda bir daha denenmez. Red dolanılmaz. İlk ret 2 Ocak 19:02 koşusunda, ilk istekte geldi;
  aynı akşam beş ayrı GitHub sunucusunda ve 19:54 koşusunda sayfa açıktı: ret kalıcı değil. İkisi de kapalıysa "EPDK'nın iki yolu da kapalı" alarmı açılır.
- `opet_station_bot.py` 403'te `EXIT_SOURCE_GONE` döner; `known_outages.py`
  kaydı (gözden geçirme 15 Şubat 2027) haftalık koşuyu kırmızıya boyamaz. Kayıtlı
  istasyonlar etkilenmez, yalnızca yeni açılanlar eklenmez.
- Silinen botun açık alarmlarını kendi başarılı koşusu kapatırdı; artık kapatacak
  koşu yok. Birleştirmeden sonra bir kez elle kapatılır (`FULLET_DRY_RUN=0` ile;
  kuru modda işlev sessizce döner): `resolve_system_alerts(source="bot:opet_bot.py")`.
- İlk koşuda beklenen: 164/164 hedef, ~440–525 sn; Opet'in iki yakıtında 1.286'şar
  `fresh`; ~2.160 yeni kuruşluk `fiyat_gecmisi` satırı; yeni zam olayı yok.
- Geri alma: `git revert`. Opet API'si yine 403 veriyorsa fiyatlar 48 saatte
  gizlenir.

Aşağıdaki metin 10 Kasım kararının kaydıdır.

#### 10 Kasım 2026 kararı (geçmiş): fiyatsız, konum olarak

**Karar seçenek (c).** Shell istasyonları haritada görünür, fiyat gösterilmez ve en
ucuz/en mantıklı hesabına girmez. `shell_bot.py` rotasyondan çıktı (20 Ara 2026'da
depodan da silindi, son hâli git geçmişinde), `known_outages`
kaydı kapandı, envanter botu sürer. `ops_report.LOCATION_ONLY_BRANDS` fiyat
kontrollerini Shell için atlar. Görünürlük istisnası: migration `20261110130000`.

Geri almak veya resmi kaynak eklemek için: migration'daki `marka = 'Shell'`
istisnalarını ve `LOCATION_ONLY_BRANDS` kaydını kaldırın, yeni kaynak için bir fiyat
botu yazıp `PRICE_BOTS`'a ekleyin (eski `shell_bot.py` kapanan siteye göreydi).
Playwright gerekirse requirements'a ve workflow'a `playwright install chromium`
adımıyla birlikte geri eklenmeli. Yan etki: yoğun merkezlerde 250 sonuçluk listede
Shell yer kaplıyor (İstanbul merkezde 67 istasyon).

Aşağıdaki metin 14 Ekim tarihli kayıttır.

**14 Ekim 2026'da seçenek (d) uygulandı: kayıt kanıta dayalı olarak uzatıldı.**
`scraper/known_outages.py` içindeki Shell kaydının `review_by` tarihi
**2026-10-31 → 2026-12-15**. Yani 31 Ekim'de kendiliğinden kırmızıya düşme
riski **ortadan kalktı**.

Uzatma körü körüne yapılmadı; kaynak önce yeniden tarandı (14 Eki 2026):

| Kontrol | Sonuç |
|---|---|
| `turkiyeshell.com/pompatest/History.aspx` | HTTP 404 |
| `turkiyeshell.com/pompatest/` | HTTP 404 |
| `shell.com.tr/sitemap.xml` içinde fiyat sayfası | **YOK** (yalnızca `how-shell-price` açıklama sayfası — JS iskeleti, tek fiyat sayısı yok — ve Shell Recharge EV tarife sayfası) |
| Ana sayfadaki "akaryakıt fiyatları" ifadesi | SEO meta metni; href'lerde fiyat bağlantısı yok |
| `find.shell.com` (daha önce elendi) | TR için `fuel_pricing.status='unavailable'` |

**Neden 15 Aralık (~9 hafta):** Bu tarihin işi kaynak tespiti DEĞİL — bot
rotasyonda kaldığı sürece her koşuda kaynağı yokluyor ve dönerse sağlık
kontrolü kaydın silinmesini zaten ister (§7.1). Tarihin tek işi **insan
kararını zorlamak.** Haftalık yoklama boşa iş olurdu; 6 ay ise
`known_outages.py`'nin en başında uyardığı "kalıcı göz bağı" hâline gelirdi.
Yıl sonu tatillerinden önceye denk gelsin diye 15 Aralık.

> **ÜÇÜNCÜ BİR UZATMA YAPMAYIN.** İki kez uzatılmış bir kayıt, kararın
> verilmediğini söyler. O noktada doğru hamle tarihi tekrar ötelemek değil,
> aşağıdaki seçeneklerden birini kalıcı olarak seçmektir.

14 Ekim'de değerlendirilen seçenekler (karar 10 Kasım'da (c) oldu, 23 Aralık'ta
EPDK fiyatı canlıya girdi):

| Seçenek | Bedel |
|---|---|
| **(a)** 3. taraf toplayıcı | Provenance düşüşü + ToS riski |
| **(b)** Shell'i marka listesinden ve envanterden çıkar | 1309 istasyon kalıcı kaybı |
| **(c)** İstasyonları fiyatsız/konum amaçlı göster | Fiyat vaadi zayıflar, konum değeri kalır |
| **(d)** ~~Arıza kaydını bilinçli uzat~~ | ✅ 14 Eki 2026'da bir kez kullanıldı |

### 10.4 `spatial_ref_sys` yazma yetkisi — ✅ 24 Kasım 2026'da KAPANDI (PostGIS `extensions` şemasında)

> **Uygulandı (24 Kas 2026, SQL Editor):** migration `20261124120000` başarıyla çalıştı.
> Sonrası anon/publishable anahtarla doğrulandı: `get_nearby_stations` İstanbul 250,
> Shell filtresi Ankara 50, `get_nearby_stations_v2` İzmir 50/50 fiyatlı;
> `/rest/v1/spatial_ref_sys` artık **404** (okuma da yazma da Data API'de yok).
> Yeni bir RPC/tetikleyici yazarken `search_path`'e `extensions` eklemeyi unutma.

Destek talebi ve önceki denemelerin geçmişi git geçmişinde.

### 10.5 `fiyat_gecmisi` bileşik indeksi — ✅ 10 Kasım 2026'da uygulandı

Plan artık indeksi kullanıyor: 1000 istasyonluk sorgu 5,3 sn'den 3,2 sn'ye indi.
Tam ülke listesi anon zaman aşımına (3 sn) hâlâ yakın, gözlemlemeye devam edin.

### 10.6 Alarm kanalı — ✅ 20 Aralık 2026'da kuruldu

GitHub secret'ı `DISCORD_WEBHOOK_URL`. Mesaj yalnızca alarm yeni açıldığında
gider; alarm açık kaldıkça tekrarlanmaz, düzelince kendiliğinden kapanır.
Discord mesajı reddederse koşu günlüğünde "Discord bildirimi reddedildi" yazar.
Kuru koşu (`FULLET_DRY_RUN=1`) ne alarm açar ne kapatır.

| Kaynak | Başlık | Bakılacak yer |
|---|---|---|
| `bot:<bot>` | `<bot> failed` | İki deneme de başarısız. Tek bir yazma bile düşerse koşu başarısız sayılır. Süre aşımı da bu başlıkla açılır; koşunun `bot_runs` durumu `timeout`, özeti "timed out after …" olur. |
| `bot:<bot>` | `<bot> arka arkaya başarısız` | En az iki deneme üst üste başarısız (kritik); bir koşunun iki denemesi de sayılır. |
| `bot:<bot>` | `<bot> hedeflerin bir kısmını okuyamadı` | Koşu `degraded`: yazılan veri doğru, okunamayan illerin fiyatı eskir. |
| `bot:<bot>` | `<bot> kaynağı kapalı (bilinen arıza)` | §7.1'deki kayıt; gözden geçirme tarihi mesajda. |
| `sanity_gate:<marka>` | `<marka> <yakıt> çapraz doğrulamayı geçemedi` | Yalnız o yakıt yazılmadı, markanın öbür yakıtları yazıldı. Bütün piyasa bir gecede %10'dan fazla oynarsa ilk marka için açılıp kendiliğinden kapanabilir: bağımsız bir marka da aynı seviyeyi görünce yakıt yazılır (`sanity_gate`, piyasa teyidi). |
| `sanity_gate_lpg_orani:<marka>` | `<marka> LPG satır oranı tutarsız` | Yalnız bozuk satırların LPG'si yazılmadı. |
| `sanity_gate_lpg_orani:<marka>` | `<marka> LPG oranı sistematik olarak bant dışında` | Markanın bütün LPG'si yazılmadı, eski fiyatlar korundu (kritik). |
| `sanity_gate_referans:<marka>` | `<marka> fiyatı doğrulanamadı, yazılmadı` | Karşılaştırılacak markaların fiyatı okunamadı; marka o koşuda hiç yazılmadı. Sonraki başarılı okumada kapanır. |
| `ops_report` | `<marka>: <sorun>` | Bir markanın her sorununun ayrı alarmı var; biri düzelince yalnızca o kapanır. |
| `ops_report` | `<marka>: <yakıt> piyasadan kopuk` | Markanın ülke medyanı piyasadan 1 TL'den uzak: kaynak eski fiyatı "taze" diye döndürüyor olabilir. Koşu yeşil kalır; markalar zammı 37 saate kadar arayla uyguladığı için fark gerçek de olabilir. Fark sürerse kaynağın sitesine bakın. |
| `epdk` | `<marka>: EPDK'dan hiç fiyat gelmedi` | Opet'te hata: fiyatı 48 saat sonra gizlenir. Öbür markalarda uyarı: fiyat kendi sitesinden gelir ama yedeği ve ikinci kaynağı yoktur. EPDK'daki marka adına bakın (`epdk_bot.MARKALAR`, `YEDEK_MARKALAR`). |
| `yedek_fiyat` | `<marka> fiyatı yedek kaynaktan (EPDK)` | Markanın botu düştü, fiyat EPDK'dan sürüyor (§7.1.1). Acele yok; botun neden düştüğüne bakın. |
| `yedek_fiyat` | `Petrol Ofisi LPG fiyatı yedek kaynaktan (EPDK)` | PO'nun sitesinden LPG 11 saattir alınamıyor, EPDK'dan sürüyor. PO botunun günlüğüne bakın. |
| `yedek_fiyat` | `Petrol Ofisi LPG: yedek fiyat yazılamadı` | PO'nun sitesi de EPDK'nın iki yolu da LPG vermedi: 48 saat içinde bakılmazsa LPG gizlenir. |
| `yedek_fiyat` | `<marka>: yedek fiyat yazılamadı` | Hem bot hem yedek düştü: 48 saat içinde bakılmazsa fiyatlar gizlenir. |
| `yedek_fiyat` | `<marka> fiyatı EPDK bildirimiyle uyuşmuyor` | Bot çalışıyor ama markanın en az bir yakıtında istasyonların %20'sinden fazlası, bir günden uzun süredir EPDK'dan 0,30 TL'den fazla farklı. Markanın sitesiyle elle karşılaştırın: site doğruysa EPDK geç kalmıştır, değilse bot yanlış okuyor. |
| `epdk_lpg` | `<marka>: EPDK'dan LPG fiyatı gelmedi` | Shell, Aytemiz ya da TotalEnergies (Milangaz) LPG'si ne dağıtıcının sitesinden ne EPDK'dan yenilenebildi; önceki yayının fiyatı kendi doğrulama zamanıyla en çok 48 saat gösterilir, öbür fiyatlar etkilenmez. Taşınan fiyat 18 saati geçince açılır (kısa gece kesintileri haber vermez); önce siteye (`lpg_siteleri.py`), sonra dağıtıcı unvanına bakın (`epdk_lpg.UNVANLAR`). |
| `backend_health` | `Sağlık kontrolü: <denetim>` | Her denetimin ayrı alarmı var. Yarıda kesilen koşu alarm kapatmaz. |
| `yayin` | §6'daki beş başlık | Pages ve bildirim adımları. |
| `kullanim_sayaci` | `Olağandışı yeni cihaz artışı` | §8. |
| `zamanlayici` | `Otopilot zamanında başlatılamadı` | Koşuyu Supabase değil GitHub'ın yedek zamanlaması başlattı: §6. |
| `bekci` | `Fiyat koşuları durdu` | 8 saattir hiç fiyat koşusu başlamadı (kritik): §6, "Bekçi". Koşu başlayınca kapanır. |
| `istasyon_listesi` | `<marka>: istasyon listesi beklenenden farklı` | Marka listesi eksik geldi ya da tek koşuda 15'ten çok istasyon gizlendi: §7.1.2. Türkiye Petrolleri'nde ilk istasyon temizliğine kadar açık kalması beklenir (listede 161/212). |

Bağımlılık kurulumu (`pip install`) düşerse hiçbir Python adımı, dolayısıyla sağlık
kontrolü de çalışmaz ve alarm açılmaz; bunu GitHub'ın e-postası, sürerse 8 saat sonra
fiyat koşuları için Bekçi bildirir.

### 10.7 Eski Supabase anahtarlarından geçiş

> **24 Kasım 2026:** Supabase panosu "Legacy API keys will be retired in early 2027"
> diyor. Publishable anahtar (`sb_publishable_…`) zaten vardı; `fullet_flutter/.env`'ye
> `SUPABASE_PUBLISHABLE_KEY` olarak eklendi ve 1.0.6 onu okuyor (RPC, view ve RLS
> yazma reddi bu anahtarla doğrulandı). GitHub secret'ları ve admin panel de aynı gün
> yeni anahtarlara geçti.

Tarihi Dashboard → Settings → API Keys ekranından takip et. `otopilot.yml` ve
`backend_health_check.py` yeni `sb_secret_` / `sb_publishable_` biçimini tanıyor.
Kalan tek iş: 1.0.5 ve öncesi kurulumlar eriyince eski anahtarları panodan kapat
(2027 başından önce).
