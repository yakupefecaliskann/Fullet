import {
  afterEach, beforeEach, describe, expect, it, vi,
} from 'vitest';

import {
  BILDIRIM_KOSUSU, BOLUMLER, DIGER_BOTLAR, FIYAT_BOTLARI, GECMIS_KOSU_SAYISI, GOSTERILEN_GONDERIM_SAYISI, MARKALAR,
} from '../src/ozet.js';
import {
  CEVRIMDISI, SATIR_TAVANI, adminMi, birlestir, durumuYukle, okumaHatasiMetni, yayinOku, yetkiBosluguYakala,
} from '../src/veri.js';

const SIMDI = Date.UTC(2026, 11, 21, 22, 0);

// Pages'teki yayın dosyalarının sahtesi (/veri/v1). Değer sayıysa o HTTP
// durumu döner; listede olmayan dosya 404'tür. Hiçbir test gerçek ağa gitmez.
function sahteGetir(dosyalar) {
  return vi.fn(async (url) => {
    const ad = String(url).split('/veri/v1/')[1];
    const icerik = dosyalar[ad];
    if (icerik === undefined) return { ok: false, status: 404 };
    if (typeof icerik === 'number') return { ok: false, status: icerik };
    return { ok: true, status: 200, json: async () => icerik };
  });
}
const OLUSTURMA = new Date(SIMDI - 2 * 36e5).toISOString();
const YAYIN = {
  'ozet.json': { surum: 1, olusturma: OLUSTURMA, iller: { ANKARA: { ad: 'Ankara', dosya: 'il/ankara.json' }, IZMIR: {} },
    zam_akisi: [{ yakit: 'Motorin' }], beklentiler: [{ yakit: 'LPG' }] },
  'bildirimler.json': { surum: 1, guncelleme: OLUSTURMA, bildirimler: [
    { kimlik: 'a', gonderim: 'planlandi' }, { kimlik: 'd', gonderim: 'planlandi' }, { kimlik: 'b', gonderim: 'kuru' }, { kimlik: 'c', gonderim: 'ilk_kurulum' },
  ] },
};

beforeEach(() => vi.stubGlobal('fetch', sahteGetir(YAYIN)));
afterEach(() => vi.unstubAllGlobals());

// yayinOku'nun yukarıdaki dosyalardan çıkardığı; ad ya da dosyası olmayan il listeye girmez.
const OKUNAN_YAYIN = {
  olusturma: OLUSTURMA,
  ilSayisi: 2,
  iller: [{ ad: 'Ankara', dosya: 'il/ankara.json' }],
  zamlar: [{ yakit: 'Motorin' }],
  beklentiler: [{ yakit: 'LPG' }],
  akis: YAYIN['bildirimler.json'].bildirimler,
};

// supabase-js'in zincirleme sorgu kurucusunun sahtesi. Her sorgu `await`
// edildiğinde `yanit(tablo, cagrilar)` çağrılır ve { data, error, count } döner.
function sahteIstemci(yanit) {
  const cagrilar = [];
  const kurucu = (tablo) => {
    const zincir = [];
    const nesne = {
      then(coz, red) {
        cagrilar.push({ tablo, zincir });
        return Promise.resolve().then(() => yanit(tablo, zincir)).then(coz, red);
      },
    };
    for (const ad of ['select', 'eq', 'in', 'not', 'order', 'limit', 'gte', 'or', 'filter', 'abortSignal']) {
      nesne[ad] = (...argumanlar) => {
        zincir.push([ad, ...argumanlar]);
        return nesne;
      };
    }
    return nesne;
  };
  return {
    cagrilar,
    from: kurucu,
    rpc: (ad) => kurucu(`rpc:${ad}`),
  };
}

const sec = (zincir, ad) => zincir.find(([a]) => a === ad);

function saglikliYanit(tablo, zincir) {
  if (tablo === 'bot_runs') {
    const bot = sec(zincir, 'eq')[2];
    return { data: [{ id: bot, bot_name: bot, status: 'success', started_at: new Date(SIMDI - 36e5).toISOString() }], error: null };
  }
  if (tablo === 'system_alerts') return { data: [], error: null };
  if (tablo === 'haberler') {
    return sec(zincir, 'select')[2]?.head
      ? { count: 5, error: null }
      : { data: [{ tarih: new Date(SIMDI).toISOString() }], error: null };
  }
  if (tablo === 'app_heartbeats') {
    return sec(zincir, 'select')[2]?.head ? { count: 3, error: null } : { data: [{ app_version: '1.0.7' }], error: null };
  }
  if (tablo === 'kullanim_gunluk') return { data: [{ gun: '2026-12-21', etkin: 4 }], error: null };
  if (tablo === 'istasyonlar') return { count: 100, error: null };
  if (tablo === 'fiyatlar') {
    return sec(zincir, 'select')[2]?.head
      ? { count: 90, error: null }
      : { data: [{ son_dogrulama: new Date(SIMDI).toISOString() }], error: null };
  }
  throw new Error(`beklenmeyen tablo ${tablo}`);
}

