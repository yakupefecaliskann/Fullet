-- 4 Shell İstanbul istasyonunun ilçesi (B9, 21 Aralık 2026)
--
-- Eylül'deki turkiyeshell.com/pompatest kayıtlarından kalan dört istasyonun
-- ilçesi boş ya da mahalle adı (MASLAK, ZEKERIYAKOY). İstanbul fiyatı iki yaka
-- (Anadolu/Avrupa) olarak gelir; yakası tanınmayan istasyon doğrudan fiyat
-- alamaz. İlçeler canlı konum ve adreslerle doğrulandı; dördü de Avrupa yakası.
-- Koşul eski değere bağlı: tekrar çalıştırmak zararsız, başka satıra dokunmaz.

UPDATE public.istasyonlar AS i
SET ilce = d.yeni, guncellenme_tarihi = now()
FROM (VALUES
  ('28fee225-d703-4749-ae08-d2def8933723'::uuid, '',            'ESENYURT'),   -- ÇAKMAKLI KIRAÇ; adres "ESENYURT 12, 34510"
  ('2aae2c1e-e4f4-4f54-9a1e-3b81e2382e4e'::uuid, '',            'BASAKSEHIR'), -- BAŞAKŞEHİR ORGANİZE; Sabahattin Zaim Cd., İkitelli OSB
  ('e36f974e-5f8f-43cd-8a57-2fadc15b3e30'::uuid, 'MASLAK',      'SARIYER'),    -- ACIBADEM H-MASLAK
  ('a8ddeff1-9fb2-4276-a112-7e321fe8e83a'::uuid, 'ZEKERIYAKOY', 'SARIYER')     -- ACIBADEM TM-ZEKER
) AS d(id, eski, yeni)
WHERE i.id = d.id
  AND i.marka = 'Shell'
  AND i.il = 'ISTANBUL'
  AND coalesce(i.ilce, '') = d.eski;
