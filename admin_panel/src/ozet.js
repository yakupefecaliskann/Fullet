// Durum ekranının kuralları ve saf hesapları. Kurallar scraper/ops_report.py ile
// AYNI olmalı; biri değişince öbürü de değişir (ikisi aynı canlı veriye bakar ve
// biri "temiz" derken öbürü uyarı verirse ikisine de güvenilmez).
import { saatOnce } from './zaman.js';

export const MARKALAR = ['Petrol Ofisi', 'Opet', 'Shell', 'TotalEnergies', 'Aytemiz', 'Türkiye Petrolleri'];

// ops_report.LOCATION_ONLY_BRANDS: resmi fiyat kaynağı olmayan, yalnızca konum
// olarak gösterilen markalar. Fiyat ve tazelik kuralları bunlara uygulanmaz.
export const KONUM_MARKALARI = new Set(['Shell']);

export const YAKITLAR = ['Kursunsuz 95', 'Motorin', 'LPG'];
export const YAKIT_ADLARI = { 'Kursunsuz 95': 'Benzin', Motorin: 'Motorin', LPG: 'LPG' };

// ops_report.EXPECTED_FUELS: kaynağın gerçekten verdiği yakıtlar. Diğerlerinin
// yokluğu arıza değildir.
export const BEKLENEN_YAKITLAR = {
  'Petrol Ofisi': ['Kursunsuz 95', 'Motorin', 'LPG'],
  Opet: ['Kursunsuz 95', 'Motorin'],
  TotalEnergies: ['Kursunsuz 95', 'Motorin'],
  Aytemiz: ['Kursunsuz 95', 'Motorin'],
  'Türkiye Petrolleri': ['Kursunsuz 95', 'Motorin'],
};

// ops_report.MIN_ACTIVE_STATIONS (20 Aralık 2026 canlı sayılarının ~%85'i).
export const MIN_AKTIF_ISTASYON = {
  Shell: 1100,
  TotalEnergies: 700,
  'Türkiye Petrolleri': 180,
  Opet: 1100,
  'Petrol Ofisi': 2200,
  Aytemiz: 780,
};

// ops_report.MIN_FUEL_COVERAGE.
export const MIN_YAKIT_KAPSAMI = 0.9;
// scraper/freshness.py: FRESH_MAX_HOURS'tan sonra uygulama fiyatı "bayat"
// etiketiyle gösterir; STALE_MAX_HOURS'tan sonra ops_report uyarır.
export const TAZE_SAAT = 18;
export const BAYAT_SAAT = 48;

// Fiyat koşusu UTC 03:20, 09:20, 15:20, 21:20 (otopilot.yml). GitHub zamanlaması
// saatlerce gecikebiliyor (20 Aralık 2026: 5 sa 23 dk) ve kimi koşuyu atlıyor.
// 8 saat = bir koşu kaçtı; 18 saat = fiyatlar uygulamada bayatlamaya başladı.
export const FIYAT_KOSU_SAATLERI_UTC = [3, 9, 15, 21];
export const FIYAT_KOSU_DAKIKASI = 20;
export const KOSU_GECIKTI_SAAT = 8;
export const KOSU_ACIL_SAAT = TAZE_SAAT;
export const HABER_BAYAT_SAAT = 48;

// run_all_bots.PRICE_BOTS (+ B9'un epdk_bot'u; main'e girene kadar kaydı yok, satırı görünmez).
export const FIYAT_BOTLARI = ['po_bot.py', 'opet_bot.py', 'epdk_bot.py', 'total_bot.py', 'aytemiz_bot.py', 'tp_bot.py'];
// run_all_bots.STATION_BOTS (pazar 01:40 UTC) ve haber botu (05:50, 17:50 UTC).
export const DIGER_BOTLAR = [
  'news_bot.py',
  'po_station_bot.py',
  'opet_station_bot.py',
  'shell_station_bot.py',
  'total_station_bot.py',
  'aytemiz_station_bot.py',
  'tp_station_bot.py',
];
// backend_health_check.BOT_SILENCE_HOURS: haftalık istasyon koşusu 8 günde,
// 12 saatlik haber koşusu NEWS_STALE_WARN_HOURS'ta uyarır.
export const DIGER_BOT_UYARI_SAAT = { 'news_bot.py': 24 };
export const ISTASYON_BOTU_UYARI_SAAT = 8 * 24;
export const GECMIS_KOSU_SAYISI = 8;
export const BOT_ADLARI = {
  'po_bot.py': 'Petrol Ofisi',
  'opet_bot.py': 'Opet',
  'epdk_bot.py': 'Shell (EPDK)',
  'total_bot.py': 'TotalEnergies',
  'aytemiz_bot.py': 'Aytemiz',
  'tp_bot.py': 'Türkiye Petrolleri',
  'news_bot.py': 'Haberler',
  'po_station_bot.py': 'Petrol Ofisi istasyonları',
  'opet_station_bot.py': 'Opet istasyonları',
  'shell_station_bot.py': 'Shell istasyonları',
  'total_station_bot.py': 'TotalEnergies istasyonları',
  'aytemiz_station_bot.py': 'Aytemiz istasyonları',
  'tp_station_bot.py': 'TP istasyonları',
};