describe('durumuYukle', () => {
  it('her bölüm dolu; her bot ayrı sorgu; her sorgu zaman aşımına bağlı', async () => {
    const istemci = sahteIstemci(saglikliYanit);
    const sonuc = await durumuYukle(istemci, SIMDI);
    expect(sonuc.hatalar).toEqual([]);
    expect(Object.keys(sonuc.veri).sort()).toEqual([...BOLUMLER].sort());
    expect(sonuc.veri.kosular).toHaveLength(FIYAT_BOTLARI.length + DIGER_BOTLAR.length + 1);
    expect(Object.keys(sonuc.veri.markalar)).toEqual(MARKALAR);
    expect(sonuc.veri.markalar.Opet).toMatchObject({ istasyon: 100, yakitlar: { Motorin: 90 } });
    expect(sonuc.veri.kullanim.kesildi).toBe(false);
    expect(sonuc.veri.yayin).toEqual(OKUNAN_YAYIN);
    expect(globalThis.fetch.mock.calls.every(([, secenek]) => secenek.signal instanceof AbortSignal)).toBe(true);
    expect(istemci.cagrilar.every(({ zincir }) => sec(zincir, 'abortSignal'))).toBe(true);
    // Fiyat botlarında son 8 koşu, diğerlerinde yalnızca sonuncusu.
    const limitler = Object.fromEntries(istemci.cagrilar.filter((c) => c.tablo === 'bot_runs')
      .map(({ zincir }) => [sec(zincir, 'eq')[2], sec(zincir, 'limit')[1]]));
    expect(limitler).toEqual(Object.fromEntries([
      ...FIYAT_BOTLARI.map((bot) => [bot, GECMIS_KOSU_SAYISI]),
      ...DIGER_BOTLAR.map((bot) => [bot, 1]),
      [BILDIRIM_KOSUSU, GOSTERILEN_GONDERIM_SAYISI],
    ]));
  });

  it('bir bölümün hatası yalnızca o bölümü okunamadı yapar', async () => {
    const istemci = sahteIstemci((tablo, zincir) => (tablo === 'system_alerts'
      ? { data: null, error: new Error('permission denied') }
      : saglikliYanit(tablo, zincir)));
    const sonuc = await durumuYukle(istemci, SIMDI);
    expect(sonuc.hatalar).toEqual([{ bolum: 'alarmlar', mesaj: 'Veritabanı bu okumaya izin vermedi.' }]);
    expect(sonuc.veri.alarmlar).toBeUndefined();
    expect(sonuc.veri.kosular.length).toBeGreaterThan(0);
    expect(sonuc.veri.markalar).toBeDefined();
  });

  it('sayım hatası da yutulmaz (head sorgusu)', async () => {
    const istemci = sahteIstemci((tablo, zincir) => (tablo === 'istasyonlar'
      ? { count: null, error: new Error('timeout') }
      : saglikliYanit(tablo, zincir)));
    const sonuc = await durumuYukle(istemci, SIMDI);
    expect(sonuc.hatalar.map((h) => h.bolum)).toEqual(['markalar', 'istasyonlar']);
  });

  it('doğrulama izi yoksa son_guncelleme kullanılır (ops_report gibi)', async () => {
    const guncelleme = new Date(SIMDI - 5 * 36e5).toISOString();
    const istemci = sahteIstemci((tablo, zincir) => {
      if (tablo === 'fiyatlar' && !sec(zincir, 'select')[2]?.head) {
        return sec(zincir, 'order')[1] === 'son_dogrulama'
          ? { data: [], error: null }
          : { data: [{ son_guncelleme: guncelleme }], error: null };
      }
      return saglikliYanit(tablo, zincir);
    });
    const sonuc = await durumuYukle(istemci, SIMDI);
    expect(sonuc.veri.markalar.Opet.sonDogrulama).toBe(guncelleme);
  });

  it('sürüm satırları tavana takılırsa kesildi işaretlenir', async () => {
    const istemci = sahteIstemci((tablo, zincir) => (tablo === 'app_heartbeats' && !sec(zincir, 'select')[2]?.head
      ? { data: Array.from({ length: SATIR_TAVANI }, () => ({ app_version: '1.0.7' })), error: null }
      : saglikliYanit(tablo, zincir)));
    const sonuc = await durumuYukle(istemci, SIMDI);
    expect(sonuc.veri.kullanim.kesildi).toBe(true);
  });

  it('günlük tablo henüz kurulmadıysa kullanım okunur, başka hatası yutulmaz', async () => {
    const gunluk = (error) => durumuYukle(sahteIstemci((tablo, zincir) => (tablo === 'kullanim_gunluk'
      ? { data: null, error }
      : saglikliYanit(tablo, zincir))), SIMDI);
    const yok = await gunluk(Object.assign(new Error('Could not find the table'), { code: 'PGRST205' }));
    expect([yok.hatalar, yok.veri.kullanim.gunluk]).toEqual([[], null]);
    const bozuk = await gunluk(Object.assign(new Error('permission denied'), { code: '42501' }));
    expect(bozuk.hatalar.map((h) => h.bolum)).toEqual(['kullanim']);
  });
});

