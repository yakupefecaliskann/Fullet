// Uyarıların acil / takip / bilinen ayrımı: hesaptan (durumuHesapla) geçerek
// denenir, ekranın gördüğü sonuç budur.
import { describe, expect, it } from 'vitest';

import { durumuHesapla } from '../src/hesap.js';
import { alarmiCevir, EPDK_KESINTI_ALARMI, EPDK_SERVIS_ALARMI, sonrakiKontrol } from '../src/uyarilar.js';
import {
  BAYAT_SAAT, BOLUMLER, DIGER_BOTLAR, FIYAT_BOTLARI, KOSU_ACIL_SAAT, KOSU_GECIKTI_SAAT, MARKALAR, TAZE_SAAT, YAYIN_MIN_IL,
} from '../src/ozet.js';

const SIMDI = Date.UTC(2026, 11, 28, 18, 0);
const saatOnce = (s) => new Date(SIMDI - s * 36e5).toISOString();
const kosu = (bot, status, saat, ek = {}) => ({ id: `${bot}-${saat}`, bot_name: bot, status, started_at: saatOnce(saat), ...ek });
let sira = 0;
const alarm = (severity, source, title, metadata = {}, ek = {}) => {
  sira += 1;
  return { id: sira, severity, source, title, message: 'ham mesaj', metadata, status: 'open', created_at: saatOnce(1), ...ek };
};
const TAM = { istasyon: 3000, sonDogrulama: saatOnce(1), yakitlar: { 'Kursunsuz 95': 3000, Motorin: 3000, LPG: 3000 } };
const YAYIN = { olusturma: saatOnce(2), ilSayisi: 81, iller: [], zamlar: [], beklentiler: [], akis: [] };
const temizKosular = (haric = []) => [...FIYAT_BOTLARI, ...DIGER_BOTLAR].filter((b) => !haric.includes(b)).map((b) => kosu(b, 'success', 1));

function hesapla(ek = {}, hatalar = []) {
  const veri = {
    kosular: temizKosular(), alarmlar: [], markalar: Object.fromEntries(MARKALAR.map((m) => [m, TAM])),
    haber: { sonHaber: saatOnce(1), gunluk: 3 }, yayin: YAYIN, ...ek,
  };
  return durumuHesapla({ veri, hatalar }, SIMDI);
}
const basliklar = (d) => Object.fromEntries(Object.entries(d.uyarilar).map(([s, l]) => [s, l.map((u) => u.baslik)]));
const bos = { acil: [], takip: [], bilinen: [] };
const alarmla = (a, ek = {}) => basliklar(hesapla({ alarmlar: [a].flat(), ...ek }));

describe('genel karar', () => {
  it('temiz gün yeşil; her marka listede', () => {
    const d = hesapla();
    expect(basliklar(d)).toEqual(bos);
    expect(d.genel).toMatchObject({ ton: 'iyi', baslik: 'Her şey yolunda', alt: 'Açık hata yok.' });
    expect(d.markalar.map((m) => m.marka)).toEqual(MARKALAR);
  });

  it('bilinen konular ekranı sarıya çekmez, takip sarı, acil kırmızı', () => {
    const lpg = alarm('warning', 'sanity_gate_lpg_orani:TotalEnergies', 'TotalEnergies LPG satır oranı tutarsız');
    const haber = alarm('error', 'bot:news_bot.py', 'news_bot.py failed');
    const bekci = alarm('critical', 'bekci', 'Fiyat koşuları durdu');
    expect(hesapla({ alarmlar: [lpg] }).genel.ton).toBe('iyi');
    expect(hesapla({ alarmlar: [lpg, haber] }).genel).toMatchObject({ ton: 'uyari', baslik: 'Acil bir şey yok' });
    expect(hesapla({ alarmlar: [lpg, haber, bekci] }).genel).toMatchObject({ ton: 'kotu', baslik: '1 sorun seni bekliyor' });
  });

  it('kapalı alarm sayılmaz', () => {
    expect(alarmla(alarm('critical', 'bekci', 'Fiyat koşuları durdu', {}, { status: 'resolved', resolved_at: saatOnce(1) }))).toEqual(bos);
  });
});

