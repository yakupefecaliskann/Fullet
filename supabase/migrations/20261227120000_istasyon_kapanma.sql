-- Listeden düşen istasyon gizlenir, silinmez.
-- Bot kodundan ÖNCE uygulanır: istasyon botları bu sütunları okur (station_inventory_common.py).
--
-- `visibility_status` tek başına yetmez: JOB 5b fiyatı olan her gizli istasyonu bir saat içinde geri
-- açar. Karar bu yüzden ayrı sütunda durur ve JOB 5 ona uyar.
-- Geri almak: UPDATE public.istasyonlar SET kapanma_tarihi = NULL, listede_yok_ilk = NULL WHERE ...;
-- istasyon en geç bir saat içinde yeniden görünür.
BEGIN;

ALTER TABLE public.istasyonlar
  ADD COLUMN IF NOT EXISTS listede_yok_ilk TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS kapanma_tarihi TIMESTAMPTZ;
COMMENT ON COLUMN public.istasyonlar.listede_yok_ilk IS
  'Markanın listesinde ilk bulunamadığı an; listeye dönünce boşalır.';
COMMENT ON COLUMN public.istasyonlar.kapanma_tarihi IS
  'Kapanmış sayıldığı an (iki hafta üst üste listede yok ya da elle); doluyken istasyon gizlidir.';

-- Fullet Durum gizlenenleri de göstersin; herkese açık okuma politikası değişmez.
DROP POLICY IF EXISTS "admins read all istasyonlar" ON public.istasyonlar;
CREATE POLICY "admins read all istasyonlar"
  ON public.istasyonlar FOR SELECT TO authenticated
  USING ((SELECT public.is_fullet_admin()));

-- Canlıda duran bu kısıtlayıcı politika giriş yapanları da bağladığı için üstteki izni boşa çıkarıyordu.
-- Aynı koşul "public read istasyonlar" politikasında da olduğundan yönetici olmayanın gördüğü değişmez.
DROP POLICY IF EXISTS "restrict active istasyonlar" ON public.istasyonlar;
CREATE POLICY "restrict active istasyonlar"
  ON public.istasyonlar AS RESTRICTIVE FOR SELECT TO anon
  USING (aktif IS TRUE AND visibility_status IN ('visible', 'low_priority'));

-- Aynı adla çağrı var olan işi günceller. Tek değişiklik `kapanma_tarihi` koşullarıdır.
SELECT cron.schedule(
    'fullet-resolve-station-visibility',
    '15 * * * *',
    $$
    -- 5a) Gösterilebilir fiyatı olmayanı gizle.
    UPDATE public.istasyonlar i
    SET visibility_status = 'hidden'
    WHERE i.visibility_status <> 'hidden'
      AND i.marka <> 'Shell'
      AND NOT EXISTS (
          SELECT 1 FROM public.fiyatlar f
          WHERE f.istasyon_id = i.id
            AND f.price_status IN ('fresh', 'stale')
      );

    -- 5b) Fiyatı geri gelen gizli istasyonu geri getir.
    UPDATE public.istasyonlar i
    SET visibility_status = 'visible'
    WHERE i.visibility_status = 'hidden'
      AND i.aktif = TRUE
      AND i.kapanma_tarihi IS NULL
      AND (i.marka = 'Shell' OR EXISTS (
          SELECT 1 FROM public.fiyatlar f
          WHERE f.istasyon_id = i.id
            AND f.price_status IN ('fresh', 'stale')
      ));

    -- 5c) Pasif ya da kapanmış istasyon asla görünür olmaz.
    UPDATE public.istasyonlar
    SET visibility_status = 'hidden'
    WHERE (aktif = FALSE OR kapanma_tarihi IS NOT NULL) AND visibility_status <> 'hidden';

    -- 5d) GERİ DÖNÜŞ KOLU: fiyatı tazelenen `low_priority` istasyonu geri getir.
    --     JOB 3 ile AYNI yükleme bağlıdır ("gösterilebilir fiyatı var mı?"),
    --     bu yüzden salınım üretmez — JOB 3'ün başlığındaki nota bak.
    UPDATE public.istasyonlar i
    SET visibility_status = 'visible'
    WHERE i.visibility_status = 'low_priority'
      AND i.aktif = TRUE
      AND i.kapanma_tarihi IS NULL
      AND (i.marka = 'Shell' OR EXISTS (
          SELECT 1 FROM public.fiyatlar f
          WHERE f.istasyon_id = i.id
            AND f.price_status IN ('fresh', 'stale')
      ));
    $$
);

COMMIT;
