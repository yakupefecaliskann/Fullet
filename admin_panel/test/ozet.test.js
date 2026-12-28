import { describe, expect, it } from 'vitest';

import {
  BAYAT_SAAT, BILDIRIM_KOSUSU, DIGER_BOTLAR, GRAFIK_GUN, KOSU_ACIL_SAAT, KOSU_GECIKTI_SAAT, TAZE_SAAT,
  bildirimListesi, digerKosular, fiyatKosusuOzeti, geriDondu, gonderimOzeti, ilFiyatlari, istasyonDegisimleri,
  kosuGecmisi, kosuTonu, kullanimOzeti, markaDurumu,
} from '../src/ozet.js';
import { gunMetni } from '../src/zaman.js';

const SIMDI = Date.UTC(2026, 11, 21, 22, 0);
const saatOnce = (s) => new Date(SIMDI - s * 36e5).toISOString();

function kosu(bot, status, saat, ek = {}) {
  return { id: `${bot}-${saat}`, bot_name: bot, status, started_at: saatOnce(saat), ...ek };
}

function sayim(istasyon, yakitlar, dogrulamaSaat = 1) {
  return { istasyon, yakitlar, sonDogrulama: dogrulamaSaat === null ? null : saatOnce(dogrulamaSaat) };
}

describe('markaDurumu', () => {
  const tam = { 'Kursunsuz 95': 1000, Motorin: 1000, LPG: 1000 };

  it('sağlıklı marka uyarısız', () => {
    const m = markaDurumu('Petrol Ofisi', sayim(2589, { 'Kursunsuz 95': 2589, Motorin: 2589, LPG: 2589 }), SIMDI);
    expect(m.ton).toBe('iyi');
    expect(m.uyarilar).toEqual([]);
  });

  it('beklenen yakıt kapsamı %90 sınırı', () => {
    const sinirda = markaDurumu('Opet', sayim(2000, { 'Kursunsuz 95': 1800, Motorin: 2000, LPG: 0 }), SIMDI);
    expect(sinirda.ton).toBe('iyi');
    const altinda = markaDurumu('Opet', sayim(2000, { 'Kursunsuz 95': 1799, Motorin: 2000, LPG: 0 }), SIMDI);
    expect(altinda.ton).toBe('uyari');
    expect(altinda.uyarilar).toEqual([{ ton: 'uyari', metin: 'Benzin 1.799/2.000 istasyonda (%89)' }]);
  });

  it('kaynağın vermediği yakıt (Opet LPG) arıza sayılmaz', () => {
    const m = markaDurumu('Opet', sayim(1286, { 'Kursunsuz 95': 1286, Motorin: 1286, LPG: 0 }), SIMDI);
    expect(m.yakitlar.find((y) => y.yakit === 'LPG').bekleniyor).toBe(false);
    expect(m.ton).toBe('iyi');
  });

  it('yalnızca konum markası fiyat ve tazelik kurallarından muaf', () => {
    const bos = sayim(1286, { 'Kursunsuz 95': 0, Motorin: 0, LPG: 0 }, null);
    const konum = markaDurumu('Opet', bos, SIMDI, new Set(['Opet']));
    expect([konum.konum, konum.ton]).toEqual([true, 'iyi']);
    // Aynı veri fiyatlı markada iki yakıtın kapsamını ve doğrulamayı uyarır.
    const fiyatli = markaDurumu('Opet', bos, SIMDI, new Set());
    expect([fiyatli.konum, fiyatli.ton, fiyatli.uyarilar.length]).toEqual([false, 'uyari', 3]);
  });

  it('doğrulama yaşı: taze, bayat, eski', () => {
    expect(markaDurumu('Aytemiz', sayim(926, tam, TAZE_SAAT), SIMDI).ton).toBe('iyi');
    expect(markaDurumu('Aytemiz', sayim(926, tam, TAZE_SAAT + 1), SIMDI).uyarilar[0].metin)
      .toBe('Fiyat 19 saattir doğrulanmadı; uygulamada "bayat"');
    expect(markaDurumu('Aytemiz', sayim(926, tam, BAYAT_SAAT + 1), SIMDI).uyarilar[0].metin)
      .toBe('Fiyat 49 saattir doğrulanmadı');
    expect(markaDurumu('Aytemiz', sayim(926, tam, null), SIMDI).ton).toBe('uyari');
  });

  it('görünür istasyon yoksa sorun, taban altıysa uyarı (sayılar tr-TR)', () => {
    const yok = markaDurumu('Aytemiz', sayim(0, {}), SIMDI);
    expect([yok.ton, yok.uyarilar[0].metin]).toEqual(['kotu', 'Kullanıcının gördüğü istasyon yok']);
    const az = markaDurumu('Opet', sayim(900, { 'Kursunsuz 95': 900, Motorin: 900 }), SIMDI);
    expect(az.ton).toBe('uyari');
    expect(az.uyarilar[0].metin).toBe('İstasyon az: 900 (taban 1.000)');
    expect(markaDurumu('Opet', sayim(1000, { 'Kursunsuz 95': 1000, Motorin: 1000 }), SIMDI).ton).toBe('iyi');
  });
});

