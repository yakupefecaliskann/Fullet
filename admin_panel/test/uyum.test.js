// Durum ekranının kuralları scraper'daki kaynaklarıyla aynı kalmalı: ikisi aynı
// canlı veriye bakar ve biri "temiz" derken öbürü uyarırsa ikisine de güvenilmez.
// Bu test Python kaynaklarını okuyup sabitleri karşılaştırır; birini değiştiren
// öbürünü de değiştirmek zorunda kalır.
import { readdirSync, readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

import { describe, expect, it } from 'vitest';

import {
  AKIS_GUN,
  BAYAT_SAAT,
  BEKLENEN_YAKITLAR,
  DIGER_BOTLAR,
  DIGER_BOT_UYARI_SAAT,
  FIYAT_BOTLARI,
  FIYAT_KOSU_DAKIKASI,
  FIYAT_KOSU_SAATLERI_UTC,
  HABER_BAYAT_SAAT,
  HABER_KOSU_DAKIKASI,
  HABER_KOSU_SAATLERI_UTC,
  ISTASYON_BOTU_UYARI_SAAT,
  KONUM_MARKALARI,
  KOSU_GECIKTI_SAAT,
  MARKALAR,
  MIN_AKTIF_ISTASYON,
  MIN_YAKIT_KAPSAMI,
  SESSIZ_SAATLER,
  TAZE_SAAT,
  YAYIN_MIN_IL,
  kosuTonu,
} from '../src/ozet.js';
import { EPDK_KESINTI_ALARMI, EPDK_SERVIS_ALARMI } from '../src/uyarilar.js';
import { GORUNUR_DURUMLAR, GOSTERILEN_FIYAT_DURUMLARI } from '../src/veri.js';

const kok = (yol) => readFileSync(fileURLToPath(new URL(`../../${yol}`, import.meta.url)), 'utf8');
/** Eskiden yeniye; aynı işi sonradan değiştiren migration geçerlidir. */
const migrationlar = () => readdirSync(fileURLToPath(new URL('../../supabase/migrations', import.meta.url)))
  .filter((ad) => ad.endsWith('.sql')).sort().map((ad) => kok(`supabase/migrations/${ad}`));
const OPS = kok('scraper/ops_report.py');
const MODELLER = kok('scraper/models.py');
const MARKA_ADI = (ham) => (ham === 'normalize_brand("TP")' ? 'Türkiye Petrolleri' : JSON.parse(ham));
const KAPANIS = { '{': '\n}', '[': '\n]', '(': '\n)' };

// Modül düzeyindeki `AD = ...` ya da `AD: tip = ...` tanımı; çok satırlıysa
// kapanış parantezine kadar.
function blok(kaynak, ad) {
  const eslesme = new RegExp(`^${ad}(?::[^=\\n]+)? = .*$`, 'm').exec(kaynak);
  if (!eslesme) throw new Error(`${ad} bulunamadı`);
  const kapanis = KAPANIS[eslesme[0].trimEnd().slice(-1)];
  if (!kapanis) return eslesme[0];
  const son = kaynak.indexOf(kapanis, eslesme.index);
  return kaynak.slice(eslesme.index, son + kapanis.length);
}

function sozluk(kaynak, ad) {
  const satirlar = blok(kaynak, ad).split('\n').slice(1, -1).map((s) => s.trim());
  return Object.fromEntries(satirlar.filter((s) => s && !s.startsWith('#')).map((s) => {
    const [, anahtar, deger] = s.match(/^(normalize_brand\("TP"\)|"[^"]+"):\s*(.+?),?$/);
    return [MARKA_ADI(anahtar), deger];
  }));
}

const tirnakli = (metin) => [...metin.matchAll(/"([^"]+)"/g)].map((m) => m[1]);
// Boş okunan liste karşılaştırmayı sessizce geçirmesin (ör. `[*A, *B]` biçimi).
function dolu(liste) {
  expect(liste.length).toBeGreaterThan(0);
  return liste;
}

it('EPDK kesinti başlıkları scraper/epdk_bot.py ile aynı', () => {
  const bot = kok('scraper/epdk_bot.py');
  expect(blok(bot, 'SERVIS_ALARMI')).toBe(`SERVIS_ALARMI = "${EPDK_SERVIS_ALARMI}"`);
  expect(blok(bot, 'KESINTI_ALARMI')).toBe(`KESINTI_ALARMI = "${EPDK_KESINTI_ALARMI}"`);
});

describe('scraper/ops_report.py ile aynı kurallar', () => {
  it('markalar', () => {
    const ops = blok(OPS, 'BRANDS').split('\n').slice(1, -1).map((s) => s.trim().replace(/,$/, '')).map(MARKA_ADI);
    expect([...MARKALAR].sort()).toEqual([...ops].sort());
  });

  it('yalnızca konum markaları (LOCATION_ONLY_BRANDS)', () => {
    expect([...KONUM_MARKALARI].sort()).toEqual(tirnakli(blok(OPS, 'LOCATION_ONLY_BRANDS')).sort());
  });

  it('aktif istasyon tabanları (MIN_ACTIVE_STATIONS)', () => {
    const ops = Object.fromEntries(Object.entries(sozluk(OPS, 'MIN_ACTIVE_STATIONS')).map(([m, d]) => [m, Number(d)]));
    expect(MIN_AKTIF_ISTASYON).toEqual(ops);
  });

  it('beklenen yakıtlar (EXPECTED_FUELS)', () => {
    const ops = Object.fromEntries(Object.entries(sozluk(MODELLER, 'EXPECTED_FUELS')).map(([m, d]) => [m, tirnakli(d)]));
    expect(BEKLENEN_YAKITLAR).toEqual(ops);
  });

  it('yakıt kapsamı eşiği (MIN_FUEL_COVERAGE)', () => {
    expect(MIN_YAKIT_KAPSAMI).toBe(Number(blok(OPS, 'MIN_FUEL_COVERAGE').split('=')[1]));
  });

  it('görünür istasyon ve gösterilen fiyat durumları', () => {
    const MODELLER = kok('scraper/models.py');
    expect([...GORUNUR_DURUMLAR].sort()).toEqual(dolu(tirnakli(blok(MODELLER, 'USER_VISIBLE_STATUSES'))).sort());
    expect([...GOSTERILEN_FIYAT_DURUMLARI].sort()).toEqual(dolu(tirnakli(blok(MODELLER, 'SHOWN_PRICE_STATUSES'))).sort());
  });
});

describe('telemetry ve backend_health_check ile aynı koşu anlamı', () => {
  it('başarısızlık sayılmayan durumlar sorun değil; failed ve timeout sorun', () => {
    const basarisizDegil = dolu(tirnakli(blok(kok('scraper/telemetry.py'), 'NON_FAILURE_STATUSES')));
    for (const durum of basarisizDegil) expect([durum, kosuTonu(durum)]).not.toEqual([durum, 'kotu']);
    for (const durum of ['failed', 'timeout']) expect(kosuTonu(durum)).toBe('kotu');
  });

  it('fiyat koşusu sessizlik uyarısı (BOT_SILENCE_HOURS["price"])', () => {
    const fiyat = /"price":\s*\((\d+),\s*(\d+)\)/.exec(blok(kok('scraper/backend_health_check.py'), 'BOT_SILENCE_HOURS'));
    expect(KOSU_GECIKTI_SAAT).toBe(Number(fiyat[1]));
    // Panelin "sorun" eşiği backend'in hata eşiğinden geç olamaz.
    expect(TAZE_SAAT).toBeLessThanOrEqual(Number(fiyat[2]));
  });

  it('haber ve istasyon koşusu eşikleri', () => {
    const SAGLIK = kok('scraper/backend_health_check.py');
    const istasyon = /"station":\s*\((\d+) \* 24,/.exec(blok(SAGLIK, 'BOT_SILENCE_HOURS'));
    expect(ISTASYON_BOTU_UYARI_SAAT).toBe(Number(istasyon[1]) * 24);
    expect(DIGER_BOT_UYARI_SAAT['news_bot.py']).toBe(Number(blok(SAGLIK, 'NEWS_STALE_WARN_HOURS').split('=')[1]));
    expect(HABER_BAYAT_SAAT).toBe(Number(blok(SAGLIK, 'NEWS_STALE_FAIL_HOURS').split('=')[1]));
  });
});

describe('scraper/freshness.py ile aynı tazelik', () => {
  const TAZELIK = kok('scraper/freshness.py');
  it('FRESH_MAX_HOURS ve STALE_MAX_HOURS', () => {
    expect(TAZE_SAAT).toBe(Number(blok(TAZELIK, 'FRESH_MAX_HOURS').split('=')[1]));
    expect(BAYAT_SAAT).toBe(Number(blok(TAZELIK, 'STALE_MAX_HOURS').split('=')[1]));
  });
});

describe('uygulama verisi (B8) ile aynı sınırlar', () => {
  it('yayin_verisi.MIN_IL ve bildirim.AKIS_SURESI', () => {
    expect(YAYIN_MIN_IL).toBe(Number(blok(kok('scraper/yayin_verisi.py'), 'MIN_IL').split('=')[1]));
    expect(AKIS_GUN).toBe(Number(/days=(\d+)/.exec(blok(kok('scraper/bildirim.py'), 'AKIS_SURESI'))[1]));
  });

  it('sessiz saatler (bildirim.SESSIZ_BASLANGIC ve SESSIZ_BITIS)', () => {
    const saat = (ad) => Number(blok(kok('scraper/bildirim.py'), ad).split('=')[1]);
    expect(SESSIZ_SAATLER).toEqual([saat('SESSIZ_BASLANGIC'), saat('SESSIZ_BITIS')]);
  });
});

describe('run_all_bots ve zamanlayıcı ile aynı botlar ve saatler', () => {
  const BOTLAR = kok('scraper/run_all_bots.py');
  it('fiyat botları birebir aynı', () => {
    expect([...FIYAT_BOTLARI].sort()).toEqual(dolu(tirnakli(blok(BOTLAR, 'PRICE_BOTS'))).sort());
  });
  it('istasyon botları ve haber botu', () => {
    expect([...DIGER_BOTLAR].sort()).toEqual([...dolu(tirnakli(blok(BOTLAR, 'STATION_BOTS'))), 'news_bot.py'].sort());
  });
  it('fiyat, haber ve istasyon koşusu saatleri', () => {
    // Asıl saat pg_cron'da; otopilot.yml'deki cron'lar 40 dk sonraki yedek.
    const cron = (ad) => migrationlar()
      .map((sql) => sql.match(new RegExp(`cron\\.schedule\\('fullet-otopilot-${ad}', '(\\d+) ([\\d,]+) \\* \\* (\\*|\\d)'`)))
      .findLast(Boolean).slice(1);
    const saatler = (dizi) => dizi.split(',').map(Number);
    const [fiyat, haber] = [cron('fiyat'), cron('haber')];
    expect([FIYAT_KOSU_DAKIKASI, FIYAT_KOSU_SAATLERI_UTC]).toEqual([Number(fiyat[0]), saatler(fiyat[1])]);
    expect([HABER_KOSU_DAKIKASI, HABER_KOSU_SAATLERI_UTC]).toEqual([Number(haber[0]), saatler(haber[1])]);
    // uyarilar.js "pazar günü 04:40" yazar (01:40 UTC).
    expect(cron('istasyon')).toEqual(['40', '1', '0']);
  });
});
