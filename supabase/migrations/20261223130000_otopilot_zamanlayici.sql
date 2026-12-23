-- Otopilot'u zamanında başlatan zamanlayıcı (B12, 23 Aralık 2026)
--
-- Sorun: GitHub zamanlanmış koşuları geciktiriyor, bazen hiç başlatmıyor. Aralık
-- 2026'da koşular dilimlerinden 1-5 saat geç başladı; 11 Aralık'taki benzin zammı
-- 10 saat sonra görüldü. Zam bildirimi bu gecikmeyle işe yaramaz.
--
-- Çözüm: pg_cron, pg_net ile GitHub'ın workflow_dispatch çağrısını yapar; o koşu
-- hemen başlar. GitHub'ın kendi zamanlaması 40 dakika sonraya yedek kalır,
-- buradan başlayan koşu varsa kendini atlar, yoksa alarm açar
-- (scraper/yedek_kosu.py). Yanıt burada denetlenmez: anahtarın süresi dolsa da
-- pg_cron ya da pg_net dursa da sonuç aynıdır, koşu başlamamıştır.
--
-- Anahtar Vault'ta `github_dispatch_token` adıyla durur (kurulum: runbook §6).
--
-- `private` şeması Data API'ye açık değildir ve anon/authenticated giremez:
-- dışarıdan koşu başlatılamaz.

CREATE EXTENSION IF NOT EXISTS pg_net WITH SCHEMA extensions;

CREATE SCHEMA IF NOT EXISTS private;
REVOKE ALL ON SCHEMA private FROM PUBLIC, anon, authenticated;

-- pg_net isteğinin kimliğini döndürür. İstek işlem tamamlanınca gider; yanıtı
-- birkaç saat `net._http_response`'ta durur.
CREATE OR REPLACE FUNCTION private.otopilot_tetikle(p_mod TEXT)
RETURNS BIGINT
LANGUAGE plpgsql
SET search_path = ''
AS $$
DECLARE
  anahtar TEXT;
BEGIN
  IF p_mod IS NULL OR p_mod NOT IN ('prices', 'news', 'stations', 'health') THEN
    RAISE EXCEPTION 'Bilinmeyen otopilot modu: %', p_mod;
  END IF;
  SELECT decrypted_secret INTO anahtar
  FROM vault.decrypted_secrets WHERE name = 'github_dispatch_token';
  IF COALESCE(anahtar, '') = '' THEN
    RAISE EXCEPTION 'Vault''ta github_dispatch_token yok (runbook §6)';
  END IF;

  RETURN net.http_post(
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
END;
$$;

REVOKE ALL ON FUNCTION private.otopilot_tetikle(TEXT) FROM PUBLIC, anon, authenticated;

-- Saatler UTC. cron.schedule aynı adlı işi günceller.
SELECT cron.schedule('fullet-otopilot-fiyat', '20 3,9,15,21 * * *', $$SELECT private.otopilot_tetikle('prices')$$);
SELECT cron.schedule('fullet-otopilot-haber', '50 5,17 * * *', $$SELECT private.otopilot_tetikle('news')$$);
SELECT cron.schedule('fullet-otopilot-istasyon', '40 1 * * 0', $$SELECT private.otopilot_tetikle('stations')$$);
