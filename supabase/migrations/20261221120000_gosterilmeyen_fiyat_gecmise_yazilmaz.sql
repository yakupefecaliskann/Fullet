-- Gösterilmeyen fiyatın yenilenmesi fiyat geçmişine yazılmaz (B9, 21 Aralık 2026)
--
-- Sorun: log_fiyat_degisimi her fiyat değişiminde fiyat_gecmisi'ne satır ekler.
-- Bir kaynak uzun süre düşüp geri geldiğinde (fiyat 48 saatten eski, durum
-- `unknown`, kullanıcıya gösterilmiyor) ilk yazma, aradaki bütün farkı "şimdi
-- olmuş" bir değişim gibi kaydeder. Yayındaki uygulama (1.0.7) fiyat_gecmisi'ni
-- ham okur: istasyon detayında ve favori kartında "↓ -3,00 TL · 0 saat önce"
-- görünür. Emsal: 6 Kasım 2026'da Aytemiz'in 912 istasyonuna -5,99 TL düştü.
-- Shell, EPDK'dan ilk fiyatını aldığında 1.292 istasyonun iki yakıtında aynısı
-- olacaktı (Eylül fiyatı 78,50 → bugün ~76,80).
--
-- Kural: önceki fiyat kullanıcıya gösteriliyorduysa (fresh, stale ya da boş
-- durum; uygulama boşu fresh sayar) değişim yazılır. `unknown` iken yazılmaz.
-- Bedeli: kesinti sırasında olan gerçek bir değişim de geçmişe yazılmaz.
--
-- Gövde canlıdaki tanımdan gelir (22 Aralık 2026'da okundu); 20260505195000'deki
-- canlıya hiç uygulanmamış. Orada tetikleyici BEFORE UPDATE'ti ve son_guncelleme'yi
-- de yazıyordu; canlıda AFTER UPDATE ve o alanı botlar yazıyor.
--
-- search_path sabit: canlıdaki diğer fonksiyonlar gibi (bkz. 20261124120000).
-- Canlıya database/b9_canliya_hazirlik.sql ile uygulanır: canlı tanımı ve
-- nitelikleri önce kontrol eder, beklenenden farklıysa hiçbir şeyi değiştirmez.

CREATE OR REPLACE FUNCTION public.log_fiyat_degisimi()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = public
AS $$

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
$$;