const TON_SIRASI = { iyi: 0, uyari: 1, kotu: 2 };
export function enKotuTon(tonlar) {
  return tonlar.reduce((a, b) => (TON_SIRASI[b] > TON_SIRASI[a] ? b : a), 'iyi');
}

export function kosuTonu(durum) {
  if (durum === 'success') return 'iyi';
  // degraded: veri yazıldı ama hedeflerin bir kısmı okunamadı (db_utils).
  if (durum === 'degraded' || durum === 'timeout' || durum === 'skipped') return 'uyari';
  return 'kotu';
}

export const KOSU_DURUM_ADLARI = {
  success: 'Başarılı',
  degraded: 'Eksik',
  timeout: 'Zaman aşımı',
  skipped: 'Atlandı',
  failed: 'Başarısız',
  empty: 'Boş',
};

// Koşular en yeni başta gelir (created_at azalan); her botun en yenisi alınır.
export function sonKosular(kosular) {
  const sonuc = new Map();
  for (const kosu of kosular) {
    if (!sonuc.has(kosu.bot_name)) sonuc.set(kosu.bot_name, kosu);
  }
  return sonuc;
}

// Botun son `adet` koşusu, eskiden yeniye (soldan sağa okunur).
export function kosuGecmisi(kosular, bot, adet = GECMIS_KOSU_SAYISI) {
  return kosular
    .filter((k) => k.bot_name === bot)
    .slice(0, adet)
    .reverse()
    .map((k) => ({
      id: k.id,
      ton: kosuTonu(k.status),
      durumAdi: KOSU_DURUM_ADLARI[k.status] || k.status,
      baslangic: k.started_at,
    }));
}

function yasTonu(yas) {
  if (yas === null || yas > KOSU_ACIL_SAAT) return 'kotu';
  if (yas > KOSU_GECIKTI_SAAT) return 'uyari';
  return 'iyi';
}

export function fiyatKosusuOzeti(kosular, simdi = Date.now()) {
  const son = sonKosular(kosular);
  const botlar = FIYAT_BOTLARI.filter((bot) => son.has(bot)).map((bot) => {
    const kosu = son.get(bot);
    const kapsam = kosu.targets_total ? `${kosu.targets_ok ?? 0}/${kosu.targets_total}` : null;
    // Öbür botlar koşarken biri durmuş olabilir: her botun kendi yaşı da tartılır.
    const yas = saatOnce(kosu.started_at, simdi);
    return {
      bot,
      ad: BOT_ADLARI[bot] || bot,
      durum: kosu.status,
      durumAdi: KOSU_DURUM_ADLARI[kosu.status] || kosu.status,
      ton: enKotuTon([kosuTonu(kosu.status), yasTonu(yas)]),
      gecikti: yasTonu(yas) !== 'iyi',
      yas,
      kapsam,
      sure: kosu.duration_seconds,
      yazilan: kosu.records_written,
      baslangic: kosu.started_at,
      ozet: kosu.summary,
      gecmis: kosuGecmisi(kosular, bot),
    };
  });
  const sonBaslangic = botlar.reduce(
    (enYeni, b) => (!enYeni || new Date(b.baslangic) > new Date(enYeni) ? b.baslangic : enYeni),
    null,
  );
  const yas = saatOnce(sonBaslangic, simdi);
  return {
    botlar,
    sonBaslangic,
    yas,
    yasTonu: yasTonu(yas),
    ton: enKotuTon([yasTonu(yas), ...botlar.map((b) => b.ton)]),
  };
}

