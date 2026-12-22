-- B9 canlıya hazırlık (21 Aralık 2026). Shell fiyatları açılmadan ÖNCE çalıştırılır.
-- Supabase Dashboard → SQL Editor → bu dosyanın TAMAMINI yapıştır → Run.
-- Tek işlem: ya hepsi uygulanır ya hiçbiri.
--
-- 1) Fiyat geçmişi tetikleyicisi (migration 20261221120000): gösterilmeyen
--    (unknown) fiyat yenilenince fiyat_gecmisi'ne "değişim" yazılmaz. Önce canlı
--    tanım ve nitelikleri kontrol edilir; beklenenden farklıysa HİÇBİR ŞEY
--    değişmez ve hata çıkar (mesajı Claude'a ilet).
-- 2) 4 Shell İstanbul istasyonunun ilçesi (migration 20261221120100).
-- 3) Shell'in Eylül'den kalan fiyat geçmişi arşive taşınır (migration
--    20261221120200): ~84.468 satır, 3 Mayıs – 9 Eylül 2026. Taşınmazsa uygulama
--    Shell fiyatı açılınca bunları "son değişim" diye gösterir ve fiyat düştüğü
--    hâlde kırmızı "Yükseliyor" der. Satırlar silinmez, `arsiv` şemasına gider.
--
-- Beklenen sonuç, en alttaki tablo:
--   tetikleyici          yeni
--   tetikleyici_nitelik  INVOKER, search_path=public
--   ilce_duzeltilen      4
--   tetikleyici_bagli    1
--   shell_eski_gecmis    0
--   arsivde              84468 civarı
--   arsiv_erisimi        yok
-- Tekrar çalıştırmak zararsızdır (ikinci seferde aynı tablo görünür).
-- Geri alma gerekirse: database/b9_geri_alma.sql.

BEGIN;

DO $tetikleyici$
DECLARE
  eski CONSTANT text := $eski$

BEGIN
  -- Eski fiyat varsa ve yeni fiyat eskisinden farklıysa çalışır (Gerçekten zam/indirim oldu mu?)
  IF (OLD.fiyat IS DISTINCT FROM NEW.fiyat) THEN
    INSERT INTO fiyat_gecmisi (
      istasyon_id,
      yakit_tipi,
      eski_fiyat,
      yeni_fiyat,
      fiyat_farki,
      degisim_tarihi
    ) VALUES (
      OLD.istasyon_id,
      OLD.yakit_tipi,
      OLD.fiyat,
      NEW.fiyat,
      ROUND(NEW.fiyat - OLD.fiyat, 2), -- Fark pozitifse ZAM, negatifse İNDİRİM olarak geçmişe düşecek.
      NOW()
    );
  END IF;

  RETURN NEW;
END;
$eski$;
  yeni CONSTANT text := $yeni$

BEGIN
  -- Kullanıcıya gösterilmeyen (unknown) fiyatın yenilenmesi bir değişim
  -- değildir: aradaki fark haftalarca birikmiş olabilir ve gerçek bir anı
  -- yoktur. Yazılırsa uygulama "↓ -3,00 TL · 0 saat önce" gösterir.
  IF OLD.fiyat IS DISTINCT FROM NEW.fiyat
     AND OLD.price_status IS DISTINCT FROM 'unknown' THEN
    INSERT INTO fiyat_gecmisi (
      istasyon_id,
      yakit_tipi,
      eski_fiyat,
      yeni_fiyat,
      fiyat_farki,
      degisim_tarihi
    ) VALUES (
      OLD.istasyon_id,
      OLD.yakit_tipi,
      OLD.fiyat,
      NEW.fiyat,
      ROUND(NEW.fiyat - OLD.fiyat, 2), -- Fark pozitifse ZAM, negatifse İNDİRİM olarak geçmişe düşecek.
      NOW()
    );
  END IF;

  RETURN NEW;
END;
$yeni$;
  canli text;
  yetkili boolean;
  ayar text[];
BEGIN
  SELECT p.prosrc, p.prosecdef, p.proconfig INTO canli, yetkili, ayar
  FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
  WHERE n.nspname = 'public' AND p.proname = 'log_fiyat_degisimi';

  IF canli IS NULL THEN
    RAISE EXCEPTION 'log_fiyat_degisimi canlida yok; hicbir sey degistirilmedi. Bu mesaji Claude''a ilet.';
  END IF;
  -- CREATE OR REPLACE nitelikleri varsayılana döndürür; beklenmeyen bir
  -- nitelik sessizce kaybolmasın.
  IF yetkili THEN
    RAISE EXCEPTION 'log_fiyat_degisimi SECURITY DEFINER; beklenmiyordu, hicbir sey degistirilmedi. Bu mesaji Claude''a ilet.';
  END IF;
  IF ayar IS NOT NULL AND ayar <> ARRAY['search_path=public'] THEN
    RAISE EXCEPTION 'log_fiyat_degisimi ayarlari beklenenden farkli (%); hicbir sey degistirilmedi. Bu mesaji Claude''a ilet.', ayar;
  END IF;

  IF btrim(regexp_replace(canli, '\s+', ' ', 'g')) = btrim(regexp_replace(yeni, '\s+', ' ', 'g')) THEN
    RAISE NOTICE 'tetikleyici zaten yeni tanimda';
  ELSIF btrim(regexp_replace(canli, '\s+', ' ', 'g')) = btrim(regexp_replace(eski, '\s+', ' ', 'g')) THEN
    EXECUTE format(
      'CREATE OR REPLACE FUNCTION public.log_fiyat_degisimi() RETURNS trigger '
      'LANGUAGE plpgsql SET search_path = public AS %L',
      yeni
    );
  ELSE
    RAISE EXCEPTION 'canli tanim beklenenden farkli; hicbir sey degistirilmedi. Bu mesaji Claude''a ilet.';
  END IF;
  ALTER FUNCTION public.log_fiyat_degisimi() SET search_path = public;
