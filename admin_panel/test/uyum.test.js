// Durum ekranının kuralları scraper'daki kaynaklarıyla aynı kalmalı: ikisi aynı
// canlı veriye bakar ve biri "temiz" derken öbürü uyarırsa ikisine de güvenilmez.
// Bu test Python kaynaklarını okuyup sabitleri karşılaştırır; birini değiştiren
// öbürünü de değiştirmek zorunda kalır.
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

import { describe, expect, it } from 'vitest';

import {
  BAYAT_SAAT,
  BEKLENEN_YAKITLAR,
  DIGER_BOTLAR,
  FIYAT_BOTLARI,
  FIYAT_KOSU_DAKIKASI,
  FIYAT_KOSU_SAATLERI_UTC,
  KONUM_MARKALARI,
  MARKALAR,
  MIN_AKTIF_ISTASYON,
  MIN_YAKIT_KAPSAMI,
  TAZE_SAAT,
} from '../src/ozet.js';

const kok = (yol) => readFileSync(fileURLToPath(new URL(`../../${yol}`, import.meta.url)), 'utf8');
const OPS = kok('scraper/ops_report.py');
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
    const ops = Object.fromEntries(Object.entries(sozluk(OPS, 'EXPECTED_FUELS')).map(([m, d]) => [m, tirnakli(d)]));
    expect(BEKLENEN_YAKITLAR).toEqual(ops);
  });

  it('yakıt kapsamı eşiği (MIN_FUEL_COVERAGE)', () => {
    expect(MIN_YAKIT_KAPSAMI).toBe(Number(blok(OPS, 'MIN_FUEL_COVERAGE').split('=')[1]));
  });
});

describe('scraper/freshness.py ile aynı tazelik', () => {
  const TAZELIK = kok('scraper/freshness.py');
  it('FRESH_MAX_HOURS ve STALE_MAX_HOURS', () => {
    expect(TAZE_SAAT).toBe(Number(blok(TAZELIK, 'FRESH_MAX_HOURS').split('=')[1]));
    expect(BAYAT_SAAT).toBe(Number(blok(TAZELIK, 'STALE_MAX_HOURS').split('=')[1]));
  });
});

describe('run_all_bots ve otopilot ile aynı botlar ve saatler', () => {
  const BOTLAR = kok('scraper/run_all_bots.py');
  it('her fiyat botu ekranda', () => {
    expect(FIYAT_BOTLARI).toEqual(expect.arrayContaining(tirnakli(blok(BOTLAR, 'PRICE_BOTS'))));
  });
  it('istasyon botları ve haber botu', () => {
    expect([...DIGER_BOTLAR].sort()).toEqual([...tirnakli(blok(BOTLAR, 'STATION_BOTS')), 'news_bot.py'].sort());
  });
  it('fiyat koşusu saatleri', () => {
    const cron = kok('.github/workflows/otopilot.yml').match(/cron: "(\d+) ([\d,]+) \* \* \*"/);
    expect(FIYAT_KOSU_DAKIKASI).toBe(Number(cron[1]));
    expect(FIYAT_KOSU_SAATLERI_UTC).toEqual(cron[2].split(',').map(Number));
  });
});
