-- Shell'in Eylül'den kalan fiyat geçmişi arşive taşınır (B9, 21 Aralık 2026)
--
-- Shell'in fiyat_gecmisi'nde 3 Mayıs – 9 Eylül 2026 arasından 84.468 satır var
-- (kapanan turkiyeshell.com/pompatest dönemi). Yayındaki uygulama (1.0.7)
-- istasyon başına en yeni 20 kaydı yaşına bakmadan çizer. Shell EPDK'dan fiyat
-- alınca bu kayıtlar "son değişim" olarak görünür: fiyat o tarihten beri 1,7–3
-- TL düştüğü hâlde sparkline kırmızı "Yükseliyor" ve favori kartında yukarı ok.
-- Aradaki düşüş hiçbir zaman geçmişe yazılmayacağı için (20261221120000) bu
-- kayıtlar artık yanıltıcı.
--
-- Satırlar silinmez, `arsiv` şemasına taşınır. Şema Data API'de açık değildir;
-- anon ve authenticated'ın erişimi açıkça kaldırılır. Tarih koşulu tekrar
-- çalıştırmayı zararsız kılar: EPDK dönemi kayıtlarına dokunmaz.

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
