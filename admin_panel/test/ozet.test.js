import { describe, expect, it } from 'vitest';

import {
  BAYAT_SAAT,
  BOLUMLER,
  KOSU_ACIL_SAAT,
  KOSU_GECIKTI_SAAT,
  MARKALAR,
  TAZE_SAAT,
  DIGER_BOTLAR,
  acikAlarmlar,
  digerKosular,
  durumuHesapla,
  fiyatKosusuOzeti,
  genelDurum,
  kosuGecmisi,
  kosuTonu,
  gonderimOzeti,
  istasyonDegisimleri,
  kullanimOzeti,
  markaDurumu,
  yayinDurumu,
  YAYIN_MIN_IL,
} from '../src/ozet.js';

const SIMDI = Date.UTC(2026, 11, 21, 22, 0);
const AKIS = { toplam: 2, gonderilen: 0 };
const saatOnce = (s) => new Date(SIMDI - s * 36e5).toISOString();

function kosu(bot, status, saat, ek = {}) {
  return { id: `${bot}-${saat}`, bot_name: bot, status, started_at: saatOnce(saat), ...ek };
}

function sayim(istasyon, yakitlar, dogrulamaSaat = 1) {
  return { istasyon, yakitlar, sonDogrulama: dogrulamaSaat === null ? null : saatOnce(dogrulamaSaat) };
}

// Haber ve istasyon botlarının hepsi yakın zamanda başarılı.
const digerTemiz = () => DIGER_BOTLAR.map((bot) => kosu(bot, 'success', 2));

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
    const az = markaDurumu('Opet', sayim(1000, { 'Kursunsuz 95': 1000, Motorin: 1000 }), SIMDI);
    expect(az.ton).toBe('uyari');
    expect(az.uyarilar[0].metin).toBe('İstasyon az: 1.000 (taban 1.100)');
    expect(markaDurumu('Opet', sayim(1100, { 'Kursunsuz 95': 1100, Motorin: 1100 }), SIMDI).ton).toBe('iyi');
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

