import { afterEach, describe, expect, it, vi } from 'vitest';

import { durumuHesapla } from '../src/hesap.js';
import {
  acikAnahtarlar, bildirimMetni, isaretDurumu, isaretiKaldir, isaretle, isaretleriOku, isaretleriYaz, kapananlariIsle, onarilanlar,
} from '../src/takip.js';

const SIMDI = Date.UTC(2026, 11, 28, 18, 0);
const SAAT = 36e5;
const iso = (ms) => new Date(ms).toISOString();
const uyari = (ek = {}) => ({
  anahtar: 'bot:tp_bot.py', bot: 'tp_bot.py', baslik: 'TP gelmiyor', etki: 'Eski fiyat', acilis: iso(SIMDI - 5 * SAAT), teknik: 'ham', ...ek,
});
const kosu = (bot, an, status = 'failed') => ({ bot_name: bot, started_at: iso(an), status });

describe('işaretler', () => {
  it('bildirildi → hallettim → kontrol bekler; işaret kaldırılabilir', () => {
    expect(isaretDurumu(uyari(), {}, [], SIMDI)).toBeNull();
    const bildirildi = isaretle({}, uyari(), 'bildirildi', SIMDI);
    expect(isaretDurumu(uyari(), bildirildi, [], SIMDI).tur).toBe('bildirildi');
    const halledildi = isaretle(bildirildi, uyari(), 'halledildi', SIMDI);
    expect(isaretDurumu(uyari(), halledildi, [], SIMDI).tur).toBe('bekliyor');
    expect(halledildi['bot:tp_bot.py'].bildirildi).toBe(SIMDI);
    expect(isaretiKaldir(halledildi, uyari())).toEqual({});
  });

  it('sonuç yalnız işaretten sonra başlayan ve bitecek kadar zaman geçen kontrolden okunur', () => {
    const isaretler = isaretle({}, uyari(), 'halledildi', SIMDI);
    const tur = (kosular, sonra) => isaretDurumu(uyari(), isaretler, kosular, SIMDI + sonra).tur;
    expect(tur([kosu('tp_bot.py', SIMDI - SAAT)], 3 * SAAT)).toBe('bekliyor');
    expect(tur([kosu('po_bot.py', SIMDI + SAAT)], 3 * SAAT)).toBe('bekliyor');
    expect(tur([kosu('tp_bot.py', SIMDI + SAAT)], 1.2 * SAAT)).toBe('kontrolde');
    expect(tur([kosu('tp_bot.py', SIMDI + SAAT)], 2 * SAAT)).toBe('suruyor');
    // Botu olmayan uyarı (yayın, kapsam) fiyat koşusuyla sınanır.
    const yayin = uyari({ bot: null, anahtar: 'yayin:veri' });
    const i = isaretle({}, yayin, 'halledildi', SIMDI);
    expect(isaretDurumu(yayin, i, [kosu('news_bot.py', SIMDI + SAAT)], SIMDI + 3 * SAAT).tur).toBe('bekliyor');
    expect(isaretDurumu(yayin, i, [kosu('po_bot.py', SIMDI + SAAT)], SIMDI + 3 * SAAT).tur).toBe('suruyor');
  });

  it('yeniden bildirmek "henüz düzelmemiş"i siler', () => {
    const i = isaretle(isaretle({}, uyari(), 'halledildi', SIMDI), uyari(), 'bildirildi', SIMDI + 3 * SAAT);
    expect(isaretDurumu(uyari(), i, [kosu('tp_bot.py', SIMDI + SAAT)], SIMDI + 4 * SAAT).tur).toBe('bildirildi');
  });

  it('sorun kapanıp yeniden açılırsa eski işaret geçmez', () => {
    const i = isaretle({}, uyari(), 'halledildi', SIMDI);
    expect(isaretDurumu(uyari({ acilis: iso(SIMDI + SAAT) }), i, [], SIMDI + 2 * SAAT)).toBeNull();
    const kapandi = kapananlariIsle(i, new Set(), SIMDI + SAAT);
    expect(isaretDurumu(uyari({ acilis: null }), kapandi, [], SIMDI + 2 * SAAT)).toBeNull();
  });
});