describe('yayinOku (uygulama verisi)', () => {
  const KOK = new URL('https://ornek.test/Fullet/');

  it('sitenin kökünden okur, tarayıcı önbelleğini atlar, zaman aşımına bağlı', async () => {
    const getir = sahteGetir(YAYIN);
    const sinyal = AbortSignal.timeout(1000);
    expect(await yayinOku(getir, KOK, sinyal))
      .toEqual(OKUNAN_YAYIN);
    expect(getir.mock.calls.map(([url]) => String(url)).sort()).toEqual([
      'https://ornek.test/Fullet/veri/v1/bildirimler.json',
      'https://ornek.test/Fullet/veri/v1/ozet.json',
    ]);
    expect(getir.mock.calls.every(([, secenek]) => secenek.signal === sinyal && secenek.cache === 'no-store')).toBe(true);
  });

  it('özet yoksa yayında yok; akış yoksa akış null', async () => {
    expect(await yayinOku(sahteGetir({}), KOK)).toEqual({ yok: true });
    expect(await yayinOku(sahteGetir({ 'ozet.json': YAYIN['ozet.json'] }), KOK))
      .toEqual({ ...OKUNAN_YAYIN, akis: null });
  });

  it('404 dışındaki her yanıt okuma hatasıdır', async () => {
    await expect(yayinOku(sahteGetir({ ...YAYIN, 'ozet.json': 503 }), KOK)).rejects.toThrow('ozet.json: HTTP 503');
    await expect(yayinOku(sahteGetir({ ...YAYIN, 'bildirimler.json': 500 }), KOK)).rejects.toThrow('bildirimler.json: HTTP 500');
  });

  it('JSON olmayan yanıt anlaşılır hata, başka hata olduğu gibi', async () => {
    const yanitla = (json) => vi.fn(async () => ({ ok: true, status: 200, json }));
    const html = yanitla(async () => JSON.parse('<!doctype html>'));
    await expect(yayinOku(html, KOK)).rejects.toThrow('ozet.json: yanıt JSON değil');
    const kesildi = yanitla(async () => { throw new DOMException('signal timed out', 'TimeoutError'); });
    await expect(yayinOku(kesildi, KOK)).rejects.toThrow('signal timed out');
  });

  it('okunamazsa yalnızca uygulama verisi bölümü okunamadı olur', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('Failed to fetch'); }));
    const sonuc = await durumuYukle(sahteIstemci(saglikliYanit), SIMDI);
    expect(sonuc.hatalar).toEqual([{ bolum: 'yayin', mesaj: 'Bağlantı kurulamadı.' }]);
    expect(sonuc.veri.kosular.length).toBeGreaterThan(0);
  });
});

describe('çevrimdışı', () => {
  it('cihaz çevrimdışıysa hiç istek atılmaz, her bölüm okunamadı', async () => {
    vi.stubGlobal('navigator', { onLine: false });
    const istemci = sahteIstemci(saglikliYanit);
    const sonuc = await durumuYukle(istemci, SIMDI);
    expect(istemci.cagrilar).toEqual([]);
    expect(globalThis.fetch).not.toHaveBeenCalled();
    expect(sonuc).toEqual({ veri: {}, hatalar: BOLUMLER.map((bolum) => ({ bolum, mesaj: CEVRIMDISI })), okunma: SIMDI });
  });

  it('çevrimiçiyse okur', async () => {
    vi.stubGlobal('navigator', { onLine: true });
    const sonuc = await durumuYukle(sahteIstemci(saglikliYanit), SIMDI);
    expect(sonuc.hatalar).toEqual([]);
  });
});