describe('fiyat botu hataları', () => {
  const ikiAlarm = [
    alarm('error', 'bot:tp_bot.py', 'tp_bot.py failed'),
    alarm('critical', 'bot:tp_bot.py', 'tp_bot.py arka arkaya başarısız'),
  ];
  const kosular = (sonBasari) => [...temizKosular(['tp_bot.py']), kosu('tp_bot.py', 'failed', 1), kosu('tp_bot.py', 'success', sonBasari)];

  it('tek kaçan koşu takip edilir, 12 saati geçince acildir; iki alarm tek satır', () => {
    expect(alarmla(ikiAlarm, { kosular: kosular(KOSU_GECIKTI_SAAT) })).toEqual({ ...bos, takip: ['Türkiye Petrolleri fiyatları son kontrolde gelmedi'] });
    expect(alarmla(ikiAlarm, { kosular: kosular(KOSU_GECIKTI_SAAT + 1) })).toEqual({ ...bos, acil: ['Türkiye Petrolleri fiyatları alınamıyor'] });
  });

  it('hiç başarılı koşu yoksa ya da koşular okunamadıysa acildir', () => {
    expect(alarmla(ikiAlarm, { kosular: [...temizKosular(['tp_bot.py']), kosu('tp_bot.py', 'failed', 1)] }).acil).toHaveLength(1);
    const d = hesapla({ alarmlar: ikiAlarm, kosular: undefined }, [{ bolum: 'kosular', mesaj: 'x' }]);
    expect(basliklar(d).acil).toEqual(['Türkiye Petrolleri fiyatları alınamıyor']);
  });

  it('alarm yoksa panel kendi hesabından söyler', () => {
    expect(basliklar(hesapla({ kosular: kosular(7) })).takip).toEqual(['Türkiye Petrolleri fiyatları son kontrolde gelmedi']);
    const duran = [...temizKosular(['tp_bot.py']), kosu('tp_bot.py', 'success', 30)];
    expect(basliklar(hesapla({ kosular: duran })).acil).toEqual(['Türkiye Petrolleri fiyatları alınamıyor']);
  });

  it('eskiyen marka botuyla birlikte iki kez yazılmaz; gizlenmeye başlayınca acildir', () => {
    const markalar = (saat) => ({ ...Object.fromEntries(MARKALAR.map((m) => [m, TAM])), 'Türkiye Petrolleri': { ...TAM, sonDogrulama: saatOnce(saat) } });
    expect(alarmla(ikiAlarm, { kosular: kosular(20), markalar: markalar(20) }))
      .toEqual({ ...bos, acil: ['Türkiye Petrolleri fiyatları alınamıyor'] });
    expect(basliklar(hesapla({ markalar: markalar(TAZE_SAAT + 1) })).takip).toHaveLength(1);
    expect(basliklar(hesapla({ markalar: markalar(BAYAT_SAAT + 1) })).acil).toEqual(['Türkiye Petrolleri: Fiyat 49 saattir doğrulanmadı']);
  });

  it('listelerde kırmızı yalnız acil olandadır', () => {
    const ton = (sonBasari) => {
      const d = hesapla({ alarmlar: ikiAlarm, kosular: kosular(sonBasari) });
      return [d.fiyatKosusu.ton, d.fiyatKosusu.botlar.find((b) => b.bot === 'tp_bot.py').ton];
    };
    expect(ton(7)).toEqual(['uyari', 'uyari']);
    expect(ton(20)).toEqual(['kotu', 'kotu']);
  });

  it('bütün koşu gecikmişse tek uyarı; bekçi alarmı varsa o anlatır', () => {
    const eski = (saat) => [...FIYAT_BOTLARI.map((b) => kosu(b, 'success', saat)), ...DIGER_BOTLAR.map((b) => kosu(b, 'success', 1))];
    expect(basliklar(hesapla({ kosular: eski(KOSU_GECIKTI_SAAT + 1) }))).toEqual({ ...bos, takip: ['Fiyatlar en son 13 saat önce kontrol edildi'] });
    expect(basliklar(hesapla({ kosular: eski(KOSU_ACIL_SAAT + 1) }))).toEqual({ ...bos, acil: ['Fiyatlar en son 19 saat önce kontrol edildi'] });
    expect(alarmla(alarm('critical', 'bekci', 'Fiyat koşuları durdu'), { kosular: eski(19) })).toEqual({ ...bos, acil: ['Fiyat kontrolleri durdu'] });
  });
});