describe('kosuTonu', () => {
  it('başarı iyi; kısmi ve bilerek atlanan uyarı; başarısız, zaman aşımı ve boş sorun', () => {
    expect(['success', 'ok', 'degraded', 'skipped', 'failed', 'timeout', 'empty', 'bilinmeyen'].map(kosuTonu))
      .toEqual(['iyi', 'iyi', 'uyari', 'uyari', 'kotu', 'kotu', 'kotu', 'kotu']);
  });
});

describe('fiyatKosusuOzeti', () => {
  it('her botun en yeni koşusu ve eskiden yeniye geçmiş', () => {
    const kosular = [kosu('po_bot.py', 'success', 1), kosu('po_bot.py', 'failed', 7), kosu('po_bot.py', 'success', 13)];
    const o = fiyatKosusuOzeti(kosular, SIMDI);
    expect(o.botlar).toHaveLength(1);
    expect(o.botlar[0].durum).toBe('success');
    expect(o.botlar[0].gecmis.map((g) => g.ton)).toEqual(['iyi', 'kotu', 'iyi']);
    expect(o.ton).toBe('iyi');
  });

  it('genel koşu yaşı: gecikti ve acil sınırları', () => {
    expect(fiyatKosusuOzeti([kosu('po_bot.py', 'success', KOSU_GECIKTI_SAAT)], SIMDI).yasTonu).toBe('iyi');
    expect(fiyatKosusuOzeti([kosu('po_bot.py', 'success', KOSU_GECIKTI_SAAT + 0.1)], SIMDI).yasTonu).toBe('uyari');
    expect(fiyatKosusuOzeti([kosu('po_bot.py', 'success', KOSU_ACIL_SAAT + 0.1)], SIMDI).yasTonu).toBe('kotu');
    expect(fiyatKosusuOzeti([], SIMDI).yasTonu).toBe('kotu');
  });

  it('öbürleri koşarken duran bot kendi yaşıyla işaretlenir', () => {
    const o = fiyatKosusuOzeti([kosu('po_bot.py', 'success', 1), kosu('tp_bot.py', 'success', 30)], SIMDI);
    expect(o.yasTonu).toBe('iyi');
    const tp = o.botlar.find((b) => b.bot === 'tp_bot.py');
    expect([tp.ton, tp.gecikti]).toEqual(['kotu', true]);
  });

  it('degraded uyarıdır, başarısız sorundur', () => {
    const o = fiyatKosusuOzeti([kosu('po_bot.py', 'degraded', 1), kosu('tp_bot.py', 'failed', 1)], SIMDI);
    expect(o.botlar.map((b) => b.ton)).toEqual(['uyari', 'kotu']);
    expect(o.ton).toBe('kotu');
  });

  it('geçmiş en yeni 8 koşu, eskiden yeniye', () => {
    // En yeni başta (created_at azalan): 0 sa önceki başarısız, diğerleri başarılı.
    const kosular = Array.from({ length: 12 }, (_, i) => kosu('po_bot.py', i === 0 ? 'failed' : 'success', i * 6));
    const gecmis = kosuGecmisi(kosular, 'po_bot.py');
    expect(gecmis).toHaveLength(8);
    expect(gecmis.at(-1)).toMatchObject({ id: 'po_bot.py-0', ton: 'kotu' });
    expect(gecmis[0].id).toBe('po_bot.py-42');
  });
});

