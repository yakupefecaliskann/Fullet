-- B9 geri alma (21 Aralık 2026). YALNIZCA b9_canliya_hazirlik.sql'den sonra bir sorun çıkarsa.
-- Shell fiyatlarını durdurmak ayrı iştir: PR #41'in birleştirme commit'i geri alınır
-- (revert); fiyatlar sonra tazelik kuralıyla bayatlar. Bu betik ondan bağımsızdır.
-- Supabase Dashboard → SQL Editor → bu dosyanın TAMAMINI yapıştır → Run. Tek işlem.
--
-- 1) Fiyat geçmişi tetikleyicisi eski tanımına döner (search_path=public korunur).
-- 2) Arşivdeki Shell Eylül geçmişi fiyat_gecmisi'ne geri taşınır. Bu arada silinmiş
--    istasyonların satırları geri gelemez (yabancı anahtar): atlanır, arşivde kalır.
--    Tekrar çalıştırmak aynı satırı iki kez eklemez; arşiv tablosu silinmez.
-- İlçe düzeltmesi geri alınmaz: B9'dan bağımsız olarak doğrudur.
--
-- Beklenen sonuç, en alttaki tablo:
--   tetikleyici                 eski
--   shell_eski_gecmis           arşivdeki satır sayısı kadar (silinmiş istasyonlar hariç)
--   arsivde_kalan_yetim         silinmiş istasyonların satırı (genelde 0)

BEGIN;

CREATE OR REPLACE FUNCTION public.log_fiyat_degisimi()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = public
AS $$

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
$$;

INSERT INTO public.fiyat_gecmisi
SELECT a.* FROM arsiv.shell_fiyat_gecmisi_eylul_2026 AS a
WHERE a.istasyon_id IN (SELECT id FROM public.istasyonlar)
  AND NOT EXISTS (SELECT 1 FROM public.fiyat_gecmisi AS g WHERE g.id = a.id);

COMMIT;

SELECT 'tetikleyici' AS kontrol,
       CASE WHEN p.prosrc LIKE '%price_status IS DISTINCT FROM ''unknown''%' THEN 'YENI' ELSE 'eski' END AS sonuc
FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
WHERE n.nspname = 'public' AND p.proname = 'log_fiyat_degisimi'
UNION ALL
SELECT 'shell_eski_gecmis', count(*)::text
FROM public.fiyat_gecmisi g JOIN public.istasyonlar i ON i.id = g.istasyon_id
WHERE i.marka = 'Shell' AND g.degisim_tarihi < '2026-09-10T00:00:00Z'
UNION ALL
SELECT 'arsivde_kalan_yetim', count(*)::text
FROM arsiv.shell_fiyat_gecmisi_eylul_2026 AS a
WHERE a.istasyon_id NOT IN (SELECT id FROM public.istasyonlar);