END
$tetikleyici$;

UPDATE public.istasyonlar AS i
SET ilce = d.yeni, guncellenme_tarihi = now()
FROM (VALUES
  ('28fee225-d703-4749-ae08-d2def8933723'::uuid, '',            'ESENYURT'),   -- ÇAKMAKLI KIRAÇ; adres "ESENYURT 12, 34510"
  ('2aae2c1e-e4f4-4f54-9a1e-3b81e2382e4e'::uuid, '',            'BASAKSEHIR'), -- BAŞAKŞEHİR ORGANİZE; Sabahattin Zaim Cd., İkitelli OSB
  ('e36f974e-5f8f-43cd-8a57-2fadc15b3e30'::uuid, 'MASLAK',      'SARIYER'),    -- ACIBADEM H-MASLAK
  ('a8ddeff1-9fb2-4276-a112-7e321fe8e83a'::uuid, 'ZEKERIYAKOY', 'SARIYER')     -- ACIBADEM TM-ZEKER
) AS d(id, eski, yeni)
WHERE i.id = d.id
  AND i.marka = 'Shell'
  AND i.il = 'ISTANBUL'
  AND coalesce(i.ilce, '') = d.eski;

CREATE SCHEMA IF NOT EXISTS arsiv;
REVOKE ALL ON SCHEMA arsiv FROM PUBLIC, anon, authenticated;
CREATE TABLE IF NOT EXISTS arsiv.shell_fiyat_gecmisi_eylul_2026 (LIKE public.fiyat_gecmisi);
REVOKE ALL ON TABLE arsiv.shell_fiyat_gecmisi_eylul_2026 FROM PUBLIC, anon, authenticated;
COMMENT ON TABLE arsiv.shell_fiyat_gecmisi_eylul_2026 IS
  'Shell turkiyeshell.com/pompatest donemi fiyat gecmisi (3 May - 9 Eyl 2026). B9, 21 Ara 2026.';

DO $arsiv$
DECLARE
  tasinan bigint;
BEGIN
  WITH silinen AS (
    DELETE FROM public.fiyat_gecmisi AS g
    USING public.istasyonlar AS i
    WHERE i.id = g.istasyon_id
      AND i.marka = 'Shell'
      AND g.degisim_tarihi < '2026-09-10T00:00:00Z'
    RETURNING g.*
  )
  -- Geri alma (b9_geri_alma.sql) sonrası yeniden çalışırsa satır arşivde zaten
  -- var; aynı id ikinci kez yazılmaz (arşiv tablosunda anahtar yok).
  INSERT INTO arsiv.shell_fiyat_gecmisi_eylul_2026
  SELECT s.* FROM silinen AS s
  WHERE NOT EXISTS (SELECT 1 FROM arsiv.shell_fiyat_gecmisi_eylul_2026 AS a WHERE a.id = s.id);
  GET DIAGNOSTICS tasinan = ROW_COUNT;
  -- 21 Aralık ölçümü 84.468 satır; çok daha fazlası bir yanlış anlamadır.
  IF tasinan > 90000 THEN
    RAISE EXCEPTION 'arsive tasinacak satir beklenenden fazla (%); hicbir sey degistirilmedi. Bu mesaji Claude''a ilet.', tasinan;
  END IF;
  RAISE NOTICE 'arsive tasinan: %', tasinan;
END
$arsiv$;

COMMIT;

SELECT 'tetikleyici' AS kontrol,
       CASE WHEN p.prosrc LIKE '%price_status IS DISTINCT FROM ''unknown''%' THEN 'yeni' ELSE 'ESKI' END AS sonuc
FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
WHERE n.nspname = 'public' AND p.proname = 'log_fiyat_degisimi'
UNION ALL
SELECT 'tetikleyici_nitelik',
       CASE WHEN p.prosecdef THEN 'DEFINER' ELSE 'INVOKER' END || ', '
       || coalesce(array_to_string(p.proconfig, ' '), 'ayar yok')
FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
WHERE n.nspname = 'public' AND p.proname = 'log_fiyat_degisimi'
UNION ALL
SELECT 'tetikleyici_bagli', count(*)::text
FROM pg_trigger
WHERE tgrelid = 'public.fiyatlar'::regclass
  AND tgfoid = 'public.log_fiyat_degisimi()'::regprocedure
  AND tgenabled <> 'D'
UNION ALL
SELECT 'ilce_duzeltilen', count(*)::text
FROM public.istasyonlar
WHERE id IN ('28fee225-d703-4749-ae08-d2def8933723', '2aae2c1e-e4f4-4f54-9a1e-3b81e2382e4e',
             'e36f974e-5f8f-43cd-8a57-2fadc15b3e30', 'a8ddeff1-9fb2-4276-a112-7e321fe8e83a')
  AND ilce IN ('ESENYURT', 'BASAKSEHIR', 'SARIYER')
UNION ALL
SELECT 'shell_eski_gecmis', count(*)::text
FROM public.fiyat_gecmisi g JOIN public.istasyonlar i ON i.id = g.istasyon_id
WHERE i.marka = 'Shell' AND g.degisim_tarihi < '2026-09-10T00:00:00Z'
UNION ALL
SELECT 'arsivde', count(*)::text FROM arsiv.shell_fiyat_gecmisi_eylul_2026
UNION ALL
SELECT 'arsiv_erisimi',
       CASE WHEN has_schema_privilege('anon', 'arsiv', 'USAGE')
              OR has_schema_privilege('authenticated', 'arsiv', 'USAGE') THEN 'VAR' ELSE 'yok' END;
