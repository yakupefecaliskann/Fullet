import { describe, expect, it } from 'vitest';

import {
  gunluSaat, onceMetni, saatOnce, sonrakiZamanlama, sureMetni, takvimGunuMetni, tsiSaat,
} from '../src/zaman.js';

const SIMDI = Date.UTC(2026, 11, 21, 22, 0);
const once = (dakika) => new Date(SIMDI - dakika * 60e3).toISOString();

describe('takvimGunuMetni', () => {
  it('beklenen günü gün ve ay olarak yazar', () => {
    expect(takvimGunuMetni('2027-01-01')).toBe('1 Oca');
    expect(takvimGunuMetni('2026-12-31')).toBe('31 Ara');
  });
});

describe('onceMetni', () => {
  it('sınırlarda doğru birimi seçer', () => {
    expect(onceMetni(once(0.5), SIMDI)).toBe('az önce');
    expect(onceMetni(once(1), SIMDI)).toBe('1 dk önce');
    expect(onceMetni(once(59), SIMDI)).toBe('59 dk önce');
    expect(onceMetni(once(60), SIMDI)).toBe('1 sa önce');
    expect(onceMetni(once(47 * 60 + 59), SIMDI)).toBe('47 sa önce');
    expect(onceMetni(once(48 * 60), SIMDI)).toBe('2 gün önce');
  });

  it('boş ya da bozuk zaman "hiç" olur, gelecek "az önce"', () => {
    expect(onceMetni(null, SIMDI)).toBe('hiç');
    expect(onceMetni('bozuk', SIMDI)).toBe('hiç');
    expect(onceMetni(new Date(SIMDI + 90e3).toISOString(), SIMDI)).toBe('az önce');
    expect(saatOnce(new Date(SIMDI + 90e3).toISOString(), SIMDI)).toBe(0);
  });
});

describe('tsiSaat', () => {
  it('Türkiye saatini (UTC+3) gün sınırında da verir', () => {
    expect(tsiSaat('2026-12-21T21:20:00Z')).toBe('00:20');
    expect(tsiSaat('2026-12-21T03:05:00Z')).toBe('06:05');
    expect(tsiSaat(null)).toBe('-');
  });
});

describe('sureMetni', () => {
  it('saniye ve dakika', () => {
    expect(sureMetni(42.4)).toBe('42 sn');
    expect(sureMetni(302)).toBe('5 dk 02 sn');
    expect(sureMetni(null)).toBe('-');
  });
});

describe('sonrakiZamanlama', () => {
  const saatler = [3, 9, 15, 21];
  it('aynı günün sonraki saati', () => {
    expect(sonrakiZamanlama(saatler, 20, Date.UTC(2026, 11, 21, 10, 0)).toISOString()).toBe('2026-12-21T15:20:00.000Z');
  });
  it('tam zamanında bir sonrakini verir', () => {
    expect(sonrakiZamanlama(saatler, 20, Date.UTC(2026, 11, 21, 15, 20)).toISOString()).toBe('2026-12-21T21:20:00.000Z');
  });
  it('gün ve ay sınırını geçer', () => {
    expect(sonrakiZamanlama(saatler, 20, Date.UTC(2026, 11, 31, 22, 0)).toISOString()).toBe('2027-01-01T03:20:00.000Z');
  });
});

describe('gunluSaat', () => {
  it('Türkiye gününe göre bugün, dün ve tarih', () => {
    // SIMDI = 22 Ara 01:00 TSİ.
    expect(gunluSaat('2026-12-21T21:20:00Z', SIMDI)).toBe('bugün 00:20');
    expect(gunluSaat('2026-12-21T20:59:00Z', SIMDI)).toBe('dün 23:59');
    expect(gunluSaat('2026-12-20T15:20:00Z', SIMDI)).toBe('20 Ara 18:20');
    expect(gunluSaat(null, SIMDI)).toBe('-');
  });
});
