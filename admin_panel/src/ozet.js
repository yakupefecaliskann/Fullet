// Durum ekranının kuralları ve saf hesapları. Kurallar scraper'daki kaynaklarından
// (ops_report, freshness, backend_health_check, telemetry) GEVŞEK olmamalı: ikisi
// aynı canlı veriye bakar, panel "temiz" derken backend uyarıyorsa panele
// güvenilmez. test/uyum.test.js sabitleri kaynaklarıyla karşılaştırır.
// Bilinçli farklar (panel daha erken uyarır):
// - Fiyat doğrulaması TAZE_SAAT'ten (18 sa) eskiyse uyarı: uygulama o fiyatı
//   "bayat" etiketiyle gösterir; ops_report ancak BAYAT_SAAT'te (48 sa) uyarır.
// - Fiyat koşusunun yaşı: ops_report'ta yok; backend_health_check 12 sa uyarı /
//   24 sa hata, panel 12 sa uyarı / 18 sa sorun (yine uygulamadaki bayat eşiği).
import { sayiMetni } from './bicim.js';
import { GUN_ESIGI_SAAT, onceMetni, saatOnce } from './zaman.js';

export const MARKALAR = ['Petrol Ofisi', 'Opet', 'Shell', 'TotalEnergies', 'Aytemiz', 'Türkiye Petrolleri'];

// ops_report.LOCATION_ONLY_BRANDS: resmi fiyat kaynağı olmayan, yalnızca konum
// olarak gösterilen markalar. Fiyat ve tazelik kuralları bunlara uygulanmaz.
// Shell B9'a (Aralık 2026) kadar buradaydı; fiyatı artık EPDK'dan geliyor. Bir
// markanın kaynağı kapanırsa yeniden eklenir.
export const KONUM_MARKALARI = new Set([]);

export const YAKITLAR = ['Kursunsuz 95', 'Motorin', 'LPG'];
export const YAKIT_ADLARI = { 'Kursunsuz 95': 'Benzin', Motorin: 'Motorin', LPG: 'LPG' };

// ops_report.EXPECTED_FUELS: kaynağın gerçekten verdiği yakıtlar. Diğerlerinin
// yokluğu arıza değildir.
export const BEKLENEN_YAKITLAR = {
  'Petrol Ofisi': ['Kursunsuz 95', 'Motorin', 'LPG'],
  // EPDK'da Shell ve Opet LPG'si var ama hangi istasyonun sattığı bilinmediği için yazılmıyor.
  Shell: ['Kursunsuz 95', 'Motorin'],
  Opet: ['Kursunsuz 95', 'Motorin'],
  TotalEnergies: ['Kursunsuz 95', 'Motorin'],
  Aytemiz: ['Kursunsuz 95', 'Motorin'],
  'Türkiye Petrolleri': ['Kursunsuz 95', 'Motorin'],
};

// ops_report.MIN_ACTIVE_STATIONS (20 Aralık 2026 canlı sayılarının ~%85'i).
// Panel bunu GÖRÜNÜR istasyon sayısıyla karşılaştırır (veri.markaSayimi). Gizlenen
// istasyonlar (fiyatı kaybolunca JOB 5a) paydadan da düşer; onları ops_report'un
// kapsam alarmı yakalar, açık alarm da genel kararı sarıya çeker.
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

// Fiyat koşusu UTC 03:20, 09:20, 15:20, 21:20 (pg_cron, B12);
// GitHub zamanlaması 40 dk sonraki yedek. B12 öncesinde koşular saatlerce
// gecikiyor, yarısı hiç başlamıyordu (30 günde po_bot 60/120). Sarı sınır
// backend_health_check.BOT_SILENCE_HOURS["price"] uyarısıyla aynı 12 saat: 8
// saatte panel zamanın üçte birinden fazlasında sarı yanardı (22 Aralık
// ölçümü, son 30 günün koşuları). 18 saat =
// fiyatlar uygulamada bayatlamaya başladı.
export const FIYAT_KOSU_SAATLERI_UTC = [3, 9, 15, 21];
export const FIYAT_KOSU_DAKIKASI = 20;
export const KOSU_GECIKTI_SAAT = 12;
export const KOSU_ACIL_SAAT = TAZE_SAAT;
export const HABER_BAYAT_SAAT = 48;
// yayin_verisi.MIN_IL: yayıncı bundan az il yazmaz; azı görünüyorsa dosyanın
// biçimi değişmiş ya da yayın bozulmuştur.
export const YAYIN_MIN_IL = 78;
// yayin_alarmi.gonderimi_kaydet: her bildirim gönderimi bir koşu kaydıdır.
export const BILDIRIM_KOSUSU = 'bildirim.py';
export const GOSTERILEN_GONDERIM_SAYISI = 10;
// bildirim.AKIS_SURESI: bildirim akışı son bu kadar günü tutar.
export const AKIS_GUN = 30;

