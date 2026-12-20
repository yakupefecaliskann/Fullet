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
-- ⚠️ ÇIKTIYI DEPOYA KOYMAYIN, HERKESE AÇIK YERDE PAYLAŞMAYIN. Depo herkese
-- açık. Cron komutları ve fonksiyon gövdeleri gizli anahtar taşıyabilir
-- (18 Eylül 2026'ya kadar push tetikleyicisinde düz metin service_role
-- anahtarı vardı). Bilinen anahtar biçimleri (JWT, sb_secret_, Bearer)
-- aşağıda maskelenir, ama maskeleme her biçimi yakalamaz.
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
      'command', regexp_replace(j.command,
        '(eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_.-]+|sb_secret_[A-Za-z0-9_-]+|Bearer [A-Za-z0-9._-]{20,})',
        '<GIZLI>', 'g')) ORDER BY j.jobname), '[]'::jsonb)
    FROM cron.job j
  ),

  'pg_cron_son_24_saat', (
    SELECT coalesce(jsonb_agg(jsonb_build_object(
      'jobname', x.jobname, 'kosu', x.kosu, 'basarisiz', x.basarisiz,
      'son_hata', x.son_hata) ORDER BY x.jobname), '[]'::jsonb)
    FROM (
      SELECT j.jobname,
             count(*) AS kosu,
             count(*) FILTER (WHERE d.status = 'failed') AS basarisiz,
             max(left(d.return_message, 200)) FILTER (WHERE d.status = 'failed') AS son_hata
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
      'tanim', regexp_replace(pg_get_functiondef(p.oid),
        '(eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_.-]+|sb_secret_[A-Za-z0-9_-]+|Bearer [A-Za-z0-9._-]{20,})',
        '<GIZLI>', 'g')) ORDER BY p.proname), '[]'::jsonb)
    FROM pg_proc p
    WHERE p.pronamespace = 'public'::regnamespace
      AND p.prokind IN ('f', 'p')
      AND NOT EXISTS (  -- eklentiye ait fonksiyonları ele
        SELECT 1 FROM pg_depend d
        WHERE d.classid = 'pg_proc'::regclass AND d.objid = p.oid AND d.deptype = 'e')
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

  -- information_schema yalnızca çalıştıran rolün gördüğü yetkileri listeler;
  -- ACL'yi doğrudan açmak, supabase_admin'in verdiği yetkileri de gösterir.
  'tablo_yetkileri_anon_authenticated', (
    SELECT coalesce(jsonb_agg(jsonb_build_object(
      'tablo', g.relname, 'rol', g.rolname, 'yetkiler', g.yetkiler)
      ORDER BY g.relname, g.rolname), '[]'::jsonb)
    FROM (
      SELECT cl.relname, r.rolname,
             string_agg(a.privilege_type, ',' ORDER BY a.privilege_type) AS yetkiler
      FROM pg_class cl
      CROSS JOIN LATERAL aclexplode(cl.relacl) a
      JOIN pg_roles r ON r.oid = a.grantee
      WHERE cl.relnamespace = 'public'::regnamespace
        AND cl.relkind IN ('r', 'p', 'v', 'm')
        AND r.rolname IN ('anon', 'authenticated')
      GROUP BY cl.relname, r.rolname
    ) g
  ),

  -- RPC erişimi. proacl NULL ise varsayılan geçerlidir: herkes (PUBLIC) çalıştırır.
  'fonksiyon_execute_yetkileri', (
    SELECT coalesce(jsonb_agg(jsonb_build_object(
      'ad', f.proname, 'argumanlar', f.args, 'calistirabilen', f.roller)
      ORDER BY f.proname), '[]'::jsonb)
    FROM (
      SELECT p.proname, pg_get_function_identity_arguments(p.oid) AS args,
             CASE WHEN p.proacl IS NULL THEN 'PUBLIC (varsayılan)'
                  ELSE (SELECT string_agg(coalesce(r.rolname, 'PUBLIC'), ',' ORDER BY coalesce(r.rolname, 'PUBLIC'))
                        FROM aclexplode(p.proacl) a
                        LEFT JOIN pg_roles r ON r.oid = a.grantee
                        WHERE a.privilege_type = 'EXECUTE')
             END AS roller
      FROM pg_proc p
      WHERE p.pronamespace = 'public'::regnamespace AND p.prokind IN ('f', 'p')
        AND NOT EXISTS (
          SELECT 1 FROM pg_depend d
          WHERE d.classid = 'pg_proc'::regclass AND d.objid = p.oid AND d.deptype = 'e')
    ) f
  ),

  'eklentiler', (
    SELECT coalesce(jsonb_agg(jsonb_build_object(
      'ad', e.extname, 'surum', e.extversion, 'sema', e.extnamespace::regnamespace::text)
      ORDER BY e.extname), '[]'::jsonb)
    FROM pg_extension e
  )
)) AS canli_sema;