describe('bilinen konular', () => {
  const opet = (review_by) => alarm('warning', 'bot:opet_station_bot.py', 'opet_station_bot.py kaynağı kapalı (bilinen arıza)', { review_by });
  const kosular = [...temizKosular(['opet_station_bot.py']), kosu('opet_station_bot.py', 'skipped', 30)];

  it('Opet istasyon kaynağı gözden geçirme gününe kadar bilinir, sonra takip edilir', () => {
    expect(alarmla(opet('2027-02-15'), { kosular })).toEqual({ ...bos, bilinen: ['Opet yeni istasyon listesini vermiyor'] });
    expect(alarmla(opet('2026-12-28'), { kosular }).bilinen).toHaveLength(1);
    expect(alarmla(opet('2026-12-27'), { kosular }).takip).toEqual(['Opet yeni istasyon listesini vermiyor']);
    const d = hesapla({ alarmlar: [opet('2027-02-15')], kosular });
    expect(d.diger.find((k) => k.bot === 'opet_station_bot.py').ton).toBe('bilinen');
  });

  it('nedeni bilinmeyen atlanmış koşu gizlenmez', () => {
    expect(basliklar(hesapla({ kosular })).takip).toEqual(['Opet istasyonları: son güncelleme atlandı']);
  });

  it('LPG oranı: LPG gösterilmeyen markada bilinen, gösterilende takip ya da acil', () => {
    const lpg = (severity, marka) => alarm(severity, `sanity_gate_lpg_orani:${marka}`, 'x');
    expect(alarmla(lpg('warning', 'TotalEnergies')).bilinen).toHaveLength(1);
    expect(alarmla(lpg('critical', 'TotalEnergies')).takip).toHaveLength(1);
    expect(alarmla(lpg('warning', 'Petrol Ofisi')).takip).toHaveLength(1);
    expect(alarmla(lpg('critical', 'Petrol Ofisi')).acil).toHaveLength(1);
  });
});

describe('EPDK kesintisi', () => {
  it('servis kapalı, yedek çalışıyor: yapılacak iş yok, ekran yeşil kalır', () => {
    const d = hesapla({ alarmlar: [alarm('warning', 'epdk', EPDK_SERVIS_ALARMI)] });
    expect(basliklar(d)).toEqual({ ...bos, bilinen: ['EPDK’nın servisi kapalı; Opet fiyatları EPDK’nın sitesinden geliyor'] });
    expect(d.genel.ton).toBe('iyi');
  });

  it('iki yol da kapalı: acil; marka adlı eski alarm olduğu gibi', () => {
    expect(alarmla(alarm('error', 'epdk', EPDK_KESINTI_ALARMI)).acil).toEqual(['Opet fiyatları yenilenemiyor: EPDK kapalı']);
    expect(alarmla(alarm('warning', 'epdk', 'Shell: x')).takip).toEqual(['Shell fiyatı EPDK’dan gelmedi']);
  });
});

