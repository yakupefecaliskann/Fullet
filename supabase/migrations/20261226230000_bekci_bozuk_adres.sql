-- Bekçi: Vault'taki Discord adresi bozuksa alarm yine tabloya yazılır (26 Aralık 2026).
--
-- Adres yerine örnek yazı kaydedilmişti; net.http_post geçersiz adreste hata
-- veriyor ve işlemle birlikte yeni açılan alarmı da geri alıyordu. Gönderim artık
-- kendi bloğunda. Zamanlama ve yetkiler 20261226120000'deki gibi kalır.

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
  -- Bozuk adreste http_post hata verir; hata yukarı çıksaydı açılan alarm da geri alınırdı.
  BEGIN
    PERFORM net.http_post(
      url := adres,
      body := jsonb_build_object('embeds', jsonb_build_array(jsonb_build_object(
        'title', '[CRITICAL] ' || c_baslik, 'description', mesaj, 'color', 16711680))),
      headers := jsonb_build_object('Content-Type', 'application/json'),
      timeout_milliseconds := 15000
    );
  EXCEPTION WHEN OTHERS THEN
    RETURN 'alarm açıldı, Discord''a gönderilemedi (Vault: discord_webhook_url)';
  END;
  RETURN 'alarm açıldı, Discord''a gönderildi';
END;
$$;