describe('genelDurum', () => {
  const temiz = {
    alarmlar: [],
    fiyatKosusu: fiyatKosusuOzeti([kosu('po_bot.py', 'success', 1)], SIMDI),
    markalar: [],
    diger: digerKosular(digerTemiz(), SIMDI),
    sonHaber: saatOnce(2),
  };

  it('temiz gün', () => {
    expect(genelDurum(temiz, SIMDI)).toEqual({ ton: 'iyi', baslik: 'Her şey yolunda', nedenler: [], hata: null });
  });

  it('okunamayan bölüm temiz sayılmaz', () => {
    const g = genelDurum({ ...temiz, okunamayan: ['markalar'] }, SIMDI);
    expect(g.ton).toBe('uyari');
    expect(g.nedenler[0].metin).toBe('Okunamadı: markalar');
  });

  it('haberler okunamadıysa "haber yok" denmez', () => {
    const g = genelDurum({ ...temiz, sonHaber: undefined, okunamayan: ['haber'] }, SIMDI);
    expect(g.nedenler.map((n) => n.metin)).toEqual(['Okunamadı: haberler']);
  });

  it('koşular okunamadı ama önceki veri gösteriliyorsa kurallar o veriyle tartılır', () => {
    const fiyatKosusu = fiyatKosusuOzeti([kosu('po_bot.py', 'success', 14)], SIMDI);
    const g = genelDurum({ ...temiz, fiyatKosusu, okunamayan: ['kosular'], eskiVeri: { kosular: SIMDI - 5 * 60e3 } }, SIMDI);
    expect(g.nedenler.map((n) => n.metin)).toEqual([
      'Okunamadı: koşular (5 dk önce okunan veri)',
      'Son fiyat koşusu 14 saat önce',
    ]);
  });

  it('koşular okunamadıysa koşu yaşı ayrıca suçlanmaz', () => {
    const g = genelDurum({ ...temiz, fiyatKosusu: fiyatKosusuOzeti([], SIMDI), okunamayan: ['kosular'] }, SIMDI);
    expect(g.nedenler.map((n) => n.metin)).toEqual(['Okunamadı: koşular']);
  });

  it('hata ve critical alarm sorundur; uyarı ve info alarmı uyarı', () => {
    const hata = genelDurum({ ...temiz, alarmlar: [{ severity: 'error', status: 'open' }, { severity: 'warning', status: 'open' }] }, SIMDI);
    expect([hata.ton, hata.nedenler[0].metin]).toEqual(['kotu', '2 açık alarm, 1 tanesi hata']);
    const kritik = genelDurum({ ...temiz, alarmlar: [{ severity: 'critical', status: 'open' }] }, SIMDI);
    expect([kritik.ton, kritik.baslik]).toEqual(['kotu', 'Müdahale gerekiyor']);
    for (const severity of ['warning', 'info']) {
      const g = genelDurum({ ...temiz, alarmlar: [{ severity, status: 'open' }] }, SIMDI);
      expect([g.ton, g.nedenler[0].metin]).toEqual(['uyari', '1 açık uyarı']);
    }
  });

  it('sorunlu marka genel karara en kötü uyarısıyla girer', () => {
    const opet = markaDurumu('Opet', sayim(3000, { 'Kursunsuz 95': 1500, Motorin: 3000 }), SIMDI);
    const g = genelDurum({ ...temiz, markalar: [opet] }, SIMDI);
    expect([g.ton, g.nedenler]).toEqual(['uyari', [{ ton: 'uyari', metin: 'Opet: Benzin 1.500/3.000 istasyonda (%50)' }]]);
    const yok = markaDurumu('TotalEnergies', sayim(0, {}), SIMDI);
    expect(genelDurum({ ...temiz, markalar: [opet, yok] }, SIMDI).ton).toBe('kotu');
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
    const yas = (saat) => {
      const ozet = fiyatKosusuOzeti([kosu('po_bot.py', 'success', 1), kosu('tp_bot.py', 'success', saat)], SIMDI);
      return genelDurum({ ...temiz, fiyatKosusu: ozet }, SIMDI).nedenler[0].metin;
    };
    // 48 saatten itibaren gün (zaman.js'teki "N gün önce" ile aynı sınır).
    expect(yas(47.9)).toBe('Türkiye Petrolleri: 47 saattir koşmadı');
    expect(yas(48)).toBe('Türkiye Petrolleri: 2 gündür koşmadı');
  });

  it('tek başarısız bot durumuyla söylenir ve sorundur', () => {
    const fiyatKosusu = fiyatKosusuOzeti([kosu('po_bot.py', 'success', 1), kosu('tp_bot.py', 'failed', 1)], SIMDI);
    const g = genelDurum({ ...temiz, fiyatKosusu }, SIMDI);
    expect([g.ton, g.nedenler]).toEqual(['kotu', [{ ton: 'kotu', metin: 'Türkiye Petrolleri: son koşu başarısız' }]]);
  });

  it('bütün koşu gecikmişken başarısız bot yine sorundur', () => {
    const fiyatKosusu = fiyatKosusuOzeti([kosu('po_bot.py', 'success', 14), kosu('tp_bot.py', 'failed', 14)], SIMDI);
    const g = genelDurum({ ...temiz, fiyatKosusu }, SIMDI);
    expect(g.nedenler).toEqual([
      { ton: 'uyari', metin: 'Son fiyat koşusu 14 saat önce' },
      { ton: 'kotu', metin: 'Türkiye Petrolleri: son koşu başarısız' },
    ]);
  });

  it('kısmi ve başarısız botlar tonlarına göre ayrı satırda', () => {
    const fiyatKosusu = fiyatKosusuOzeti([
      kosu('po_bot.py', 'success', 1),
      kosu('epdk_bot.py', 'degraded', 1, { targets_ok: 157, targets_total: 164 }),
      kosu('tp_bot.py', 'failed', 1),
      kosu('total_bot.py', 'timeout', 1),
    ], SIMDI);
    expect(genelDurum({ ...temiz, fiyatKosusu }, SIMDI).nedenler).toEqual([
      { ton: 'kotu', metin: 'TotalEnergies, Türkiye Petrolleri: son koşu sorunlu' },
      { ton: 'uyari', metin: 'Shell ve Opet (EPDK): son koşu kısmi (157/164 hedef)' },
    ]);
  });

  it('haber ve istasyon koşuları genel karara girer', () => {
    const diger = digerKosular([
      ...digerTemiz().filter((k) => !['news_bot.py', 'shell_station_bot.py', 'tp_station_bot.py'].includes(k.bot_name)),
      kosu('news_bot.py', 'failed', 3),
      kosu('shell_station_bot.py', 'success', 10 * 24),
    ], SIMDI);
    const g = genelDurum({ ...temiz, diger }, SIMDI);
    expect(g.ton).toBe('kotu');
    expect(g.nedenler).toEqual([
      { ton: 'kotu', metin: 'Haberler: son koşu başarısız' },
      { ton: 'uyari', metin: 'Shell istasyonları, TP istasyonları: son koşu kısmi ya da gecikmeli' },
    ]);
    const tekDuran = digerKosular([
      ...digerTemiz().filter((k) => k.bot_name !== 'shell_station_bot.py'),
      kosu('shell_station_bot.py', 'success', 10 * 24),
    ], SIMDI);
    expect(genelDurum({ ...temiz, diger: tekDuran }, SIMDI).nedenler.map((n) => n.metin))
      .toEqual(['Shell istasyonları: 10 gündür koşmadı']);
  });

  it('önceki okumanın verisi gösterilen bölüm ne zamandan olduğuyla söylenir', () => {
    const g = genelDurum({ ...temiz, okunamayan: ['markalar', 'alarmlar'], eskiVeri: { markalar: SIMDI - 12 * 60e3 } }, SIMDI);
    expect(g.nedenler[0].metin).toBe('Okunamadı: markalar (12 dk önce okunan veri), alarmlar');
    const hepsi = genelDurum({
      ...temiz,
      okunamayan: [...BOLUMLER],
      eskiVeri: { kosular: SIMDI - 7 * 60e3, markalar: SIMDI - 7 * 60e3 },
    }, SIMDI);
    expect(hepsi.nedenler[0].metin).toBe('Bağlantı yok; 7 dk önce okunan veriler gösteriliyor');
    // Bölümler farklı okumalardan gelebilir: aralık söylenir, bölüm notları ayrı ayrı yazar.
    const karisik = genelDurum({
      ...temiz,
      okunamayan: [...BOLUMLER],
      eskiVeri: { kosular: SIMDI - 5 * 60e3, markalar: SIMDI - 12 * 60e3 },
    }, SIMDI);
    expect(karisik.nedenler[0].metin).toBe('Bağlantı yok; veriler 5 dk önce ile 12 dk önce arasında okundu');
  });

  it('haber 48 saatten eskiyse uyarı', () => {
    expect(genelDurum({ ...temiz, sonHaber: saatOnce(49) }, SIMDI).nedenler[0].metin).toBe('Son haber 2 gün önce');
    expect(genelDurum({ ...temiz, sonHaber: null }, SIMDI).nedenler[0].metin).toBe('Haber yok');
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
    expect(k.dagilimdaki).toBe(5);
  });
});

