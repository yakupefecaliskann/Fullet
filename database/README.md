# database/ — Migration'a henüz alınmamış canlı yapılar

> **Güncellendi: 20 Aralık 2026.** Tarihsel ve tehlikeli SQL dosyaları
> `database/arsiv/` altına taşındı (orada çalıştırılmaz; nedenleri
> `arsiv/README.md`'de).

## Doğruluk kaynağı

**`supabase/migrations/` = şemanın tek doğruluk kaynağıdır.** Zaman sıralı,
değiştirilemez geçmiş. Yeni her şema değişikliği (tablo, kolon, RLS, RPC,
index, pg_cron job) buraya `YYYYMMDDHHMMSS_kisa_aciklama.sql` olarak yazılır.

Bu klasörde yalnızca **migration'larda tanımı olmayan ama canlıda çalışan**
yapıların kaynağı ve canlıyı okuyan sorgu kalır. Hedef, canlı okuma çıktısıyla
bunları bir "taban" migration'ına almak ve bu klasörü boşaltmak (plan: B5).

## Dosyalar

| Dosya | Canlıdaki karşılığı | Durum |
|---|---|---|
| `canli_sema_okuma.sql` | — | **Salt okur.** pg_cron işleri, kısıtlar, RLS, fonksiyon gövdeleri, tetikleyiciler, indeksler ve yetkileri tek JSON hücresinde döndürür. SQL Editor'da çalıştırılır. **Çıktısı depoya girmez** (gizli anahtar taşıyabilir). |
| `auto_price_staleness.sql` | pg_cron işleri (`fullet-mark-*`, görünürlük, low_priority) | İşler migration'la değil elle kuruldu; okunabilir kaynak bu dosya. Tazelik eşiği için aşağıdaki uyarıya bakın. |
| `add_price_verification.sql` | `son_dogrulama` kolonu + JOB 1/2'nin 18 saatlik sürümü | `test_freshness.SqlThresholdsMatchPythonTest` bu dosyayı ayrıştırıyor. **Dosyanın tamamını çalıştırmayın:** kaldırılmış `push_tokens` için bir temizlik işi de içeriyor. |
| `admin_observability.sql` + `admin_observability_grants.sql` | `admin_emails`, `app_heartbeats`, `bot_runs`, `system_alerts`, `is_fullet_admin()` | Tanımları migration'da yok. `record_app_heartbeat()` migration `20261223120000`'de; sıfırdan kurulumda sıra: `admin_observability.sql`, migration, `admin_observability_grants.sql`. |
| `add_bot_runs_records_written.sql`, `add_bot_runs_degraded_status.sql`, `add_bot_runs_target_coverage.sql` | `bot_runs` kolonları ve durumları | Canlıya uygulandı (20 Ara 2026 OpenAPI okumasında kolonlar var). |
| `add_status_columns.sql` | `istasyonlar.visibility_status`, `fiyatlar.price_status` ve `chk_visibility_status`/`chk_price_status` CHECK kısıtları | Tanımları migration'da yok (arşivdeki `production_hardening.sql` dışında). Taban migration'ı yazılmadan arşivlenmez. |
| `sprint4_users_favorites.sql` | `fullet_users`, `fullet_favorites` (Firebase kimlikli) | İçeriği `supabase/migrations/20260708120000` ile birebir aynı; bu dosya yalnızca kayıt. Tablolar canlıda daha önce kurulduğu için kolonlar farklı (23 Ara 2026 okuması): `fullet_favorites`'te fazladan `id` var, `fullet_users`'ta `updated_at` yok. |

## ⚠️ Açık soru: taze → bayat eşiği canlıda 12 mi, 18 saat mi?

Dosyalar çelişiyor ve hangisinin canlı olduğu bilinmiyor:

- `scraper/freshness.py` `FRESH_MAX_HOURS = 18` (1 Eylül 2026, commit 31de696).
- `add_price_verification.sql` JOB 1'i 18 saatle tanımlıyor.
- `auto_price_staleness.sql` JOB 1'i 12 saatle tanımlıyor.

31de696'nın mesajı açıkça şunu söylüyor: üretimdeki pg_cron işi o gün hâlâ 12
saatle çalışıyordu ve 18'e geçmek için `add_price_verification.sql`'deki iki
`cron.schedule` bloğunun SQL Editor'da çalıştırılması gerekiyordu. Çalıştırıldığına
dair kayıt yok. Çalıştırılmadıysa efektif eşik 12 saattir (pg_cron daha agresif
olduğu için kazanır). Bu durumda GitHub'ın bir koşuyu atladığı gecelerde doğru
fiyatlar uygulamada birkaç saat "bayat" rozetiyle görünür.

20 Aralık 2026 REST ölçümü bunu ayırt edemedi: o an bütün `fresh` satırlar 1
saatlikti. Kesin cevap `canli_sema_okuma.sql` çıktısındaki `pg_cron_isleri`.
Cevap gelince tek kaynak `auto_price_staleness.sql` olacak, test o dosyaya
bağlanacak ve `add_price_verification.sql` arşive gidecek.

## Geçmiş: neden tek kaynak

Eski kural "`database/` ve `supabase/migrations/` birbirinin aynısı olmalı"
diyordu. 3 Ağustos 2026'da canlı bir tuzağa dönüştü: pg_cron JOB 1/2 canlıda
`COALESCE(son_dogrulama, son_guncelleme)`ye çevrilmişti, dosya hâlâ
`son_guncelleme` diyordu. Dosyayı iyi niyetle yeniden çalıştıran biri en değerli
düzeltmeyi geri alırdı. Yukarıdaki 12/18 saat çelişkisi aynı sınıftan ikinci
örnek. İki kaynağı insan disipliniyle senkron tutmak tutmuyor.