describe('okumaHatasiMetni', () => {
  it('bilinen hatalar Türkçe, bilinmeyen olduğu gibi', () => {
    expect(okumaHatasiMetni('canceling statement due to statement timeout')).toBe('Veritabanı sorgusu zaman aşımına uğradı.');
    expect(okumaHatasiMetni('signal timed out')).toBe('Okuma 20 sn içinde bitmedi.');
    expect(okumaHatasiMetni('The operation was aborted due to timeout')).toBe('Okuma 20 sn içinde bitmedi.');
    expect(okumaHatasiMetni('upstream request timeout')).toBe('upstream request timeout');
    expect(okumaHatasiMetni('TypeError: Failed to fetch')).toBe('Bağlantı kurulamadı.');
    expect(okumaHatasiMetni('NetworkError when attempting to fetch resource.')).toBe('Bağlantı kurulamadı.');
    expect(okumaHatasiMetni('JWT expired')).toBe('Oturumun süresi doldu; yeniden giriş yap.');
    expect(okumaHatasiMetni('permission denied for table bot_runs')).toBe('Veritabanı bu okumaya izin vermedi.');
    expect(okumaHatasiMetni('relation does not exist')).toBe('relation does not exist');
  });
});

describe('yetkiBosluguYakala', () => {
  it('hiç koşu kaydı yoksa yöneticiye açık bölümler okunamadı sayılır', () => {
    const { veri, hatalar } = yetkiBosluguYakala(
      { kosular: [], alarmlar: [], istasyonlar: [], kullanim: { sayim: {} }, markalar: {}, haber: {} },
      [],
    );
    expect(Object.keys(veri).sort()).toEqual(['haber', 'markalar']);
    expect(hatalar.map((h) => h.bolum)).toEqual(['kosular', 'alarmlar', 'istasyonlar', 'kullanim']);
  });

  it('koşu kaydı varsa ya da koşular zaten okunamadıysa dokunmaz', () => {
    const dolu = { kosular: [{ id: 1 }], alarmlar: [] };
    expect(yetkiBosluguYakala(dolu, [])).toEqual({ veri: dolu, hatalar: [] });
    const hata = [{ bolum: 'kosular', mesaj: 'x' }];
    expect(yetkiBosluguYakala({ alarmlar: [] }, hata)).toEqual({ veri: { alarmlar: [] }, hatalar: hata });
  });
});

describe('birlestir', () => {
  const ilk = birlestir(null, { veri: { kosular: [1], alarmlar: [2] }, hatalar: [], okunma: 100 });

  it('ilk okuma olduğu gibi; her bölümün okunma anı tutulur', () => {
    expect(ilk).toEqual({ veri: { kosular: [1], alarmlar: [2] }, hatalar: [], okunmalar: { kosular: 100, alarmlar: 100 }, okunma: 100 });
  });

  it('okunamayan bölümün önceki verisi okunduğu anla korunur', () => {
    const sonraki = birlestir(ilk, {
      veri: { kosular: [3] }, hatalar: [{ bolum: 'alarmlar', mesaj: 'x' }, { bolum: 'markalar', mesaj: 'y' }], okunma: 200,
    });
    expect(sonraki.veri).toEqual({ kosular: [3], alarmlar: [2] });
    expect(sonraki.hatalar).toEqual([{ bolum: 'alarmlar', mesaj: 'x', eski: 100 }, { bolum: 'markalar', mesaj: 'y' }]);
    expect(sonraki.okunmalar).toEqual({ kosular: 200, alarmlar: 100 });
    expect(sonraki.okunma).toBe(200);
  });

  it('hiçbir şey okunamadıysa okunma anı ilerlemez', () => {
    const hatalar = BOLUMLER.map((bolum) => ({ bolum, mesaj: 'Failed to fetch' }));
    const sonraki = birlestir(ilk, { veri: {}, hatalar, okunma: 300 });
    expect(sonraki.okunma).toBe(100);
    expect(sonraki.veri).toEqual(ilk.veri);
    expect(birlestir(null, { veri: {}, hatalar, okunma: 300 }).okunma).toBeNull();
  });
});

describe('adminMi', () => {
  it('veritabanındaki is_fullet_admin sonucunu verir, hatayı yutmaz', async () => {
    expect(await adminMi(sahteIstemci(() => ({ data: true, error: null })))).toBe(true);
    expect(await adminMi(sahteIstemci(() => ({ data: false, error: null })))).toBe(false);
    await expect(adminMi(sahteIstemci(() => ({ data: null, error: new Error('JWT expired') })))).rejects.toThrow('JWT expired');
  });

  it('asılı kalamaz: zaman aşımına bağlı', async () => {
    const istemci = sahteIstemci(() => ({ data: true, error: null }));
    await adminMi(istemci);
    const [{ tablo, zincir }] = istemci.cagrilar;
    expect(tablo).toBe('rpc:is_fullet_admin');
    expect(sec(zincir, 'abortSignal')[1]).toBeInstanceOf(AbortSignal);
  });
});