describe('digerKosular', () => {
  it('istasyon botu 8 günden eskiyse uyarır, haber botu 24 saatten; kaydı olmayan bot da listelenir', () => {
    const d = digerKosular([
      kosu('po_station_bot.py', 'success', 8 * 24 + 1),
      kosu('opet_station_bot.py', 'success', 6 * 24),
      kosu('news_bot.py', 'success', 25),
    ], SIMDI);
    expect(d.map((k) => k.bot)).toEqual(DIGER_BOTLAR);
    const ton = Object.fromEntries(d.map((k) => [k.bot, k.ton]));
    expect([ton['news_bot.py'], ton['po_station_bot.py'], ton['opet_station_bot.py'], ton['tp_station_bot.py']])
      .toEqual(['uyari', 'uyari', 'iyi', 'uyari']);
    expect(d.find((k) => k.bot === 'tp_station_bot.py').durumAdi).toBe('Kayıt yok');
  });

  it('sınırın tam üstü uyarı değil', () => {
    const d = digerKosular([kosu('po_station_bot.py', 'success', 8 * 24), kosu('news_bot.py', 'success', 24)], SIMDI);
    expect(d.filter((k) => k.durum).map((k) => k.ton)).toEqual(['iyi', 'iyi']);
  });
});

describe('gonderimOzeti', () => {
  const gonderim = (status, saat, targets_ok) => kosu('bildirim.py', status, saat, { targets_ok, targets_total: 81 });

  it('en yeni gönderimi ve sorunlu sayısını verir, öbür koşuları saymaz', () => {
    const ozet = gonderimOzeti([gonderim('failed', 50, null), gonderim('success', 2, 81), kosu('news_bot.py', 'failed', 1)]);
    expect(ozet).toEqual({ zaman: saatOnce(2), kabul: 81, adet: 81, ton: 'iyi', gonderimSayisi: 2, hataliSayisi: 1 });
    expect(gonderimOzeti([gonderim('failed', 1, null)])).toMatchObject({ kabul: null, ton: 'kotu' });
  });

  it('gönderim yoksa null', () => {
    expect(gonderimOzeti([kosu('po_bot.py', 'success', 1)])).toBeNull();
    expect(gonderimOzeti(undefined)).toBeNull();
  });
});

describe('istasyonDegisimleri', () => {
  it('kapananı izlenenden ayırır, en yeniyi başa alır', () => {
    const satir = (id, listede_yok_ilk, kapanma_tarihi = null) => ({ id, listede_yok_ilk, kapanma_tarihi });
    const { kapanan, izlenen } = istasyonDegisimleri([
      satir('a', '2026-12-20T01:00:00Z', '2026-12-27T01:00:00Z'),
      satir('b', '2026-12-27T01:00:00Z'),
      satir('c', '2026-12-13T01:00:00Z', '2027-01-03T01:00:00Z'),
      satir('elle', null, '2026-12-28T01:00:00Z'),
    ]);
    expect(kapanan.map((s) => s.id)).toEqual(['c', 'elle', 'a']);
    expect(izlenen.map((s) => s.id)).toEqual(['b']);
  });
});

