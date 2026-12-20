-- =============================================================================
-- Canlı şema okuma (B5, 20 Aralık 2026) — SALT OKUR
-- =============================================================================
-- Ne için: Dosyalar canlının kanıtı değil. pg_cron işleri, CHECK kısıtları,
-- RLS politikaları, fonksiyon gövdeleri ve tetikleyiciler REST'ten (PostgREST
-- OpenAPI) okunamıyor; bu sorgu hepsini tek bir JSON hücresinde döndürür.
-- Çıktı, migration dosyalarını canlıyla eşitlemek için kullanılır.
--
-- Nasıl: Supabase Dashboard > SQL Editor'a tamamını yapıştırıp "Run".
-- Tek satır, tek hücre (`canli_sema`) döner; hücreyi kopyalayıp bir dosyaya
-- kaydedin.
--
-- Hiçbir şey YAZMAZ: yalnızca SELECT ve katalog okuması. Eski
-- verify_live_schema.sql'in yerini alır (o dosya kaldırılmış push_tokens
-- tablosunu "olmalı" diye denetliyordu; database/arsiv/ altında).
-- =============================================================================

SELECT jsonb_pretty(jsonb_build_object(
  'okuma_ani', now(),

  'pg_cron_isleri', (
    SELECT coalesce(jsonb_agg(jsonb_build_object(
      'jobname', j.jobname, 'schedule', j.schedule, 'active', j.active,
      'command', j.command) ORDER BY j.jobname), '[]'::jsonb)
    FROM cron.job j
  ),

  'pg_cron_son_24_saat', (
    SELECT coalesce(jsonb_agg(jsonb_build_object(
      'jobname', x.jobname, 'kosu', x.kosu, 'basarisiz', x.basarisiz,
      'son_hata', x.son_hata) ORDER BY x.jobname), '[]'::jsonb)
    FROM (
      SELECT j.jobname,
             count(*) AS kosu,
             count(*) FILTER (WHERE d.status <> 'succeeded') AS basarisiz,
             max(left(d.return_message, 200)) FILTER (WHERE d.status <> 'succeeded') AS son_hata
      FROM cron.job_run_details d
      JOIN cron.job j ON j.jobid = d.jobid
      WHERE d.start_time > now() - interval '24 hours'
      GROUP BY j.jobname
    ) x
  ),

  'kisitlar', (
    SELECT coalesce(jsonb_agg(jsonb_build_object(
      'tablo', c.conrelid::regclass::text, 'ad', c.conname, 'tur', c.contype,
      'tanim', pg_get_constraintdef(c.oid)) ORDER BY c.conrelid::regclass::text, c.conname), '[]'::jsonb)
    FROM pg_constraint c
    WHERE c.connamespace = 'public'::regnamespace AND c.contype IN ('c', 'u', 'f', 'p')
  ),

  'rls_acik_mi', (
    SELECT coalesce(jsonb_object_agg(cl.relname, cl.relrowsecurity ORDER BY cl.relname), '{}'::jsonb)
    FROM pg_class cl
    WHERE cl.relnamespace = 'public'::regnamespace AND cl.relkind IN ('r', 'p')
  ),

  'politikalar', (
    SELECT coalesce(jsonb_agg(jsonb_build_object(
      'tablo', p.tablename, 'ad', p.policyname, 'komut', p.cmd, 'roller', p.roles,
      'using', p.qual, 'with_check', p.with_check) ORDER BY p.tablename, p.policyname), '[]'::jsonb)
    FROM pg_policies p
    WHERE p.schemaname = 'public'
  ),

  'fonksiyonlar', (
    SELECT coalesce(jsonb_agg(jsonb_build_object(
      'ad', p.proname, 'argumanlar', pg_get_function_identity_arguments(p.oid),
      'security_definer', p.prosecdef, 'ayarlar', p.proconfig,
      'tanim', pg_get_functiondef(p.oid)) ORDER BY p.proname), '[]'::jsonb)
    FROM pg_proc p
    WHERE p.pronamespace = 'public'::regnamespace
      AND p.prokind IN ('f', 'p')
      AND NOT EXISTS (  -- eklentiye ait fonksiyonları ele
        SELECT 1 FROM pg_depend d WHERE d.objid = p.oid AND d.deptype = 'e')
  ),

  'tetikleyiciler', (
    SELECT coalesce(jsonb_agg(jsonb_build_object(
      'tablo', t.tgrelid::regclass::text, 'ad', t.tgname,
      'tanim', pg_get_triggerdef(t.oid)) ORDER BY t.tgrelid::regclass::text, t.tgname), '[]'::jsonb)
    FROM pg_trigger t
    JOIN pg_class cl ON cl.oid = t.tgrelid
    WHERE cl.relnamespace = 'public'::regnamespace AND NOT t.tgisinternal
  ),

  'indeksler', (
    SELECT coalesce(jsonb_agg(jsonb_build_object(
      'tablo', i.tablename, 'ad', i.indexname, 'tanim', i.indexdef)
      ORDER BY i.tablename, i.indexname), '[]'::jsonb)
    FROM pg_indexes i
    WHERE i.schemaname = 'public'
  ),

  'gorunumler', (
    SELECT coalesce(jsonb_agg(jsonb_build_object(
      'ad', v.viewname, 'tanim', v.definition) ORDER BY v.viewname), '[]'::jsonb)
    FROM pg_views v
    WHERE v.schemaname = 'public'
  ),

  'anon_authenticated_yetkileri', (
    SELECT coalesce(jsonb_agg(jsonb_build_object(
      'tablo', g.table_name, 'rol', g.grantee, 'yetkiler', g.yetkiler)
      ORDER BY g.table_name, g.grantee), '[]'::jsonb)
    FROM (
      SELECT table_name, grantee, string_agg(privilege_type, ',' ORDER BY privilege_type) AS yetkiler
      FROM information_schema.role_table_grants
      WHERE table_schema = 'public' AND grantee IN ('anon', 'authenticated')
      GROUP BY table_name, grantee
    ) g
  ),

  'eklentiler', (
    SELECT coalesce(jsonb_agg(jsonb_build_object(
      'ad', e.extname, 'surum', e.extversion, 'sema', e.extnamespace::regnamespace::text)
      ORDER BY e.extname), '[]'::jsonb)
    FROM pg_extension e
  )
)) AS canli_sema;