describe('durumuHesapla', () => {
  it('markalar okunamadıysa boş veriyle "sorun" hesaplanmaz; ilk hata gösterilir', () => {
    const d = durumuHesapla({
      veri: { kosular: [kosu('po_bot.py', 'success', 1), ...digerTemiz()], alarmlar: [], kullanim: null, haber: { sonHaber: saatOnce(1), gunluk: 3 } },
      hatalar: [{ bolum: 'markalar', mesaj: 'zaman aşımı' }],
    }, SIMDI);
    expect(d.markalar).toEqual([]);
    expect(d.genel.nedenler.map((n) => n.metin)).toEqual(['Okunamadı: markalar']);
    expect(d.genel.hata).toBe('zaman aşımı');
  });

  it('hiçbir bölümün verisi yoksa yalnızca bağlantı durumu', () => {
    const d = durumuHesapla({
      veri: {},
      hatalar: BOLUMLER.map((bolum) => ({ bolum, mesaj: 'Failed to fetch' })),
    }, SIMDI);
    expect(d).toMatchObject({ baglantiYok: true, hata: 'Failed to fetch' });
  });

  it('sağlıklı veride her marka için bir kart', () => {
    const tam = { istasyon: 3000, sonDogrulama: saatOnce(1), yakitlar: { 'Kursunsuz 95': 3000, Motorin: 3000, LPG: 3000 } };
    const d = durumuHesapla({
      veri: {
        kosular: [kosu('po_bot.py', 'success', 1), ...digerTemiz()],
        alarmlar: [],
        markalar: Object.fromEntries(MARKALAR.map((m) => [m, tam])),
        kullanim: { sayim: { simdi: 0, gun: 1, hafta: 2, ay: 3, yeniHafta: 0 }, surumler: [] },
        haber: { sonHaber: saatOnce(1), gunluk: 3 },
        yayin: { olusturma: saatOnce(2), ilSayisi: 81, akis: AKIS },
      },
      hatalar: [],
    }, SIMDI);
    expect(d.markalar.map((m) => m.marka)).toEqual(MARKALAR);
    expect(d.yayin).toMatchObject({ ton: 'iyi', ilSayisi: 81, akis: AKIS });
    expect(d.genel.ton).toBe('iyi');
  });

  it('veritabanı hiç okunamadıysa uygulama verisi okunsa da tek "okunamadı" durumu, nedeniyle', () => {
    const d = durumuHesapla({
      veri: { yayin: { olusturma: saatOnce(1), ilSayisi: 81, akis: AKIS } },
      hatalar: BOLUMLER.filter((b) => b !== 'yayin').map((bolum) => ({ bolum, mesaj: 'Oturumun süresi doldu' })),
    }, SIMDI);
    expect(d).toMatchObject({ baglantiYok: true, hata: 'Oturumun süresi doldu' });
  });

  it('yalnızca uygulama verisi okunamadıysa adıyla söylenir', () => {
    const d = durumuHesapla({
      veri: { kosular: [kosu('po_bot.py', 'success', 1), ...digerTemiz()], haber: { sonHaber: saatOnce(1), gunluk: 3 } },
      hatalar: [{ bolum: 'yayin', mesaj: 'HTTP 503' }],
    }, SIMDI);
    expect(d.baglantiYok).toBe(false);
    expect(d.genel.nedenler.map((n) => n.metin)).toEqual(['Okunamadı: uygulama verisi']);
  });
});

