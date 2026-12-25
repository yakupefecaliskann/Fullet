-- Herkese açık rollerin gereksiz yazma izinleri kalkar (canlıya 25 Aralık 2026'da uygulandı).
--
-- anon ve authenticated, Supabase'in eski varsayılanından kalan INSERT/UPDATE/
-- DELETE/TRUNCATE iznini taşıyordu. Yazmayı yalnızca RLS engelliyordu ve
-- TRUNCATE'e RLS uygulanmaz. Uygulama yalnızca okur ve record_app_heartbeat'i
-- çağırır; botlar service_role kullanır.
BEGIN;

REVOKE INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER, MAINTAIN
  ON ALL TABLES IN SCHEMA public FROM anon;

REVOKE INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER, MAINTAIN
  ON public.admin_emails, public.app_heartbeats, public.bot_runs,
     public.fiyat_gecmisi, public.fiyatlar, public.haberler,
     public.istasyonlar, public.marka_kullanilabilirlik, public.system_alerts
  FROM authenticated;

-- 1.0.7 bu üç tabloya kullanıcının kendi satırını yazar; o izinler kalır.
REVOKE TRUNCATE, REFERENCES, TRIGGER, MAINTAIN
  ON public.fullet_favorites, public.fullet_users, public.price_alerts
  FROM authenticated;

-- Yeni tablo kendiliğinden dışarı açılmaz: gereken izin kendi migration'ında verilir.
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
  REVOKE ALL ON TABLES FROM anon, authenticated;

COMMIT;
