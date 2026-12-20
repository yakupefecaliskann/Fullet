# database/arsiv/ — Çalıştırılmayacak tarihsel SQL

> 20 Aralık 2026'da `database/` kökünden buraya taşındı. **Hiçbiri çalıştırılmaz.**
> Her dosyanın başında aynı uyarı bandı var. Silinmediler, çünkü geçmiş kararların
> ve denetim notlarının (`docs/KOD_DENETIM_ARSIVI.md`) referans verdiği kayıtlar.

Şemanın doğruluk kaynağı `supabase/migrations/`. Canlıyı okumak için
`database/canli_sema_okuma.sql` kullanılır.

## Kaldırılmış yapıları geri getirenler (en tehlikeli)

| Dosya | Çalıştırılırsa ne olur |
|---|---|
| `production_hardening.sql` | Kaldırılan `push_tokens` tablosunu geri kurar. İçinde eski bir `get_nearby_stations` tanımı da var. Geçmişte bir kez yanlışlıkla çalıştırılıp `visibility_status` mimarisini bozmuş olabilir. |
| `live_public_schema_fix.sql` | Aynısı. Ayrıca modern `visibility_status`/`price_status` mantığını geri alabilir. |
| `rls_policies.sql` | `push_tokens` tablosunu ve politikalarını geri kurar. Diğer politikaların canlıyla aynı olduğu doğrulanmadı. |
| `create_postgis_rpc.sql` | İki harita RPC'sini `search_path` sabitlemeden yeniden tanımlar. Canlıdaki tanımlar 24 Kasım'da `search_path=public, extensions` ile sabitlendi (PostGIS `extensions` şemasında). Ayrıca `get_nearby_stations_v2`'yi canlıdakinden farklı imzayla kurar (dosyada 5, canlıda 4 argüman). |
| `init_supabase.sql` | Projenin ilk şeması. Bugünkü kolonların çoğu yok. |
| `create_fiyat_trigger.sql` | `log_fiyat_degisimi` tetikleyicisinin ayrı bir kopyası. Tanım `supabase/migrations/20260505195000_production_hardening.sql`'de de var; canlı gövde `canli_sema_okuma.sql` ile okunur. |

## Uygulanmış tek seferlik değişiklikler

Bir kez çalıştırıldılar; etkileri canlıda ve (çoğu) migration'larda var.

| Dosya | Ne yaptı |
|---|---|
| `add_status_columns.sql` | `visibility_status` ve `price_status` kolonlarını ekledi. |
| `drop_unique_koordinat.sql` | Eski benzersiz koordinat kısıtını kaldırdı. |
| `drop_fiyat_push_trigger.sql` | 18 Eylül 2026: düz metin anahtar taşıyan push tetikleyicisini kaldırdı. |
| `repair_composite_province_values.sql` | "İLÇE/İL" biçimli il değerlerini onardı. |
| `reset_hidden_regional_stations.sql` | Gizlenen bölgesel istasyonları sıfırladı. |
| `create_haberler.sql` | `haberler` tablosu; tanımı migration'da da var. |
| `sprint4_price_alerts.sql` | `price_alerts` tablosu; tanımı migration'da da var. |
| `admin_observability_repair.sql`, `admin_observability_repair_simple.sql`, `admin_observability_remaining_tables.sql` | Admin panel kurulumundaki şema önbelleği sorunları için onarım varyantları. Kaynak `database/admin_observability.sql`. |

## Çözülmüş sorunların araçları

| Dosya | Neden gereksiz |
|---|---|
| `postgis_spatial_ref_sys_owner_check.sql`, `postgis_spatial_ref_sys_rls.sql` | `public.spatial_ref_sys` yazma açığı 24 Kasım 2026'da PostGIS `extensions` şemasına taşınarak kapandı (`supabase/migrations/20261124120000_*`). Tablo artık Data API'de yok. |
| `verify_live_schema.sql` | Kaldırılmış `push_tokens` tablosunu hâlâ "olmalı" diye denetliyordu. Yerine `database/canli_sema_okuma.sql`. |