export function digerKosular(kosular, simdi = Date.now()) {
  const son = sonKosular(kosular);
  return DIGER_BOTLAR.filter((bot) => son.has(bot)).map((bot) => {
    const kosu = son.get(bot);
    const yas = saatOnce(kosu.started_at, simdi);
    const sinir = DIGER_BOT_UYARI_SAAT[bot] ?? ISTASYON_BOTU_UYARI_SAAT;
    const gecikti = yas !== null && yas > sinir;
    return {
      bot,
      ad: BOT_ADLARI[bot] || bot,
      durum: kosu.status,
      durumAdi: KOSU_DURUM_ADLARI[kosu.status] || kosu.status,
      ton: enKotuTon([kosuTonu(kosu.status), gecikti ? 'uyari' : 'iyi']),
      gecikti,
      baslangic: kosu.started_at,
      yazilan: kosu.records_written,
    };
  });
}

// sayim: { aktif, gorunur, yakitlar: { [yakit]: gösterilen fiyatlı istasyon }, sonDogrulama }
export function markaDurumu(marka, sayim, simdi = Date.now(), konumMarkalari = KONUM_MARKALARI) {
  const konum = konumMarkalari.has(marka);
  const beklenen = BEKLENEN_YAKITLAR[marka] || [];
  const aktif = sayim?.aktif ?? 0;
  const gorunur = sayim?.gorunur ?? 0;
  const uyarilar = [];
  const ekle = (ton, metin) => uyarilar.push({ ton, metin });

  if (aktif === 0) ekle('kotu', 'Aktif istasyon yok');
  else if (gorunur === 0) ekle('kotu', 'Kullanıcı hiçbir istasyonu göremiyor');
  if (aktif > 0 && aktif < (MIN_AKTIF_ISTASYON[marka] ?? 1)) {
    ekle('uyari', `Aktif istasyon az: ${aktif} < ${MIN_AKTIF_ISTASYON[marka]}`);
  }

  const yakitlar = YAKITLAR.map((yakit) => {
    const sayi = sayim?.yakitlar?.[yakit] ?? 0;
    const oran = aktif > 0 ? sayi / aktif : 0;
    const bekleniyor = !konum && beklenen.includes(yakit);
    const dusuk = bekleniyor && aktif > 0 && oran < MIN_YAKIT_KAPSAMI;
    if (dusuk) {
      ekle('uyari', `${YAKIT_ADLARI[yakit]} ${sayi}/${aktif} istasyonda (%${Math.floor(oran * 100)})`);
    }
    return { yakit, sayi, oran, bekleniyor, ton: dusuk ? 'uyari' : 'iyi' };
  });

  const yas = saatOnce(sayim?.sonDogrulama, simdi);
  if (!konum) {
    if (yas === null) ekle('uyari', 'Fiyat doğrulama zamanı yok');
    else if (yas > BAYAT_SAAT) ekle('uyari', `Fiyat ${Math.floor(yas)} saattir doğrulanmadı`);
    else if (yas > TAZE_SAAT) ekle('uyari', `Fiyat ${Math.floor(yas)} saattir doğrulanmadı; uygulamada "bayat"`);
  }

  return {
    marka,
    konum,
    aktif,
    gorunur,
    yakitlar,
    sonDogrulama: sayim?.sonDogrulama ?? null,
    yas,
    uyarilar,
    ton: enKotuTon(uyarilar.map((u) => u.ton)),
  };
}

const BILINMEYEN_SURUM = 'bilinmiyor';

export function kullanimOzeti({ simdi, gun, hafta, ay, yeniHafta }, surumSatirlari) {
  const sayac = new Map();
  for (const satir of surumSatirlari || []) {
    const surum = satir.app_version || BILINMEYEN_SURUM;
    sayac.set(surum, (sayac.get(surum) || 0) + 1);
  }
  const bilinmeyen = (s) => (s.surum === BILINMEYEN_SURUM ? 1 : 0);
  const surumler = [...sayac.entries()]
    .map(([surum, sayi]) => ({ surum, sayi }))
    .sort((a, b) => bilinmeyen(a) - bilinmeyen(b)
      || b.sayi - a.sayi
      || b.surum.localeCompare(a.surum, 'tr', { numeric: true }));
  return { simdi, gun, hafta, ay, yeniHafta, surumler };
}

export function alarmTonu(alarm) {
  return alarm.severity === 'critical' || alarm.severity === 'error' ? 'kotu' : 'uyari';
}

// Açık alarmlar: önce ciddiyet, sonra en yeni.
export function acikAlarmlar(alarmlar) {
  return alarmlar
    .filter((a) => a.status === 'open')
    .sort((a, b) => TON_SIRASI[alarmTonu(b)] - TON_SIRASI[alarmTonu(a)]
      || new Date(b.created_at) - new Date(a.created_at));
}

const BOLUM_ADLARI = {
  kosular: 'koşular',
  alarmlar: 'alarmlar',
  markalar: 'markalar',
  kullanim: 'kullanım',
  haber: 'haberler',
};

