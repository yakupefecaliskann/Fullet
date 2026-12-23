-- Otopilot'u zamanında başlatan zamanlayıcı (B12, 23 Aralık 2026)
--
-- Sorun: GitHub zamanlanmış koşuları geciktiriyor, bazen hiç başlatmıyor. Aralık
-- 2026'da koşular dilimlerinden 1-5 saat geç başladı; 11 Aralık'taki benzin zammı
-- 10 saat sonra görüldü. Zam bildirimi bu gecikmeyle işe yaramaz.
--
-- Çözüm: pg_cron, pg_net ile GitHub'ın workflow_dispatch çağrısını yapar; o koşu
-- hemen başlar. GitHub'ın kendi zamanlaması 40 dakika sonraya yedek kalır ve
-- buradan başlayan koşu varsa kendini atlar (scraper/yedek_kosu.py).
--
-- Anahtar Vault'ta `github_dispatch_token` adıyla durur (kurulum: runbook §6).
-- Anahtar yoksa ya da GitHub reddederse "Otopilot zamanında başlatılamadı" alarmı
-- açılır; yedek zamanlama çalışmayı sürdürür.
--
-- `private` şeması Data API'ye açık değildir ve anon/authenticated giremez:
-- dışarıdan koşu başlatılamaz.

CREATE EXTENSION IF NOT EXISTS pg_net WITH SCHEMA extensions;

CREATE SCHEMA IF NOT EXISTS private;
REVOKE ALL ON SCHEMA private FROM PUBLIC, anon, authenticated;

CREATE TABLE IF NOT EXISTS private.otopilot_tetikleri (
  istek_id BIGINT PRIMARY KEY,
  mod TEXT NOT NULL,
  istek_zamani TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  sonuc TEXT
);
REVOKE ALL ON private.otopilot_tetikleri FROM PUBLIC, anon, authenticated;

CREATE OR REPLACE FUNCTION private.otopilot_alarmi_ac(p_neden TEXT)
RETURNS VOID
LANGUAGE sql
SET search_path = ''
AS $$
  INSERT INTO public.system_alerts (severity, source, title, message)
  VALUES ('warning', 'zamanlayici', 'Otopilot zamanında başlatılamadı',
          p_neden || ' Yedek GitHub zamanlaması çalışır, ama saatlerce gecikebilir (runbook §6).')
  ON CONFLICT (source, title) WHERE status = 'open' DO NOTHING;
$$;

-- Koşuyu ister. İstek işlem tamamlanınca gider; yanıtı otopilot_tetiklerini_denetle okur.
CREATE OR REPLACE FUNCTION private.otopilot_tetikle(p_mod TEXT)
RETURNS BIGINT
LANGUAGE plpgsql
SET search_path = ''
AS $$
DECLARE
  anahtar TEXT;
  istek BIGINT;
BEGIN
  IF p_mod IS NULL OR p_mod NOT IN ('prices', 'news', 'stations', 'health') THEN
    RAISE EXCEPTION 'Bilinmeyen otopilot modu: %', p_mod;
  END IF;
  SELECT decrypted_secret INTO anahtar
  FROM vault.decrypted_secrets WHERE name = 'github_dispatch_token';
  IF COALESCE(anahtar, '') = '' THEN
    PERFORM private.otopilot_alarmi_ac('Vault''ta github_dispatch_token yok.');
    RETURN NULL;
  END IF;

  istek := net.http_post(
    url := 'https://api.github.com/repos/yakupefecaliskann/Fullet/actions/workflows/otopilot.yml/dispatches',
    body := jsonb_build_object('ref', 'main', 'inputs', jsonb_build_object('mode', p_mod, 'dry_run', '0')),
    headers := jsonb_build_object(
      'Authorization', 'Bearer ' || anahtar,
      'Accept', 'application/vnd.github+json',
      'Content-Type', 'application/json',
      'X-GitHub-Api-Version', '2022-11-28',
      'User-Agent', 'fullet-zamanlayici'
    ),
    timeout_milliseconds := 15000
  );
  INSERT INTO private.otopilot_tetikleri (istek_id, mod) VALUES (istek, p_mod);
  RETURN istek;
END;
$$;

-- Bekleyen isteklerin yanıtını yazar; en son istek başarısızsa alarmı açar, başarılıysa kapatır.
CREATE OR REPLACE FUNCTION private.otopilot_tetiklerini_denetle()
RETURNS VOID
LANGUAGE plpgsql
SET search_path = ''
AS $$
DECLARE
  son TEXT;
BEGIN
  UPDATE private.otopilot_tetikleri AS t
  SET sonuc = COALESCE(
    (SELECT CASE WHEN y.status_code BETWEEN 200 AND 299 THEN 'tamam'
                 ELSE COALESCE('GitHub ' || y.status_code, y.error_msg, 'zaman aşımı') END
     FROM net._http_response AS y WHERE y.id = t.istek_id),
    'yanıt yok')
  WHERE t.sonuc IS NULL AND t.istek_zamani < NOW() - INTERVAL '2 minutes';

  SELECT sonuc INTO son FROM private.otopilot_tetikleri
  WHERE sonuc IS NOT NULL ORDER BY istek_zamani DESC LIMIT 1;
  IF son = 'tamam' THEN
    UPDATE public.system_alerts SET status = 'resolved', resolved_at = NOW()
    WHERE source = 'zamanlayici' AND status = 'open';
  ELSIF son IS NOT NULL THEN
    PERFORM private.otopilot_alarmi_ac('Son istek başarısız: ' || son || '.');
  END IF;

  DELETE FROM private.otopilot_tetikleri WHERE istek_zamani < NOW() - INTERVAL '30 days';
END;
$$;

REVOKE ALL ON ALL FUNCTIONS IN SCHEMA private FROM PUBLIC, anon, authenticated;

-- Saatler UTC. cron.schedule aynı adlı işi günceller.
SELECT cron.schedule('fullet-otopilot-fiyat', '20 3,9,15,21 * * *', $$SELECT private.otopilot_tetikle('prices')$$);
SELECT cron.schedule('fullet-otopilot-haber', '50 5,17 * * *', $$SELECT private.otopilot_tetikle('news')$$);
SELECT cron.schedule('fullet-otopilot-istasyon', '40 1 * * 0', $$SELECT private.otopilot_tetikle('stations')$$);
SELECT cron.schedule('fullet-otopilot-denetim', '25,55 1,3,5,9,15,17,21 * * *', $$SELECT private.otopilot_tetiklerini_denetle()$$);