const DAKIKA_MS = 60e3;
const GUN_MS = 864e5;
// Kullanım sayımlarının pencereleri (veri.js sorguları ve ekran etiketleri aynı yerden).
export const KULLANIM_PENCERELERI = {
  simdi: { ms: 15 * DAKIKA_MS, etiket: 'son 15 dk' },
  gun: { ms: GUN_MS, etiket: 'son 24 saat' },
  hafta: { ms: 7 * GUN_MS, etiket: 'son 7 gün' },
  ay: { ms: 30 * GUN_MS, etiket: 'son 30 gün' },
};
// Ekranda gösterilen en çok sürüm sayısı (geri kalanı listede yok, sayıda var).
export const GOSTERILEN_SURUM_SAYISI = 5;
export const GOSTERILEN_ISTASYON_SAYISI = 50;

// run_all_bots.PRICE_BOTS.
export const FIYAT_BOTLARI = ['po_bot.py', 'epdk_bot.py', 'total_bot.py', 'aytemiz_bot.py', 'tp_bot.py'];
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
  'epdk_bot.py': 'Shell ve Opet (EPDK)',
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
export const botAdi = (bot) => BOT_ADLARI[bot] || bot;

const TON_SIRASI = { iyi: 0, uyari: 1, kotu: 2 };
export function enKotuTon(tonlar) {
  return tonlar.reduce((a, b) => (TON_SIRASI[b] > TON_SIRASI[a] ? b : a), 'iyi');
}

// telemetry.NON_FAILURE_STATUSES (success, ok, degraded) başarısızlık değildir.
// degraded: veri yazıldı ama hedeflerin bir kısmı okunamadı. skipped: kaynak
// kapalı ve known_outages'ta geçerli kaydı var, bot bilerek atlandı. Gerisi
// (failed, timeout, ...) backend'de de başarısızlıktır ve alarm açar.
export function kosuTonu(durum) {
  if (durum === 'success' || durum === 'ok') return 'iyi';
  if (durum === 'degraded' || durum === 'skipped') return 'uyari';
  return 'kotu';
}

export const KOSU_DURUM_ADLARI = {
  success: 'Başarılı',
  ok: 'Başarılı',
  degraded: 'Kısmi',
  timeout: 'Zaman aşımı',
  skipped: 'Atlandı',
  failed: 'Başarısız',
  empty: 'Boş',
};
export const durumAdi = (durum) => KOSU_DURUM_ADLARI[durum] || durum;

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
      durumAdi: durumAdi(k.status),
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
      ad: botAdi(bot),
      durum: kosu.status,
      durumAdi: durumAdi(kosu.status),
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

// Uygulamanın okuduğu yayın verisi (/veri/v1, B8). Her fiyat ve haber koşusunda
// yeniden üretildiği için fiyat koşusunun eşikleriyle değerlendirilir. Bildirim
// akışı yoksa o koşuda bildirim kararı düşmüştür (veri bildirimsiz yayınlandı).
export function yayinDurumu(yayin, simdi = Date.now()) {
  if (!yayin) return null;
  if (yayin.yok) return { yok: true, ton: 'uyari' };
  const yas = saatOnce(yayin.olusturma, simdi);
  return {
    yok: false,
    ton: enKotuTon([yasTonu(yas), yayin.akis === null || yayin.ilSayisi < YAYIN_MIN_IL ? 'uyari' : 'iyi']),
    yas,
    olusturma: yayin.olusturma,
    ilSayisi: yayin.ilSayisi,
    akis: yayin.akis,
  };
}

// Google'ın (FCM) kabul ettiği mesaj sayısı; telefona ulaştığını göstermez. Yarıda
// kesilen gönderimde kabul sayısı bilinmez (null). Gönderim yoksa null.
export function gonderimOzeti(kosular) {
  const gonderimler = (kosular || [])
    .filter((k) => k.bot_name === BILDIRIM_KOSUSU)
    .sort((a, b) => Date.parse(b.started_at) - Date.parse(a.started_at));
  if (!gonderimler.length) return null;
  const [son] = gonderimler;
  return {
    zaman: son.started_at,
    kabul: son.targets_ok,
    adet: son.targets_total,
    ton: son.status === 'success' ? 'iyi' : 'kotu',
    gonderimSayisi: gonderimler.length,
    hataliSayisi: gonderimler.filter((k) => k.status !== 'success').length,
  };
}