// okunamayan: veritabanından okunamayan bölümlerin adları (veri.durumuYukle).
// Okunamayan bölüm "temiz" sayılmaz: hiç bakılamadı demektir.
export function genelDurum({ alarmlar, fiyatKosusu, markalar, sonHaber, okunamayan = [] }, simdi = Date.now()) {
  const nedenler = [];
  if (okunamayan.length) {
    nedenler.push({
      ton: 'uyari',
      metin: `Okunamadı: ${okunamayan.map((ad) => BOLUM_ADLARI[ad] || ad).join(', ')}`,
    });
  }
  const hata = alarmlar.filter((a) => alarmTonu(a) === 'kotu').length;
  if (alarmlar.length) {
    nedenler.push({
      ton: hata ? 'kotu' : 'uyari',
      metin: hata ? `${alarmlar.length} açık alarm, ${hata} tanesi hata` : `${alarmlar.length} açık uyarı`,
    });
  }
  if (!okunamayan.includes('kosular') && fiyatKosusu.yasTonu !== 'iyi') {
    nedenler.push({
      ton: fiyatKosusu.yasTonu,
      metin: fiyatKosusu.yas === null
        ? 'Fiyat koşusu kaydı yok'
        : `Son fiyat koşusu ${Math.floor(fiyatKosusu.yas)} saat önce`,
    });
  }
  // Bütün koşu gecikmişse bu yukarıda tek satırda söylendi; botlar yalnızca
  // kendi durumlarıyla sayılır.
  const hepsiGecikti = fiyatKosusu.yasTonu !== 'iyi';
  const sorunluBot = okunamayan.includes('kosular') ? [] : fiyatKosusu.botlar.filter(
    (b) => (hepsiGecikti ? kosuTonu(b.durum) : b.ton) !== 'iyi',
  );
  if (sorunluBot.length) {
    const tek = sorunluBot[0];
    let ayrinti = 'son koşu sorunlu';
    if (sorunluBot.length === 1) {
      ayrinti = tek.gecikti && kosuTonu(tek.durum) === 'iyi'
        ? `${Math.floor(tek.yas)} saattir koşmadı`
        : `son koşu ${tek.durumAdi.toLocaleLowerCase('tr')}`;
    }
    nedenler.push({
      ton: enKotuTon(sorunluBot.map((b) => (hepsiGecikti ? kosuTonu(b.durum) : b.ton))),
      metin: `${sorunluBot.map((b) => b.ad).join(', ')}: ${ayrinti}`,
    });
  }
  for (const m of markalar) {
    if (m.ton !== 'iyi') nedenler.push({ ton: m.ton, metin: `${m.marka}: ${m.uyarilar[0].metin}` });
  }
  const haberYasi = saatOnce(sonHaber, simdi);
  if (!okunamayan.includes('haber') && (haberYasi === null || haberYasi > HABER_BAYAT_SAAT)) {
    nedenler.push({ ton: 'uyari', metin: haberYasi === null ? 'Haber yok' : `Son haber ${Math.floor(haberYasi / 24)} gün önce` });
  }
  const ton = enKotuTon(nedenler.map((n) => n.ton));
  const baslik = { iyi: 'Her şey yolunda', uyari: 'Bakılacak şey var', kotu: 'Müdahale gerekiyor' }[ton];
  return { ton, baslik, nedenler };
}

// durumuYukle'nin sonucundan ekranın bütün hesapları. Okunamayan bölüm boş
// veriyle "sağlıklı" hesaplanmaz: markalar okunamadıysa marka listesi boştur.
export function durumuHesapla({ veri, hatalar }, simdi) {
  const okunamayan = hatalar.map((h) => h.bolum);
  const kosular = veri.kosular || [];
  const fiyatKosusu = fiyatKosusuOzeti(kosular, simdi);
  const markalar = veri.markalar ? MARKALAR.map((m) => markaDurumu(m, veri.markalar[m], simdi)) : [];
  const alarmlar = acikAlarmlar(veri.alarmlar || []);
  const kullanim = veri.kullanim ? kullanimOzeti(veri.kullanim.sayim, veri.kullanim.surumler) : null;
  const genel = genelDurum({ alarmlar, fiyatKosusu, markalar, sonHaber: veri.haber?.sonHaber, okunamayan }, simdi);
  return {
    okunamayan,
    genel,
    fiyatKosusu,
    diger: digerKosular(kosular, simdi),
    markalar,
    alarmlar,
    kullanim,
    haber: veri.haber || null,
  };
}
