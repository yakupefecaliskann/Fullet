import { describe, expect, it } from 'vitest';

import {
  BAYAT_SAAT,
  KOSU_ACIL_SAAT,
  KOSU_GECIKTI_SAAT,
  MARKALAR,
  TAZE_SAAT,
  acikAlarmlar,
  digerKosular,
  durumuHesapla,
  fiyatKosusuOzeti,
  genelDurum,
  kosuGecmisi,
  kullanimOzeti,
  markaDurumu,
} from '../src/ozet.js';

const SIMDI = Date.UTC(2026, 11, 21, 22, 0);
const saatOnce = (s) => new Date(SIMDI - s * 36e5).toISOString();

function kosu(bot, status, saat, ek = {}) {
  return { id: `${bot}-${saat}`, bot_name: bot, status, started_at: saatOnce(saat), ...ek };
}

function sayim(aktif, yakitlar, dogrulamaSaat = 1, gorunur = aktif) {
  return { aktif, gorunur, yakitlar, sonDogrulama: dogrulamaSaat === null ? null : saatOnce(dogrulamaSaat) };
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
    expect(altinda.uyarilar).toEqual([{ ton: 'uyari', metin: 'Benzin 1799/2000 istasyonda (%89)' }]);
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

  it('aktif ya da görünür istasyon yoksa sorun, taban altıysa uyarı', () => {
    expect(markaDurumu('Aytemiz', sayim(0, {}), SIMDI).ton).toBe('kotu');
    expect(markaDurumu('Aytemiz', sayim(926, tam, 1, 0), SIMDI).ton).toBe('kotu');
    const az = markaDurumu('Aytemiz', sayim(500, { 'Kursunsuz 95': 500, Motorin: 500 }), SIMDI);
    expect(az.ton).toBe('uyari');
    expect(az.uyarilar[0].metin).toBe('Aktif istasyon az: 500 < 780');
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

  it('geçmiş en fazla 8 koşu', () => {
    const kosular = Array.from({ length: 12 }, (_, i) => kosu('po_bot.py', 'success', i * 6));
    expect(kosuGecmisi(kosular, 'po_bot.py')).toHaveLength(8);
  });
});

describe('digerKosular', () => {
  it('istasyon botu 8 günden eskiyse uyarır, haber botu 24 saatten', () => {
    const d = digerKosular([
      kosu('po_station_bot.py', 'success', 8 * 24 + 1),
      kosu('opet_station_bot.py', 'success', 6 * 24),
      kosu('news_bot.py', 'success', 25),
    ], SIMDI);
    expect(Object.fromEntries(d.map((k) => [k.bot, k.ton]))).toEqual({
      'news_bot.py': 'uyari',
      'po_station_bot.py': 'uyari',
      'opet_station_bot.py': 'iyi',
    });
  });
});

describe('genelDurum', () => {
  const temiz = { alarmlar: [], fiyatKosusu: fiyatKosusuOzeti([kosu('po_bot.py', 'success', 1)], SIMDI), markalar: [], sonHaber: saatOnce(2) };

  it('temiz gün', () => {
    expect(genelDurum(temiz, SIMDI)).toEqual({ ton: 'iyi', baslik: 'Her şey yolunda', nedenler: [] });
  });

  it('okunamayan bölüm temiz sayılmaz', () => {
    const g = genelDurum({ ...temiz, okunamayan: ['markalar'] }, SIMDI);
    expect(g.ton).toBe('uyari');
    expect(g.nedenler[0].metin).toBe('Okunamadı: markalar');
  });

  it('koşular okunamadıysa koşu yaşı ayrıca suçlanmaz', () => {
    const g = genelDurum({ ...temiz, fiyatKosusu: fiyatKosusuOzeti([], SIMDI), okunamayan: ['kosular'] }, SIMDI);
    expect(g.nedenler.map((n) => n.metin)).toEqual(['Okunamadı: koşular']);
  });

  it('hata alarmı sorundur, uyarı alarmı uyarı', () => {
    const hata = genelDurum({ ...temiz, alarmlar: [{ severity: 'error', status: 'open' }, { severity: 'warning', status: 'open' }] }, SIMDI);
    expect([hata.ton, hata.nedenler[0].metin]).toEqual(['kotu', '2 açık alarm, 1 tanesi hata']);
    expect(genelDurum({ ...temiz, alarmlar: [{ severity: 'warning', status: 'open' }] }, SIMDI).nedenler[0].metin).toBe('1 açık uyarı');
  });

  it('bütün koşu gecikmişse botlar ayrıca gecikti denmez', () => {
    const fiyatKosusu = fiyatKosusuOzeti([kosu('po_bot.py', 'success', 20), kosu('tp_bot.py', 'success', 20)], SIMDI);
    const g = genelDurum({ ...temiz, fiyatKosusu }, SIMDI);
    expect(g.nedenler.map((n) => n.metin)).toEqual(['Son fiyat koşusu 20 saat önce']);
  });

  it('tek duran bot adıyla söylenir', () => {
    const fiyatKosusu = fiyatKosusuOzeti([kosu('po_bot.py', 'success', 1), kosu('tp_bot.py', 'success', 30)], SIMDI);
    expect(genelDurum({ ...temiz, fiyatKosusu }, SIMDI).nedenler.map((n) => n.metin))
      .toEqual(['Türkiye Petrolleri: 30 saattir koşmadı']);
  });

  it('tek başarısız bot durumuyla söylenir', () => {
    const fiyatKosusu = fiyatKosusuOzeti([kosu('po_bot.py', 'success', 1), kosu('tp_bot.py', 'failed', 1)], SIMDI);
    expect(genelDurum({ ...temiz, fiyatKosusu }, SIMDI).nedenler.map((n) => n.metin))
      .toEqual(['Türkiye Petrolleri: son koşu başarısız']);
  });

  it('haber 48 saatten eskiyse uyarı', () => {
    expect(genelDurum({ ...temiz, sonHaber: saatOnce(49) }, SIMDI).nedenler[0].metin).toBe('Son haber 2 gün önce');
    expect(genelDurum({ ...temiz, sonHaber: null }, SIMDI).nedenler[0].metin).toBe('Haber yok');
  });
});

describe('acikAlarmlar ve kullanimOzeti', () => {
  it('önce hata, sonra en yeni; kapalılar düşer', () => {
    const a = acikAlarmlar([
      { id: 1, severity: 'warning', status: 'open', created_at: saatOnce(1) },
      { id: 2, severity: 'error', status: 'open', created_at: saatOnce(5) },
      { id: 3, severity: 'critical', status: 'resolved', created_at: saatOnce(0) },
      { id: 4, severity: 'warning', status: 'open', created_at: saatOnce(0.5) },
    ]);
    expect(a.map((x) => x.id)).toEqual([2, 4, 1]);
  });

  it('sürümler çoktan aza, eşitlikte yeni sürüm önce, bilinmeyen en sonda', () => {
    const k = kullanimOzeti({ simdi: 1, gun: 2, hafta: 3, ay: 4, yeniHafta: 1 },
      [{ app_version: '1.0.6' }, { app_version: '1.0.7' }, { app_version: '1.0.10' }, { app_version: null }, { app_version: '1.0.7' }]);
    expect(k.surumler.map((s) => s.surum)).toEqual(['1.0.7', '1.0.10', '1.0.6', 'bilinmiyor']);
  });
});

describe('durumuHesapla', () => {
  it('markalar okunamadıysa boş veriyle "sorun" hesaplanmaz', () => {
    const d = durumuHesapla({
      veri: { kosular: [kosu('po_bot.py', 'success', 1)], alarmlar: [], kullanim: null, haber: { sonHaber: saatOnce(1), gunluk: 3 } },
      hatalar: [{ bolum: 'markalar', mesaj: 'zaman aşımı' }],
    }, SIMDI);
    expect(d.markalar).toEqual([]);
    expect(d.genel.nedenler.map((n) => n.metin)).toEqual(['Okunamadı: markalar']);
  });

  it('sağlıklı veride her marka için bir kart', () => {
    const tam = { aktif: 3000, gorunur: 3000, sonDogrulama: saatOnce(1), yakitlar: { 'Kursunsuz 95': 3000, Motorin: 3000, LPG: 3000 } };
    const d = durumuHesapla({
      veri: {
        kosular: [kosu('po_bot.py', 'success', 1)],
        alarmlar: [],
        markalar: Object.fromEntries(MARKALAR.map((m) => [m, tam])),
        kullanim: { sayim: { simdi: 0, gun: 1, hafta: 2, ay: 3, yeniHafta: 0 }, surumler: [] },
        haber: { sonHaber: saatOnce(1), gunluk: 3 },
      },
      hatalar: [],
    }, SIMDI);
    expect(d.markalar.map((m) => m.marka)).toEqual(MARKALAR);
    expect(d.genel.ton).toBe('iyi');
  });
});