// Haber ve istasyon botları. Kaydı hiç olmayan bot da listelenir: istasyon
// botu sessizce durursa backend_health_check alarm açmaz, bu satır tek işarettir.
export function digerKosular(kosular, simdi = Date.now()) {
  const son = sonKosular(kosular);
  return DIGER_BOTLAR.map((bot) => {
    const kosu = son.get(bot);
    if (!kosu) {
      return {
        bot, ad: botAdi(bot), durum: null, durumAdi: 'Kayıt yok', ton: 'uyari',
        gecikti: false, yas: null, baslangic: null, yazilan: null,
      };
    }
    const yas = saatOnce(kosu.started_at, simdi);
    const sinir = DIGER_BOT_UYARI_SAAT[bot] ?? ISTASYON_BOTU_UYARI_SAAT;
    const gecikti = yas !== null && yas > sinir;
    return {
      bot,
      ad: botAdi(bot),
      durum: kosu.status,
      durumAdi: durumAdi(kosu.status),
      ton: enKotuTon([kosuTonu(kosu.status), gecikti ? 'uyari' : 'iyi']),
      gecikti,
      yas,
      baslangic: kosu.started_at,
      yazilan: kosu.records_written,
    };
  });
}

// sayim: { istasyon: görünür aktif istasyon, yakitlar: { [yakit]: gösterilen
// fiyatlı istasyon }, sonDogrulama }. Görünürlük için bkz. MIN_AKTIF_ISTASYON.
export function markaDurumu(marka, sayim, simdi = Date.now(), konumMarkalari = KONUM_MARKALARI) {
  const konum = konumMarkalari.has(marka);
  const beklenen = BEKLENEN_YAKITLAR[marka] || [];
  const istasyon = sayim?.istasyon ?? 0;
  const uyarilar = [];
  const ekle = (ton, metin) => uyarilar.push({ ton, metin });

  const taban = MIN_AKTIF_ISTASYON[marka] ?? 1;
  if (istasyon === 0) ekle('kotu', 'Kullanıcının gördüğü istasyon yok');
  else if (istasyon < taban) ekle('uyari', `İstasyon az: ${sayiMetni(istasyon)} (taban ${sayiMetni(taban)})`);

  const yakitlar = YAKITLAR.map((yakit) => {
    const sayi = sayim?.yakitlar?.[yakit] ?? 0;
    const oran = istasyon > 0 ? sayi / istasyon : 0;
    const bekleniyor = !konum && beklenen.includes(yakit);
    const dusuk = bekleniyor && istasyon > 0 && oran < MIN_YAKIT_KAPSAMI;
    if (dusuk) {
      ekle('uyari', `${YAKIT_ADLARI[yakit]} ${sayiMetni(sayi)}/${sayiMetni(istasyon)} istasyonda (%${Math.floor(oran * 100)})`);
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
    istasyon,
    yakitlar,
    sonDogrulama: sayim?.sonDogrulama ?? null,
    yas,
    uyarilar,
    ton: enKotuTon(uyarilar.map((u) => u.ton)),
  };
}

const BILINMEYEN_SURUM = 'bilinmiyor';

// Marka listesinden düşenler (scraper/station_inventory_common.listeyi_denetle):
// ilk hafta izlenir, ikinci hafta da yoksa kapanmış sayılıp haritadan gizlenir.
// Elle gizlenende yalnızca kapanma_tarihi doludur.
export function istasyonDegisimleri(satirlar) {
  const an = (s) => Date.parse(s.kapanma_tarihi ?? s.listede_yok_ilk);
  const yeniden = [...satirlar].sort((a, b) => an(b) - an(a));
  return {
    kapanan: yeniden.filter((s) => s.kapanma_tarihi),
    izlenen: yeniden.filter((s) => !s.kapanma_tarihi),
  };
}

// kesildi: sürüm satırları sunucunun satır tavanına (1000) takıldı; dağılım ilk
// 1000 cihazdan hesaplanmıştır.
export function kullanimOzeti({ simdi, gun, hafta, ay, yeniHafta }, surumSatirlari, kesildi = false) {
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
  // Payların paydası: dağılıma giren cihazlar (kesildiyse `ay`dan azdır).
  const dagilimdaki = surumler.reduce((toplam, s) => toplam + s.sayi, 0);
  return { simdi, gun, hafta, ay, yeniHafta, surumler, dagilimdaki, kesildi };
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

// Supabase'den okunan bölümler; uygulama verisi aynı Pages sitesinden gelir.
const VERITABANI_BOLUMLERI = ['kosular', 'alarmlar', 'markalar', 'istasyonlar', 'kullanim', 'haber'];
export const BOLUMLER = [...VERITABANI_BOLUMLERI, 'yayin'];
const BOLUM_ADLARI = {
  kosular: 'koşular',
  alarmlar: 'alarmlar',
  markalar: 'markalar',
  istasyonlar: 'istasyon değişimleri',
  kullanim: 'kullanım',
  haber: 'haberler',
  yayin: 'uygulama verisi',
};

// Bir koşunun genel karttaki ayrıntısı: kaydı yok, kaç saattir/gündür koşmadı
// ya da son koşunun durumu (kısmi ise kaç hedef okunduğuyla).
function kosuAyrintisi(kosu) {
  if (!kosu.durum) return 'koşu kaydı yok';
  if (kosu.gecikti && kosuTonu(kosu.durum) === 'iyi') {
    return kosu.yas >= GUN_ESIGI_SAAT
      ? `${Math.floor(kosu.yas / 24)} gündür koşmadı`
      : `${Math.floor(kosu.yas)} saattir koşmadı`;
  }
  const kapsam = kosu.durum === 'degraded' && kosu.kapsam ? ` (${kosu.kapsam} hedef)` : '';
  return `son koşu ${kosu.durumAdi.toLocaleLowerCase('tr')}${kapsam}`;
}

// Aynı tondaki koşular tek satırda: ayrıntıları aynıysa o ayrıntıyla, değilse
// tonun genel adıyla.
function kosuNedeni(liste, ton) {
  const ayrintilar = new Set(liste.map(kosuAyrintisi));
  const ayrinti = ayrintilar.size === 1
    ? [...ayrintilar][0]
    : { kotu: 'son koşu sorunlu', uyari: 'son koşu kısmi ya da gecikmeli' }[ton];
  return { ton, metin: `${liste.map((k) => k.ad).join(', ')}: ${ayrinti}` };
}

function tonaGoreNedenler(liste, tonu) {
  return ['kotu', 'uyari']
    .map((ton) => [ton, liste.filter((k) => tonu(k) === ton)])
    .filter(([, grup]) => grup.length)
    .map(([ton, grup]) => kosuNedeni(grup, ton));
}

// Bağlantı yokken gösterilen verinin yaşı: bölümler farklı okumalardan
// gelebilir (bölüm notlarında ayrı ayrı yazar), en eskisi söylenir.
function eskiVeriMetni(anlar, simdi) {
  if (!anlar.length) return 'hiçbir bölüm okunamadı';
  const enEski = onceMetni(Math.min(...anlar), simdi);
  const enYeni = onceMetni(Math.max(...anlar), simdi);
  return enEski === enYeni
    ? `${enEski} okunan veriler gösteriliyor`
    : `veriler ${enYeni} ile ${enEski} arasında okundu`;
}

function yayinNedeni(yayin, simdi) {
  if (yayin.yok) return 'Uygulama verisi yayında yok';
  if (yayin.yas === null) return 'Uygulama verisinin üretim zamanı yok';
  if (yasTonu(yayin.yas) !== 'iyi') return `Uygulama verisi ${onceMetni(yayin.olusturma, simdi)} üretildi`;
  if (yayin.ilSayisi < YAYIN_MIN_IL) return `Uygulama verisinde ${yayin.ilSayisi} il var (en az ${YAYIN_MIN_IL} olmalı)`;
  return 'Bildirim akışı yok: bildirim kararı verilemedi';
}

// okunamayan: bu okumada okunamayan bölümler. eskiVeri: bunlardan önceki bir
// okumanın verisi gösterilenler (bölüm → o okumanın anı). Verisi hiç olmayan
// bölüm "temiz" sayılmaz: hiç bakılamadı demektir.
export function genelDurum({
  alarmlar, fiyatKosusu, markalar, diger = [], sonHaber, yayin = null, okunamayan = [], eskiVeri = {}, hata = null,
}, simdi = Date.now()) {
  const nedenler = [];
  const veriYok = (ad) => okunamayan.includes(ad) && !(ad in eskiVeri);
  if (okunamayan.length === BOLUMLER.length) {
    nedenler.push({ ton: 'uyari', metin: `Bağlantı yok; ${eskiVeriMetni(Object.values(eskiVeri), simdi)}` });
  } else if (okunamayan.length) {
    const adlar = okunamayan.map((ad) => {
      const okunan = BOLUM_ADLARI[ad] || ad;
      return ad in eskiVeri ? `${okunan} (${onceMetni(eskiVeri[ad], simdi)} okunan veri)` : okunan;
    });
    nedenler.push({ ton: 'uyari', metin: `Okunamadı: ${adlar.join(', ')}` });
  }
  const hataAlarmi = alarmlar.filter((a) => alarmTonu(a) === 'kotu').length;
  if (alarmlar.length) {
    nedenler.push({
      ton: hataAlarmi ? 'kotu' : 'uyari',
      metin: hataAlarmi ? `${alarmlar.length} açık alarm, ${hataAlarmi} tanesi hata` : `${alarmlar.length} açık uyarı`,
    });
  }
  const kosuVar = !veriYok('kosular');
  if (kosuVar && fiyatKosusu.yasTonu !== 'iyi') {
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
  if (kosuVar) {
    const botTonu = (b) => (hepsiGecikti ? kosuTonu(b.durum) : b.ton);
    nedenler.push(...tonaGoreNedenler(fiyatKosusu.botlar, botTonu));
  }
  for (const kart of markalar) {
    // En kötü tonlu ilk uyarı; ek uyarılar marka kartında.
    const uyari = kart.uyarilar.find((u) => u.ton === kart.ton);
    if (uyari) nedenler.push({ ton: kart.ton, metin: `${kart.marka}: ${uyari.metin}` });
  }
  if (kosuVar) nedenler.push(...tonaGoreNedenler(diger, (k) => k.ton));
  const haberYasi = saatOnce(sonHaber, simdi);
  if (!veriYok('haber') && (haberYasi === null || haberYasi > HABER_BAYAT_SAAT)) {
    nedenler.push({ ton: 'uyari', metin: haberYasi === null ? 'Haber yok' : `Son haber ${Math.floor(haberYasi / 24)} gün önce` });
  }
  if (yayin && yayin.ton !== 'iyi') nedenler.push({ ton: yayin.ton, metin: yayinNedeni(yayin, simdi) });
  const ton = enKotuTon(nedenler.map((n) => n.ton));
  const baslik = { iyi: 'Her şey yolunda', uyari: 'Bakılacak şey var', kotu: 'Müdahale gerekiyor' }[ton];
  return { ton, baslik, nedenler, hata };
}

// durumuYukle'nin (ve birlestir'in) sonucundan ekranın bütün hesapları. Verisi
// olmayan bölüm boş veriyle "sağlıklı" hesaplanmaz: markalar okunamadıysa marka
// listesi boştur. Veritabanından hiçbir bölüm gelmediyse ekran tek bir "veriler
// okunamadı" durumu gösterir: uygulama verisi tek başına okunmuş olsa da (ör.
// oturumun süresi dolmuşken) sistemin durumu hakkında bir şey söylemez.
export function durumuHesapla({ veri, hatalar }, simdi) {
  const okunamayan = hatalar.map((h) => h.bolum);
  const eskiVeri = Object.fromEntries(hatalar.filter((h) => h.eski).map((h) => [h.bolum, h.eski]));
  const hata = hatalar[0]?.mesaj ?? null;
  if (VERITABANI_BOLUMLERI.every((b) => veri[b] === undefined)) {
    return { baglantiYok: true, hata, okunamayan, eskiVeri };
  }
  const kosular = veri.kosular || [];
  const fiyatKosusu = fiyatKosusuOzeti(kosular, simdi);
  const diger = veri.kosular ? digerKosular(kosular, simdi) : [];
  const markalar = veri.markalar ? MARKALAR.map((m) => markaDurumu(m, veri.markalar[m], simdi)) : [];
  const alarmlar = acikAlarmlar(veri.alarmlar || []);
  const kullanim = veri.kullanim
    ? kullanimOzeti(veri.kullanim.sayim, veri.kullanim.surumler, veri.kullanim.kesildi)
    : null;
  const yayin = yayinDurumu(veri.yayin, simdi);
  const genel = genelDurum({
    alarmlar, fiyatKosusu, markalar, diger, sonHaber: veri.haber?.sonHaber, yayin, okunamayan, eskiVeri, hata,
  }, simdi);
  return {
    baglantiYok: false,
    okunamayan,
    eskiVeri,
    genel,
    fiyatKosusu,
    diger,
    markalar,
    alarmlar,
    istasyonlar: veri.istasyonlar ? istasyonDegisimleri(veri.istasyonlar) : null,
    kullanim,
    haber: veri.haber || null,
    yayin,
    gonderim: gonderimOzeti(kosular),
  };
}