describe('öbür alarmlar', () => {
  it('çapraz doğrulama acildir, markası ve yakıtıyla yazılır', () => {
    expect(alarmla(alarm('critical', 'sanity_gate:Shell', 'x', { fuel: 'Kursunsuz 95' })).acil).toEqual(['Shell Benzin fiyatı şüpheli geldi']);
    expect(alarmla(alarm('critical', 'sanity_gate:Shell', 'x')).acil).toEqual(['Shell fiyatı şüpheli geldi']);
  });

  it('tanınmayan alarm gizlenmez: hata acil, uyarı takip, ham başlıkla', () => {
    for (const severity of ['error', 'critical']) expect(alarmla(alarm(severity, 'yeni_kaynak', 'Yeni sorun')).acil).toEqual(['Yeni sorun']);
    for (const severity of ['warning', 'info']) expect(alarmla(alarm(severity, 'yeni_kaynak', 'Yeni sorun')).takip).toEqual(['Yeni sorun']);
    expect(alarmla(alarm('error', 'yayin', 'Bilinmeyen yayın hatası')).acil).toEqual(['Bilinmeyen yayın hatası']);
    expect(alarmla(alarm('error', 'bot:yeni_bot.py', 'yeni_bot.py failed')).acil).toEqual(['Yeni verisi alınamadı']);
  });

  it('metadata ve kaynak boş gelse de çökmez', () => {
    expect(alarmla({ id: 9, severity: 'warning', source: null, title: null, metadata: null, status: 'open' }).takip).toEqual(['Adsız uyarı']);
  });

  it('her uyarı ne yapılacağını söyler; ekrana ham dosya adı düşmez', () => {
    const kaynaklar = [
      ['error', 'bot:news_bot.py', 'news_bot.py failed'], ['error', 'bot:shell_station_bot.py', 'shell_station_bot.py failed'],
      ['warning', 'bot:epdk_bot.py', 'epdk_bot.py hedeflerin bir kısmını okuyamadı'], ['error', 'bot:po_bot.py', 'po_bot.py failed'],
      ['critical', 'sanity_gate:Shell', 'x'], ['warning', 'sanity_gate_referans:Shell', 'x'], ['warning', 'sanity_gate_lpg_orani:TotalEnergies', 'x'],
      ['error', 'epdk', 'Shell: x'], ['warning', 'epdk_lpg', 'Shell: x'], ['error', 'yayin', 'Yayın verisi üretilemedi'], ['critical', 'bekci', 'x'],
      ['warning', 'zamanlayici', 'x'], ['error', 'yedek_fiyat', 'x'], ['error', 'backend_health', 'Sağlık kontrolü: bot silence opet_bot.py'],
      ['warning', 'ops_report', 'Opet: x'], ['warning', 'istasyon_listesi', 'Opet: x'], ['warning', 'kullanim_sayaci', 'x'], ['error', 'yeni', 'x'],
    ];
    for (const [severity, source, title] of kaynaklar) {
      const u = alarmiCevir(alarm(severity, source, title), { kosular: [], simdi: SIMDI });
      expect([source, u.adimlar.length > 0, u.etki.length > 10, Boolean(u.anahtar)]).toEqual([source, true, true, true]);
      expect(`${u.baslik} ${u.etki} ${u.adimlar.join(' ')}`).not.toMatch(/_bot|\.py|undefined|null|NaN/);
    }
  });

  it('yeniden deneme saati kaynağa göre', () => {
    // SIMDI 28 Aralık 21:00 TSİ.
    expect([sonrakiKontrol(null, SIMDI), sonrakiKontrol('news_bot.py', SIMDI), sonrakiKontrol('tp_station_bot.py', SIMDI)])
      .toEqual(['saat 00:20’de', 'saat 08:50’de', 'pazar günü 04:40’ta']);
  });

  it('teknik ayrıntı ham kaynağı ve mesajı taşır', () => {
    const [u] = hesapla({ alarmlar: [alarm('error', 'yayin', 'Yayın verisi üretilemedi')] }).uyarilar.acil;
    expect(u.teknik).toBe('yayin: Yayın verisi üretilemedi\nham mesaj');
  });
});