describe('yayinDurumu (uygulama verisi, /veri/v1)', () => {
  const nedeni = (yayin) => genelDurum({
    alarmlar: [], fiyatKosusu: fiyatKosusuOzeti([kosu('po_bot.py', 'success', 1)], SIMDI), markalar: [],
    sonHaber: saatOnce(1), yayin: yayinDurumu(yayin, SIMDI),
  }, SIMDI).nedenler.map((n) => [n.ton, n.metin]);

  it('taze ve akışlıysa sorun yok; okunamadıysa ayrıca söylenmez', () => {
    expect(nedeni({ olusturma: saatOnce(5), ilSayisi: YAYIN_MIN_IL, akis: AKIS })).toEqual([]);
    expect(nedeni(undefined)).toEqual([]);
  });

  it('fiyat koşusunun eşikleriyle eskir', () => {
    expect(nedeni({ olusturma: saatOnce(KOSU_GECIKTI_SAAT + 1), ilSayisi: 81, akis: AKIS }))
      .toEqual([['uyari', `Uygulama verisi ${KOSU_GECIKTI_SAAT + 1} sa önce üretildi`]]);
    expect(nedeni({ olusturma: saatOnce(KOSU_ACIL_SAAT + 1), ilSayisi: 81, akis: AKIS }))
      .toEqual([['kotu', `Uygulama verisi ${KOSU_ACIL_SAAT + 1} sa önce üretildi`]]);
    expect(nedeni({ olusturma: saatOnce(75), ilSayisi: 81, akis: AKIS })).toEqual([['kotu', 'Uygulama verisi 3 gün önce üretildi']]);
    expect(nedeni({ olusturma: null, ilSayisi: 81, akis: AKIS })).toEqual([['kotu', 'Uygulama verisinin üretim zamanı yok']]);
  });

  it('bildirim akışı yoksa, il eksikse ya da hiç yayın yoksa uyarı', () => {
    expect(nedeni({ olusturma: saatOnce(1), ilSayisi: 81, akis: null }))
      .toEqual([['uyari', 'Bildirim akışı yok: bildirim kararı verilemedi']]);
    expect(nedeni({ yok: true })).toEqual([['uyari', 'Uygulama verisi yayında yok']]);
    expect(nedeni({ olusturma: saatOnce(1), ilSayisi: YAYIN_MIN_IL - 1, akis: AKIS }))
      .toEqual([['uyari', `Uygulama verisinde ${YAYIN_MIN_IL - 1} il var (en az ${YAYIN_MIN_IL} olmalı)`]]);
  });
});
