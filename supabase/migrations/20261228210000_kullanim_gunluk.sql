-- Günlük etkin cihaz sayısı (Fullet Durum grafiği).
--
-- app_heartbeats her cihazın yalnız ilk ve son görülmesini tutar: geçmiş bir günün
-- etkin cihaz sayısı sonradan hesaplanamaz. Her saatin 59. dakikasında o günün
-- (Türkiye saati) satırı yazılır; 23:59 koşusu günün son hâlidir. Sayım gün içinde
-- yalnız artar, kaçan bir saat sonraki koşuda tamamlanır.
--
-- Yalnız sayı tutar, cihaz kimliği tutmaz. Uygulama kodu ve record_app_heartbeat
-- değişmez.
-- Geri almak: SELECT cron.unschedule('fullet-kullanim-gunlugu');
--             DROP FUNCTION private.kullanim_gunlugu_yaz(); DROP TABLE public.kullanim_gunluk;
BEGIN;

CREATE TABLE IF NOT EXISTS public.kullanim_gunluk (
  gun DATE PRIMARY KEY,
  etkin INTEGER NOT NULL CHECK (etkin >= 0),
  yeni INTEGER NOT NULL CHECK (yeni >= 0),
  guncelleme TIMESTAMPTZ NOT NULL DEFAULT now()
);
COMMENT ON TABLE public.kullanim_gunluk IS
  'Türkiye gününe göre etkin ve yeni cihaz sayısı; private.kullanim_gunlugu_yaz her saat yazar.';

ALTER TABLE public.kullanim_gunluk ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.kullanim_gunluk FROM PUBLIC, anon, authenticated;
GRANT SELECT ON public.kullanim_gunluk TO authenticated;
-- Gecelik yedek bu rolle okur.
GRANT SELECT ON public.kullanim_gunluk TO service_role;

DROP POLICY IF EXISTS "admins read kullanim_gunluk" ON public.kullanim_gunluk;
CREATE POLICY "admins read kullanim_gunluk"
  ON public.kullanim_gunluk FOR SELECT TO authenticated
  USING ((SELECT public.is_fullet_admin()));

CREATE OR REPLACE FUNCTION private.kullanim_gunlugu_yaz()
RETURNS VOID
LANGUAGE sql
SET search_path = ''
AS $$
  WITH bugun AS (
    SELECT (now() AT TIME ZONE 'Europe/Istanbul')::date AS gun,
           date_trunc('day', now() AT TIME ZONE 'Europe/Istanbul') AT TIME ZONE 'Europe/Istanbul' AS bas
  )
  INSERT INTO public.kullanim_gunluk AS k (gun, etkin, yeni)
  SELECT b.gun,
         (SELECT count(*) FROM public.app_heartbeats h WHERE h.last_seen >= b.bas),
         (SELECT count(*) FROM public.app_heartbeats h WHERE h.first_seen >= b.bas)
  FROM bugun b
  ON CONFLICT (gun) DO UPDATE
  SET etkin = EXCLUDED.etkin, yeni = EXCLUDED.yeni, guncelleme = now();
$$;
REVOKE ALL ON FUNCTION private.kullanim_gunlugu_yaz() FROM PUBLIC;

SELECT cron.schedule('fullet-kullanim-gunlugu', '59 * * * *', $$SELECT private.kullanim_gunlugu_yaz()$$);
SELECT private.kullanim_gunlugu_yaz();

COMMIT;