describe('"hallettim" uyarıyı kapatmaz', () => {
  it('bilinenlere geçen uyarı açık kalır, onarıldı sayılmaz', () => {
    const isaretler = isaretle({}, uyari(), 'halledildi', SIMDI);
    const acik = acikAnahtarlar({ acil: [], takip: [], bilinen: [uyari()] });
    expect(kapananlariIsle(isaretler, acik, SIMDI + SAAT)).toBe(isaretler);
    expect(onarilanlar([], isaretler, acik, SIMDI + SAAT)).toEqual([]);
    expect(acikAnahtarlar(undefined).size).toBe(0);
  });

  it('işaret konsa da uyarı ve genel karar değişmez', () => {
    const alarm = { id: 1, severity: 'critical', source: 'bekci', title: 'Fiyat koşuları durdu', status: 'open', created_at: iso(SIMDI - SAAT) };
    const hesapla = () => durumuHesapla({ veri: { alarmlar: [alarm], kosular: [] }, hatalar: [] }, SIMDI);
    const [u] = hesapla().uyarilar.acil;
    const isaretler = isaretle({}, u, 'halledildi', SIMDI);
    expect(hesapla().genel.ton).toBe('kotu');
    expect(kapananlariIsle(isaretler, new Set([u.anahtar]), SIMDI)).toBe(isaretler);
    expect(onarilanlar([], isaretler, new Set([u.anahtar]), SIMDI)).toEqual([]);
  });
});

describe('onarılanlar', () => {
  const kapanan = (anahtar, acilis, kapanis, ek = {}) => ({ anahtar, baslik: anahtar, acilis: iso(acilis), kapanis: iso(kapanis), ...ek });

  it('en yeni başta, aynı sorundan sonuncusu; yeniden açılan listede yok', () => {
    const liste = onarilanlar([
      kapanan('a', SIMDI - 50 * SAAT, SIMDI - 40 * SAAT), kapanan('a', SIMDI - 30 * SAAT, SIMDI - 20 * SAAT),
      kapanan('b', SIMDI - 9 * SAAT, SIMDI - 3 * SAAT, { kapaliBaslik: 'b gelmemişti' }), kapanan('c', SIMDI - 9 * SAAT, SIMDI - SAAT),
    ], {}, new Set(['c']), SIMDI);
    expect(liste.map((o) => [o.baslik, o.kapanis])).toEqual([['b gelmemişti', SIMDI - 3 * SAAT], ['a', SIMDI - 20 * SAAT]]);
  });

  it('"hallettim" denen sorun sonradan kapandıysa doğrulanmış sayılır, önceden kapandıysa sayılmaz', () => {
    const i = isaretle({}, uyari(), 'halledildi', SIMDI);
    const isaretli = (kapanis) => onarilanlar([kapanan('bot:tp_bot.py', SIMDI - 5 * SAAT, kapanis)], i, new Set(), SIMDI + 2 * SAAT)[0].isaretli;
    expect([isaretli(SIMDI + SAAT), isaretli(SIMDI - SAAT)]).toEqual([true, false]);
  });

  it('alarm kaydı olmayan sorun işaretinden listelenir ve 7 gün sonra düşer', () => {
    const i = kapananlariIsle(isaretle({}, uyari(), 'halledildi', SIMDI), new Set(), SIMDI + SAAT);
    expect(onarilanlar([], i, new Set(), SIMDI + 2 * SAAT)).toEqual([
      { anahtar: 'bot:tp_bot.py', baslik: 'TP gelmiyor', acilis: null, kapanis: SIMDI + SAAT, isaretli: true },
    ]);
    const sonra = SIMDI + 8 * 24 * SAAT;
    expect(onarilanlar([], i, new Set(), sonra)).toEqual([]);
    expect(kapananlariIsle(i, new Set(), sonra)).toEqual({});
  });
});

describe('depo ve bildirim metni', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('bozuk ya da kapalı depo çökertmez', () => {
    const depo = (deger) => vi.stubGlobal('window', { localStorage: { getItem: () => deger, setItem: () => { throw new Error('dolu'); } } });
    for (const deger of [null, '{bozuk', '[1]', '"x"']) {
      depo(deger);
      expect(isaretleriOku()).toEqual({});
    }
    expect(() => isaretleriYaz({})).not.toThrow();
    depo('{"a":{"bildirildi":1}}');
    expect(isaretleriOku()).toEqual({ a: { bildirildi: 1 } });
  });

  it('metin tek başına iş isteğidir', () => {
    const metin = bildirimMetni(uyari(), SIMDI);
    expect(metin).toContain('düzelt ve gerçekten düzeldiğini doğrula');
    expect(metin).toContain('Uyarı: TP gelmiyor');
    expect(metin).toContain('Teknik ayrıntı:\nham');
  });
});
