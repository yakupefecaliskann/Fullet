-- #############################################################################
-- ARŞİV (20 Aralık 2026): BU DOSYAYI ÇALIŞTIRMAYIN.
-- Tarihsel kayıttır; canlı şemayı temsil etmez ve bazıları kaldırılmış
-- yapıları geri getirir. Neden arşivde olduğu: database/arsiv/README.md
-- #############################################################################

-- The live database had a legacy global coordinate uniqueness rule.
-- Different official brands can legitimately publish the same station coordinates,
-- so this rule blocks valid station inventory imports.

ALTER TABLE public.istasyonlar
DROP CONSTRAINT IF EXISTS unique_koordinat;

DROP INDEX IF EXISTS public.unique_koordinat;
