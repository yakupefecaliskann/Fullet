-- Bekçi: fiyat koşuları tümden durursa haber verir. Canlıya 26 Aralık 2026'da uygulandı.
--
-- Sorun: bütün alarmları GitHub Actions'taki koşular açıyor. GitHub koşuyu
-- başlatmazsa (yedek zamanlama da GitHub'da) alarm açacak kimse kalmaz: panel ve
-- Discord sessiz kalır, fiyatlar 18 saatte bayatlar, 48 saatte gizlenir.
--
-- Çözüm: pg_cron her yarım saatte son fiyat koşusunun yaşına bakar. Ters yönü
-- (Supabase durursa) GitHub koşusu zaten haber verir: telemetry.create_system_alert
-- veritabanına ulaşamasa da Discord'a yazar.
--
-- Discord adresi Vault'ta `discord_webhook_url` adıyla durur. Yoksa alarm yine
-- tabloya yazılır ve Fullet Durum'da görünür, yalnızca mesaj gitmez.

CREATE OR REPLACE FUNCTION private.bekci()
RETURNS TEXT
LANGUAGE plpgsql
SET search_path = ''
AS $$
DECLARE
  -- Dilimler 6 saatte bir; yedek 40 dk sonra, koşu ~30 dk. 8 saat = bir dilim kaçtı.
  esik CONSTANT INTERVAL := INTERVAL '8 hours';
  c_baslik CONSTANT TEXT := 'Fiyat koşuları durdu';
  son TIMESTAMPTZ;
  mesaj TEXT;
  acilan BIGINT;
  adres TEXT;
BEGIN
  SELECT max(started_at) INTO son FROM public.bot_runs
  WHERE run_mode IN ('prices', 'all');

  IF son > now() - esik THEN
    UPDATE public.system_alerts SET status = 'resolved', resolved_at = now()
    WHERE source = 'bekci' AND title = c_baslik AND status = 'open';
    RETURN 'calisiyor';
  END IF;

  mesaj := format('Son fiyat koşusu %s (Türkiye saati). GitHub Actions koşu başlatmıyor olabilir; '
                  '48 saat sürerse fiyatlar uygulamada gizlenir.',
                  COALESCE(to_char(son AT TIME ZONE 'Europe/Istanbul', 'DD.MM.YYYY HH24:MI'), 'kaydı yok'));
  INSERT INTO public.system_alerts (severity, source, title, message)
  SELECT 'critical', 'bekci', c_baslik, mesaj
  WHERE NOT EXISTS (SELECT 1 FROM public.system_alerts
                    WHERE source = 'bekci' AND title = c_baslik AND status = 'open')
  RETURNING id INTO acilan;
  IF acilan IS NULL THEN
    RETURN 'alarm zaten açık';
  END IF;

  SELECT decrypted_secret INTO adres FROM vault.decrypted_secrets WHERE name = 'discord_webhook_url';
  IF COALESCE(adres, '') = '' THEN
    RETURN 'alarm açıldı, Discord adresi yok';
  END IF;
  PERFORM net.http_post(
    url := adres,
    body := jsonb_build_object('embeds', jsonb_build_array(jsonb_build_object(
      'title', '[CRITICAL] ' || c_baslik, 'description', mesaj, 'color', 16711680))),
    headers := jsonb_build_object('Content-Type', 'application/json'),
    timeout_milliseconds := 15000
  );
  RETURN 'alarm açıldı, Discord''a gönderildi';
END;
$$;

REVOKE ALL ON FUNCTION private.bekci() FROM PUBLIC, anon, authenticated;

-- Geri alma: SELECT cron.unschedule('fullet-bekci'); DROP FUNCTION private.bekci();
SELECT cron.schedule('fullet-bekci', '10,40 * * * *', $$SELECT private.bekci()$$);