describe('kullanimOzeti', () => {
  const cihaz = (app_version, ilkSaat, sonSaat, heartbeat_count = 2) => ({
    app_version, first_seen: saatOnce(ilkSaat), last_seen: saatOnce(sonSaat), heartbeat_count,
  });
  const SAYIM = { simdi: 1, gun: 2, hafta: 3, ay: 4, yeniHafta: 1 };

  it('sürümler çoktan aza, eşitlikte yeni sürüm önce, bilinmeyen en sonda', () => {
    const k = kullanimOzeti({ sayim: SAYIM, cihazlar: ['1.0.6', '1.0.7', '1.0.10', null, '1.0.7'].map((s) => cihaz(s, 2, 1)) }, SIMDI);
    expect(k.surumler.map((s) => s.surum)).toEqual(['1.0.7', '1.0.10', '1.0.6', 'bilinmiyor']);
    expect(k.enYeniSurum.surum).toBe('1.0.10');
    expect([k.dagilimdaki, k.ay]).toEqual([5, 4]);
  });

  it('geri dönen: ilk Türkiye gününden sonraki bir günde yeniden açan', () => {
    // SIMDI 22 Aralık 01:00 TSİ: 0,5 saat öncesi 22, 2 saat öncesi 21 Aralık.
    expect(geriDondu(cihaz('1', 2, 0.5))).toBe(true);
    expect(geriDondu(cihaz('1', 20, 2))).toBe(false);
    const k = kullanimOzeti({
      sayim: SAYIM,
      cihazlar: [cihaz('1', 100, 1), cihaz('1', 600, 200), cihaz('1', 3, 3, 1), cihaz('1', 300, 300, 1)],
    }, SIMDI);
    // Son 7 günde: biri geri döndü, biri bir kez açtı. Daha eskileri haftaya girmez.
    expect([k.donenHafta, k.tekAcanHafta]).toEqual([1, 1]);
    expect(k.surumler[0]).toEqual({ surum: '1', sayi: 4, donen: 2 });
  });

  it('günlük yeni cihaz: 30 gün, boş günler sıfır, son gün bugün', () => {
    const k = kullanimOzeti({ sayim: SAYIM, cihazlar: [cihaz('1', 0.5, 0.5), cihaz('1', 2, 2), cihaz('1', 24 * 40, 1)] }, SIMDI);
    expect(k.yeniGunluk).toHaveLength(GRAFIK_GUN);
    expect(k.yeniGunluk.slice(-3).map((g) => g.deger)).toEqual([0, 1, 1]);
    expect(k.yeniGunluk.reduce((t, g) => t + g.deger, 0)).toBe(2);
    expect(gunMetni(k.yeniGunluk.at(-1).gun)).toBe('22 Ara');
  });

  it('günlük etkin: tablo yoksa ya da boşsa null, varsa eskiden yeniye', () => {
    expect(kullanimOzeti({ sayim: SAYIM, gunluk: null }, SIMDI).etkinGunluk).toBeNull();
    expect(kullanimOzeti({ sayim: SAYIM, gunluk: [] }, SIMDI).etkinGunluk).toBeNull();
    const k = kullanimOzeti({
      sayim: SAYIM, gunluk: [{ gun: '2026-12-22', etkin: 4 }, { gun: '2026-12-21', etkin: 9 }, { gun: '2026-10-01', etkin: 1 }],
    }, SIMDI);
    expect(k.etkinGunluk.map((g) => [gunMetni(g.gun), g.deger])).toEqual([['21 Ara', 9], ['22 Ara', 4]]);
  });
});

describe('bildirimListesi', () => {
  const bildirim = (kimlik, saat, ek = {}) => ({
    kimlik, tur: 'gerceklesti', baslik: kimlik, metin: 'm', konu_sayisi: 81, karar: saatOnce(saat), gonderim: 'planlandi', ...ek,
  });
  it('en yeni başta; sonuç karardan sonraki ilk gönderimden, kayıt yoksa bilinmiyor', () => {
    const liste = bildirimListesi([bildirim('eski', 90), bildirim('yeni', 5), bildirim('dusen', 30), bildirim('kuru', 50, { gonderim: 'kuru' })], [
      kosu(BILDIRIM_KOSUSU, 'success', 4.9, { targets_ok: 81, targets_total: 81 }),
      kosu(BILDIRIM_KOSUSU, 'failed', 29.9, { targets_ok: null, targets_total: 81 }),
      kosu(BILDIRIM_KOSUSU, 'success', 49.9, { targets_ok: 1, targets_total: 1 }),
      kosu('po_bot.py', 'success', 89.9),
    ]);
    expect(liste.map((b) => [b.kimlik, b.gonderildi, b.kabul, b.adet, b.ton])).toEqual([
      ['yeni', true, 81, 81, 'iyi'],
      ['dusen', true, null, 81, 'kotu'],
      ['kuru', false, null, null, 'bilinen'],
      ['eski', true, null, null, 'bilinen'],
    ]);
  });
  it('akış yoksa boş', () => expect(bildirimListesi(null, undefined)).toEqual([]));
});

describe('ilFiyatlari', () => {
  it('markalar ucuzdan pahalıya; olmayan yakıt düşer', () => {
    const [benzin, ...kalan] = ilFiyatlari({ yakitlar: { LPG: [], 'Kursunsuz 95': [{ marka: 'Shell', fiyat: 77.4 }, { marka: 'Aytemiz', fiyat: 77.29 }] } });
    expect(kalan).toEqual([]);
    expect([benzin.ad, benzin.dusuk, benzin.yuksek, benzin.markalar.map((m) => m.marka)]).toEqual(['Benzin', 77.29, 77.4, ['Aytemiz', 'Shell']]);
    expect(ilFiyatlari(null)).toEqual([]);
  });
});