describe('panelin kendi hesapları', () => {
  it('kısmi koşu, kaydı olmayan ve geciken bot takip edilir', () => {
    const kosular = [
      ...temizKosular(['epdk_bot.py', 'shell_station_bot.py', 'tp_station_bot.py']),
      kosu('epdk_bot.py', 'degraded', 1, { targets_ok: 75, targets_total: 82 }),
      kosu('shell_station_bot.py', 'success', 240),
    ];
    const d = hesapla({ kosular });
    expect(basliklar(d)).toEqual({
      ...bos,
      takip: expect.arrayContaining(['Opet (EPDK): fiyatların bir kısmı gelmedi', 'Shell istasyonları: 10 gündür güncellenmedi', 'TP istasyonları: hiç kayıt yok']),
    });
    expect(d.uyarilar.takip).toHaveLength(3);
  });

  it('haber: 48 saatten eskiyse takip; bot zaten sorunluysa ikinci kez yazılmaz', () => {
    const haber = { sonHaber: saatOnce(49), gunluk: 0 };
    expect(basliklar(hesapla({ haber })).takip).toEqual(['2 gündür yeni haber yok']);
    expect(basliklar(hesapla({ haber: { sonHaber: null, gunluk: 0 } })).takip).toEqual(['Hiç haber yok']);
    expect(basliklar(hesapla({ haber, kosular: [...temizKosular(['news_bot.py']), kosu('news_bot.py', 'failed', 3)] })).takip)
      .toEqual(['Haberler alınamadı']);
  });

  it('istasyonu kalmayan marka acil, eksik kapsam takip; ops_report söylediyse yinelenmez', () => {
    const markalar = (marka, sayim) => ({ ...Object.fromEntries(MARKALAR.map((m) => [m, TAM])), [marka]: sayim });
    expect(basliklar(hesapla({ markalar: markalar('Aytemiz', { ...TAM, istasyon: 0, yakitlar: {} }) })).acil)
      .toEqual(['Aytemiz: Kullanıcının gördüğü istasyon yok']);
    const eksik = markalar('Opet', { ...TAM, yakitlar: { 'Kursunsuz 95': 1500, Motorin: 3000 } });
    expect(basliklar(hesapla({ markalar: eksik })).takip).toEqual(['Opet: Benzin 1.500/3.000 istasyonda (%50)']);
    expect(alarmla(alarm('warning', 'ops_report', 'Opet: Kursunsuz 95 çoğu istasyonda gösterilmiyor'), { markalar: eksik }).takip)
      .toEqual(['Opet: Benzin çoğu istasyonda gösterilmiyor']);
  });

  it('uygulama verisi: eskiyince takip, 18 saatte ya da yayında yoksa acil', () => {
    const yayin = (ek) => basliklar(hesapla({ yayin: { ...YAYIN, ...ek } }));
    expect(yayin({ olusturma: saatOnce(KOSU_GECIKTI_SAAT + 1) }).takip).toEqual(['Uygulamanın fiyat dosyası 13 sa önce yenilendi']);
    expect(yayin({ olusturma: saatOnce(KOSU_ACIL_SAAT + 1) }).acil).toEqual(['Uygulamanın fiyat dosyası 19 sa önce yenilendi']);
    expect(yayin({ olusturma: null }).acil).toEqual(['Uygulamanın fiyat dosyasında tarih yok']);
    expect(yayin({ ilSayisi: YAYIN_MIN_IL - 1 }).takip).toEqual([`Uygulamanın fiyat dosyasında yalnız ${YAYIN_MIN_IL - 1} il var`]);
    expect(yayin({ akis: null }).takip).toEqual(['Bildirim kontrolü yapılamadı']);
    expect(basliklar(hesapla({ yayin: { yok: true } })).acil).toEqual(['Uygulamanın fiyat dosyası yayında yok']);
    expect(alarmla(alarm('warning', 'yayin', 'Bildirim kararı verilemedi'), { yayin: { ...YAYIN, akis: null } }).takip).toHaveLength(1);
  });
});

describe('okunamayan bölümler', () => {
  const hata = (bolum, ek = {}) => ({ bolum, mesaj: 'zaman aşımı', ...ek });

  it('temiz sayılmaz ve boş veriyle suçlanmaz', () => {
    for (const bolum of BOLUMLER) {
      const d = hesapla({ [bolum]: undefined }, [hata(bolum)]);
      expect([bolum, basliklar(d)]).toEqual([bolum, { ...bos, takip: ['Bazı bilgiler okunamadı'] }]);
      expect(d.uyarilar.takip[0].teknik).toBe('zaman aşımı');
    }
  });

  it('önceki verisi gösterilen bölüm ne zamandan olduğuyla söylenir ve kuralları işler', () => {
    const kosular = [...FIYAT_BOTLARI.map((b) => kosu(b, 'success', 14)), ...DIGER_BOTLAR.map((b) => kosu(b, 'success', 1))];
    const d = hesapla({ kosular }, [hata('kosular', { eski: SIMDI - 5 * 60e3 })]);
    expect(basliklar(d).takip).toEqual(expect.arrayContaining(['Bazı bilgiler okunamadı', 'Fiyatlar en son 14 saat önce kontrol edildi']));
    expect(d.uyarilar.takip.find((u) => u.id === 'okunamadi').etki).toContain('koşular (5 dk önce okunan veri gösteriliyor)');
  });

  it('veritabanından hiçbir şey gelmediyse uygulama verisi okunsa da yalnız bağlantı durumu', () => {
    const d = durumuHesapla({ veri: { yayin: YAYIN }, hatalar: BOLUMLER.filter((b) => b !== 'yayin').map((b) => hata(b)) }, SIMDI);
    expect(d).toMatchObject({ baglantiYok: true, hata: 'zaman aşımı' });
  });
});
