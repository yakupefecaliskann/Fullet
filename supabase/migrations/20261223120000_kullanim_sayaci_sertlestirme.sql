-- Kullanım sayacının şişirilmesi sınırlanır (B7, F-G3; 23 Aralık 2026)
--
-- Sorun: record_app_heartbeat anon'a açık (uygulamada hesap yok) ve p_install_id
-- serbest. Rastgele kimliklerle çağıran herkes haftalık etkin cihaz sayısını
-- istediği kadar yükseltebilir; sürüm alanı da serbest metin.
--
-- Kural:
-- - Kayıtlı cihaz: son yazmadan 5 dakika geçmediyse ve sürüm aynıysa yazılmaz
--   (uygulama açıkken 15 dakikada bir çağırır).
-- - Yeni cihaz: kimlik rastgele (v4) UUID olmalı ve son bir saatte yaklaşık 60 yeni
--   cihaz kabul edilir (sayım kilitsizdir: aynı anda gelen çağrılar sınırı birkaç
--   satır aşabilir). Sınır dolunca çağrı sessizce atlanır; gerçek cihaz bir
--   sonraki çağrısında yeniden dener. Aralık 2026'da en yoğun saatte
--   6 yeni cihaz geldi.
-- - Sürüm sürüm numarasına benzemiyorsa boş yazılır.
--
-- Bu, şişirmeyi önlemez; günde yaklaşık 1.440 cihazla sınırlar.
-- scraper/kullanim_denetimi.py olağandışı artışı alarma çevirir. Cihazı gerçekten
-- doğrulamak Play Integrity ister; bugünkü ölçekte gerekmiyor.
--
-- İmza aynı: yayındaki uygulamalar değişmeden çalışır.
-- Geri alma: önceki gövde database/arsiv/admin_observability_repair.sql'de.

CREATE INDEX IF NOT EXISTS app_heartbeats_first_seen_idx
ON public.app_heartbeats (first_seen);

CREATE OR REPLACE FUNCTION public.record_app_heartbeat(
  p_install_id UUID,
  p_app_version TEXT DEFAULT NULL,
  p_platform TEXT DEFAULT NULL
)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  yazma_araligi CONSTANT INTERVAL := INTERVAL '5 minutes';
  saatlik_yeni_cihaz_siniri CONSTANT INTEGER := 60;
  v4_uuid CONSTANT TEXT := '^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$';
  surum TEXT := SUBSTRING(p_app_version FROM '^[0-9]{1,4}(?:[.][0-9]{1,4}){1,3}$');
  ortam TEXT := NULLIF(LEFT(COALESCE(p_platform, ''), 32), '');
BEGIN
  UPDATE public.app_heartbeats AS h
  SET last_seen = NOW(),
      app_version = COALESCE(surum, h.app_version),
      platform = COALESCE(ortam, h.platform),
      heartbeat_count = h.heartbeat_count + 1
  WHERE h.install_id = p_install_id
    AND (h.last_seen < NOW() - yazma_araligi
         OR h.app_version IS DISTINCT FROM COALESCE(surum, h.app_version));
  IF FOUND THEN
    RETURN;
  END IF;

  IF p_install_id IS NULL OR p_install_id::TEXT !~ v4_uuid THEN
    RETURN;
  END IF;
  IF (SELECT COUNT(*) FROM public.app_heartbeats
      WHERE first_seen > NOW() - INTERVAL '1 hour') >= saatlik_yeni_cihaz_siniri THEN
    RETURN;
  END IF;

  -- Kayıtlı ama yeni yazılmış cihaz da buraya gelir; çakışma onu atlar.
  INSERT INTO public.app_heartbeats (install_id, app_version, platform)
  VALUES (p_install_id, surum, ortam)
  ON CONFLICT (install_id) DO NOTHING;
END;
$$;

REVOKE ALL ON FUNCTION public.record_app_heartbeat(UUID, TEXT, TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.record_app_heartbeat(UUID, TEXT, TEXT) TO anon, authenticated;
