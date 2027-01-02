// Uyarıların anlamı: açık alarmlar ve panelin kendi hesapları tek listede, ne
// kadar acil olduklarına göre üç grupta ve teknik olmayan bir dille.
//
//   acil    (kırmızı) Kullanıcı şu an etkileniyor ya da sorun kendiliğinden düzelmez.
//   takip   (sarı)    Sistem yeniden deneyecek; uzarsa acile döner.
//   bilinen (gri)     Kabul edilmiş durum; yapılacak bir şey yok.
//
// Alarmın `severity` alanı tek başına yetmez: bot bir koşuda iki kez denendiği
// için geçici bir kesinti de "critical" açar ve çoğu 6 saat sonraki koşuda
// kapanır. Botun aciliyeti bu yüzden son BAŞARILI koşusunun yaşından okunur.
// Tanınmayan alarm severity'siyle sınıflanır: hata olan acildir, gizlenmez.
import { sayiMetni } from './bicim.js';
import {
  BAYAT_SAAT, BEKLENEN_YAKITLAR, BILDIRIM_KOSUSU, DIGER_BOTLAR, FIYAT_BOTLARI, FIYAT_KOSU_DAKIKASI,
  FIYAT_KOSU_SAATLERI_UTC, HABER_BAYAT_SAAT, HABER_KOSU_DAKIKASI, HABER_KOSU_SAATLERI_UTC, KOSU_GECIKTI_SAAT, TAZE_SAAT, YAKIT_ADLARI, YAYIN_MIN_IL, botAdi, durumAdi, kosuTonu,
} from './ozet.js';
import {
  GUN_ESIGI_SAAT, gunMetni, onceMetni, saatOnce, sonrakiZamanlama, tsiGunu, tsiSaat, zamanMs,
} from './zaman.js';

export const SEVIYELER = ['acil', 'takip', 'bilinen'];
export const SEVIYE_TONU = { acil: 'kotu', takip: 'uyari', bilinen: 'bilinen' };

// Haftalık istasyon koşusu (pg_cron, 40 1 * * 0 UTC).
// scraper/epdk_bot.py'deki başlıklar (uyum.test.js karşılaştırır).
export const EPDK_SERVIS_ALARMI = 'EPDK servisi kapalı, fiyatlar yedekten geliyor';
export const EPDK_KESINTI_ALARMI = "EPDK'nın iki yolu da kapalı, Opet yenilenemiyor";
const ISTASYON_ZAMANI = 'pazar günü 04:40’ta';

// Uyarının yeniden sınanacağı an: "saat 00:20’de". bot yoksa fiyat koşusu.
export function sonrakiKontrol(bot, simdi) {
  if (bot?.endsWith('_station_bot.py')) return ISTASYON_ZAMANI;
  const [saatler, dakika] = bot === 'news_bot.py'
    ? [HABER_KOSU_SAATLERI_UTC, HABER_KOSU_DAKIKASI] : [FIYAT_KOSU_SAATLERI_UTC, FIYAT_KOSU_DAKIKASI];
  return `saat ${tsiSaat(sonrakiZamanlama(saatler, dakika, simdi))}’de`;
}

const BILDIR = [
  '“Claude’a bildir” düğmesine bas. Hatanın metni kopyalanır.',
  'Claude’u aç, metni yapıştırıp gönder.',
  'Claude düzelttiğini söyleyince “Hallettim, kontrol et” düğmesine bas.',
];
const bekle = (simdi, { bot = null, sinir = 'Yarın hâlâ buradaysa' } = {}) => [
  `Şimdi bir şey yapma. Sistem ${sonrakiKontrol(bot, simdi)} kendisi yeniden deneyecek.`,
  `${sinir} “Claude’a bildir” düğmesine bas.`,
];
const bekleyipBildir = (simdi) => [`Sistem ${sonrakiKontrol(null, simdi)} yeniden deneyecek. O saatten sonra da buradaysa:`, ...BILDIR];

const agirMi = (alarm) => alarm.severity === 'critical' || alarm.severity === 'error';
const sureMetni = (saat) => (saat >= GUN_ESIGI_SAAT ? `${Math.floor(saat / 24)} gün` : `${Math.floor(saat)} saat`);
const suredir = (saat) => `${sureMetni(saat)}${saat >= GUN_ESIGI_SAAT ? 'dür' : 'tir'}`;
const yakitli = (metin) => Object.entries(YAKIT_ADLARI).reduce((m, [ham, ad]) => m.replaceAll(ham, ad), metin);

const BASARILI = new Set(['success', 'ok', 'degraded']);
// Botun veri yazdığı son koşunun yaşı; okunan koşularda yoksa null.
function sonBasariYasi(kosular, bot, simdi) {
  const anlar = kosular.filter((k) => k.bot_name === bot && BASARILI.has(k.status)).map((k) => zamanMs(k.started_at));
  return anlar.length ? saatOnce(Math.max(...anlar), simdi) : null;
}

const bilinmeyenBotAdi = (bot) => {
  const ad = bot.replace(/(_bot)?\.py$/, '').replaceAll('_', ' ');
  return ad.charAt(0).toLocaleUpperCase('tr') + ad.slice(1);
};

// Son koşusu başarısız olan bot. Fiyat botunda veri 12 saattir gelmiyorsa acil;
// haber ve istasyon listesi gecikmesi kullanıcının gördüğü fiyatı bozmaz.
export function botHatasi(bot, kosular, simdi) {
  const ad = botAdi(bot);
  if (FIYAT_BOTLARI.includes(bot)) {
    const yas = sonBasariYasi(kosular, bot, simdi);
    const kapaliBaslik = `${ad} fiyatları alınamamıştı`;
    if (yas === null || yas > KOSU_GECIKTI_SAAT) {
      return {
        seviye: 'acil',
        kapaliBaslik,
        baslik: `${ad} fiyatları alınamıyor`,
        etki: `Kullanıcılar bu markada ${yas === null ? 'eski' : `${sureMetni(yas)} önceki`} fiyatı görüyor. `
          + `Fiyatın yanında ${TAZE_SAAT} saatten sonra “bayat” yazar, ${BAYAT_SAAT} saatten sonra fiyat gizlenir.`,
        adimlar: BILDIR,
      };
    }
    return {
      seviye: 'takip',
      kapaliBaslik,
      baslik: `${ad} fiyatları son kontrolde gelmedi`,
      etki: 'Kullanıcılar bir önceki fiyatı görüyor ve o fiyat hâlâ güncel sayılıyor.',
      adimlar: [bekle(simdi)[0], `${KOSU_GECIKTI_SAAT} saat boyunca gelmezse bu uyarı kırmızıya döner ve ne yapacağını yazar.`],
    };
  }
  if (bot === 'news_bot.py') {
    return {
      seviye: 'takip',
      baslik: 'Haberler alınamadı',
      etki: 'Fiyatlar doğru görünüyor. Yalnız “zam bekleniyor” bildirimi gecikebilir.',
      adimlar: bekle(simdi, { bot }),
    };
  }
  if (DIGER_BOTLAR.includes(bot)) {
    return {
      seviye: 'takip',
      baslik: `${ad} güncellenemedi`,
      etki: 'Fiyatlar ve kayıtlı istasyonlar doğru görünüyor. Yalnız yeni açılan istasyonlar geç eklenir.',
      adimlar: bekle(simdi, { bot, sinir: 'O günden sonra da buradaysa' }),
    };
  }
  return null;
}

// başlık: [seviye, anahtar, sade başlık, etki]
const YAYIN_ALARMLARI = {
  'Yayın verisi üretilemedi': ['acil', 'yayin:veri', 'Uygulamanın fiyat dosyası hazırlanamadı', 'Kullanıcılar bir önceki kontrolün fiyatlarını görüyor.'],
  'Uygulama verisi yayınlanamadı': ['acil', 'yayin:veri', 'Yeni fiyatlar uygulamaya ulaşmadı', 'Kullanıcılar bir önceki kontrolün fiyatlarını görüyor olabilir.'],
  'Bildirim gönderimi başarısız': ['acil', 'yayin:gonderim', 'Zam ya da indirim bildirimi gönderilemedi', 'Kullanıcıların bir kısmı bildirimi almamış olabilir. Uygulamadaki fiyatlar doğru.'],
  'Bildirim kararı verilemedi': ['takip', 'yayin:karar', 'Bildirim kontrolü yapılamadı', 'Fiyatlar güncel. Bu saatte zam geldiyse bildirimi gecikir.'],
  'İl sayfaları üretilemedi': ['takip', 'yayin:il', 'İnternet sitesindeki il sayfaları yenilenemedi', 'Uygulama doğru çalışıyor. Yalnız internet sayfaları eski fiyatta kaldı.'],
};

function bilinenAriza(alarm, simdi) {
  const bot = alarm.source.replace(/^bot:/, '');
  const gozden = zamanMs(alarm.metadata.review_by);
  const doldu = gozden !== null && tsiGunu(simdi) > tsiGunu(gozden);
  const istasyon = bot.endsWith('_station_bot.py');
  const marka = botAdi(bot).replace(/ istasyonları$/, '');
  return {
    seviye: doldu ? 'takip' : 'bilinen',
    baslik: istasyon ? `${marka} yeni istasyon listesini vermiyor` : `${marka} verisi kaynağında kapalı`,
    etki: istasyon
      ? `Kayıtlı ${marka} istasyonları ve fiyatları doğru görünüyor. Yalnız yeni açılanlar eklenmiyor.`
      : 'Bu kaynaktan veri gelmiyor.',
    adimlar: doldu
      ? [`Yeniden bakılacağı gün geçti (${gunMetni(tsiGunu(gozden))}).`, ...BILDIR]
      : [`Bir şey yapma.${gozden === null ? '' : ` ${gunMetni(tsiGunu(gozden))} gününden sonra panel yeniden hatırlatır.`}`],
  };
}

function kismiVeri(bot, gelen, toplam, simdi) {
  return {
    seviye: 'takip',
    baslik: `${botAdi(bot)}: fiyatların bir kısmı gelmedi`,
    etki: `${toplam ? `${sayiMetni(toplam)} bölgeden ${sayiMetni(gelen ?? 0)} tanesi geldi. ` : ''}Kalan yerlerde önceki fiyat görünüyor.`,
    adimlar: bekle(simdi),
  };
}

// Aynı sorunu anlatan alarm ve hesap aynı `anahtar`ı taşır; işaretler
// (takip.js) onunla eşleşir.
// [kaynak kalıbı, çeviri]. İlk uyan geçerlidir; çeviri null dönerse genel kural.
const KURALLAR = [
  [/^bot:/, (alarm, { kosular, simdi }) => {
    const bot = alarm.source.slice(4);
    if (alarm.title.includes('bilinen arıza')) return bilinenAriza(alarm, simdi);
    if (alarm.title.includes('hedeflerin bir kısmını')) {
      return { anahtar: `bot:${bot}:kismi`, ...kismiVeri(bot, alarm.metadata.targets_ok, alarm.metadata.targets_total, simdi) };
    }
    return botHatasi(bot, kosular, simdi) ?? {
      seviye: agirMi(alarm) ? 'acil' : 'takip',
      baslik: `${bilinmeyenBotAdi(bot)} verisi alınamadı`,
      etki: 'Bu panelin tanımadığı bir veri kaynağı; kullanıcıya etkisi belirsiz.',
      adimlar: BILDIR,
    };
  }],
  [/^sanity_gate_lpg_orani:/, (alarm, { simdi }) => {
    const marka = alarm.source.split(':')[1];
    // LPG'si zaten gösterilmeyen markada kullanıcı hiçbir şey kaybetmez.
    const gosterilmiyor = !(BEKLENEN_YAKITLAR[marka] || []).includes('LPG');
    if (gosterilmiyor) {
      return {
        seviye: agirMi(alarm) ? 'takip' : 'bilinen',
        baslik: `${marka} kendi sitesinde LPG fiyatını hatalı yazıyor`,
        etki: `Uygulamada ${marka} LPG fiyatı zaten gösterilmiyor. Benzin ve motorin doğru.`,
        adimlar: ['Bir şey yapma. Hata bizde değil; onlar düzeltince kendiliğinden kapanır.'],
      };
    }
    return {
      seviye: agirMi(alarm) ? 'acil' : 'takip',
      baslik: `${marka} LPG fiyatı şüpheli geldi`,
      etki: 'Şüpheli fiyat kullanıcıya gösterilmedi. Önceki LPG fiyatı görünüyor ya da gizlendi.',
      adimlar: agirMi(alarm) ? BILDIR : bekle(simdi),
    };
  }],
  [/^sanity_gate_referans:/, (alarm, { simdi }) => ({
    seviye: 'takip',
    baslik: `${alarm.source.split(':')[1]} fiyatı doğrulanamadı`,
    etki: 'Emin olunamayan yeni fiyat gösterilmedi. Kullanıcılar önceki fiyatı görüyor.',
    adimlar: bekle(simdi),
  })],
  [/^sanity_gate:/, (alarm, { simdi }) => ({
    seviye: 'acil',
    baslik: [alarm.source.split(':')[1], YAKIT_ADLARI[alarm.metadata.fuel], 'fiyatı şüpheli geldi'].filter(Boolean).join(' '),
    etki: 'Yeni fiyat öbür markalardan çok farklı olduğu için gösterilmedi. Kullanıcılar önceki fiyatı görüyor.',
    adimlar: bekleyipBildir(simdi),
  })],
  [/^epdk$/, (alarm, { simdi }) => {
    if (alarm.title === EPDK_SERVIS_ALARMI) {
      return {
        seviye: 'bilinen',
        baslik: 'EPDK’nın servisi kapalı; Opet fiyatları EPDK’nın sitesinden geliyor',
        etki: 'Fiyatlar doğru ve yenileniyor. Sorun EPDK tarafında.',
        adimlar: ['Bir şey yapma. EPDK servisini açınca bu not kendiliğinden kapanır.'],
      };
    }
    if (alarm.title === EPDK_KESINTI_ALARMI) {
      return {
        seviye: 'acil',
        baslik: 'Opet fiyatları yenilenemiyor: EPDK kapalı',
        etki: `Kullanıcılar Opet’te önceki fiyatı görüyor; ${BAYAT_SAAT} saat yenilenmezse gizlenir. Öbür markalar etkilenmiyor.`,
        adimlar: bekleyipBildir(simdi),
      };
    }
    return {
      seviye: agirMi(alarm) ? 'acil' : 'takip',
      baslik: `${alarm.title.split(':')[0]} fiyatı EPDK’dan gelmedi`,
      etki: agirMi(alarm) ? 'Kullanıcılar bu markada önceki fiyatı görüyor.' : 'Gösterilen fiyatlar doğru. Yalnız yedek kaynak eksik.',
      adimlar: agirMi(alarm) ? bekleyipBildir(simdi) : bekle(simdi),
    };
  }],
  [/^epdk_lpg$/, (alarm, { simdi }) => ({
    seviye: 'takip',
    baslik: `${alarm.title.split(':')[0]} LPG fiyatı yenilenemedi`,
    etki: `Kullanıcılar son bilinen LPG fiyatını görüyor. Dağıtıcının sitesi ve EPDK birlikte kapalıyken olur.`,
    adimlar: bekle(simdi),
  })],
  [/^yayin$/, (alarm, { simdi }) => {
    const kural = YAYIN_ALARMLARI[alarm.title];
    if (!kural) return null;
    const [seviye, anahtar, baslik, etki] = kural;
    return { seviye, anahtar, baslik, etki, adimlar: seviye === 'acil' ? bekleyipBildir(simdi) : bekle(simdi) };
  }],
  [/^bekci$/, () => ({
    seviye: 'acil',
    anahtar: 'fiyat-kosusu',
    kapaliBaslik: 'Fiyat kontrolleri durmuştu',
    baslik: 'Fiyat kontrolleri durdu',
    etki: `Hiçbir markanın fiyatı yenilenmiyor. Fiyatların yanında ${TAZE_SAAT} saatten sonra “bayat” yazar, ${BAYAT_SAAT} saatten sonra fiyatlar gizlenir.`,
    adimlar: BILDIR,
  })],
  [/^zamanlayici$/, () => ({
    seviye: 'takip',
    baslik: 'Fiyat kontrolü geç başladı',
    etki: 'Yedek zamanlayıcı devreye girdi; fiyatlar yaklaşık 40 dakika geç yenilendi.',
    adimlar: ['Bir kez olduysa bir şey yapma.', 'Her gün oluyorsa “Claude’a bildir” düğmesine bas.'],
  })],
  [/^yedek_fiyat$/, (alarm, { simdi }) => ({
    seviye: agirMi(alarm) ? 'acil' : 'takip',
    baslik: alarm.title,
    etki: agirMi(alarm) ? 'Gösterilen fiyat eski ya da yanlış olabilir.' : 'Fiyatlar yedek kaynaktan (EPDK) geliyor; uygulama doğru çalışıyor.',
    adimlar: agirMi(alarm) ? BILDIR : bekle(simdi),
  })],
  [/^backend_health$/, (alarm, { simdi }) => ({
    seviye: 'acil',
    baslik: 'Günlük sağlık kontrolü bir sorun buldu',
    etki: 'Sistemin bir parçası beklendiği gibi çalışmıyor; kullanıcıya etkisi belirsiz.',
    adimlar: bekleyipBildir(simdi),
  })],
  [/^ops_report$/, (alarm, { simdi }) => ({
    seviye: 'takip',
    anahtar: `marka:${alarm.title.split(':')[0]}`,
    baslik: yakitli(alarm.title),
    etki: 'Bu markanın bazı istasyonlarında fiyat eksik ya da öbürlerinden farklı görünebilir. Zam günlerinde kısa süreliğine olur.',
    adimlar: bekle(simdi),
  })],
  [/^istasyon_listesi$/, (alarm, { simdi }) => ({
    seviye: 'takip',
    baslik: `${alarm.title.split(':')[0]} istasyon listesi beklenenden farklı geldi`,
    etki: 'Emin olunamadığı için hiçbir istasyon gizlenmedi. Kullanıcı için değişen bir şey yok.',
    adimlar: bekle(simdi, { bot: '_station_bot.py', sinir: 'O günden sonra da buradaysa' }),
  })],
  [/^kullanim_sayaci$/, () => ({
    seviye: 'takip',
    baslik: 'Bir günde alışılmadık sayıda yeni cihaz geldi',
    etki: 'Uygulama doğru çalışıyor. Yalnız kullanıcı sayıları şişmiş olabilir.',
    adimlar: ['Reklam verdiysen ya da haberin çıktıysa bir şey yapma.', 'Nedenini bilmiyorsan “Claude’a bildir” düğmesine bas.'],
  })],
];

export function alarmiCevir(alarm, baglam) {
  const veri = { ...alarm, source: alarm.source ?? '', title: alarm.title ?? '', metadata: alarm.metadata ?? {} };
  const kural = KURALLAR.find(([kalip]) => kalip.test(veri.source));
  const ceviri = kural?.[1](veri, baglam) ?? {
    seviye: agirMi(veri) ? 'acil' : 'takip',
    baslik: veri.title || 'Adsız uyarı',
    etki: 'Bu panelin tanımadığı bir uyarı; kullanıcıya etkisi belirsiz.',
    adimlar: BILDIR,
  };
  const bot = veri.source.startsWith('bot:') ? veri.source.slice(4) : null;
  return {
    anahtar: bot ? veri.source : `${veri.source}:${veri.title}`,
    ...ceviri,
    id: `alarm-${veri.id}`,
    bot,
    zaman: veri.created_at ?? null,
    acilis: veri.created_at ?? null,
    teknik: `${veri.source}: ${veri.title}${veri.message ? `\n${veri.message}` : ''}`,
  };
}

// Aynı botun "failed" ve "arka arkaya başarısız" alarmları tek uyarıdır.
function tekille(uyarilar) {
  const sonuc = new Map();
  for (const u of uyarilar) {
    const onceki = sonuc.get(u.baslik);
    if (!onceki) sonuc.set(u.baslik, u);
    else {
      const eski = zamanMs(onceki.zaman) <= zamanMs(u.zaman) ? onceki : u;
      sonuc.set(u.baslik, { ...eski, teknik: `${onceki.teknik}\n\n${u.teknik}` });
    }
  }
  return [...sonuc.values()];
}

const BOLUM_ADLARI = {
  kosular: 'koşular', alarmlar: 'alarmlar', markalar: 'markalar', istasyonlar: 'istasyon değişimleri',
  kullanim: 'kullanım', haber: 'haberler', yayin: 'uygulama verisi',
};

function okunamayanUyarisi(okunamayan, eskiVeri, hata, simdi) {
  const adlar = okunamayan.map((ad) => {
    const okunan = BOLUM_ADLARI[ad] || ad;
    return ad in eskiVeri ? `${okunan} (${onceMetni(eskiVeri[ad], simdi)} okunan veri gösteriliyor)` : okunan;
  });
  return {
    id: 'okunamadi',
    seviye: 'takip',
    anahtar: null,
    baslik: okunamayan.length === Object.keys(BOLUM_ADLARI).length ? 'Bağlantı yok' : 'Bazı bilgiler okunamadı',
    etki: `Okunamadı: ${adlar.join(', ')}. Uygulamada sorun olduğu anlamına gelmez.`,
    adimlar: ['İnternet bağlantını kontrol et.', 'Sağ üstteki yenile düğmesine bas.', 'Bir saat sonra da okunamazsa Claude’a yaz.'],
    teknik: hata ?? '',
  };
}

function markaUyarisi(kart, simdi) {
  const [uyari] = [...kart.uyarilar].sort((a, b) => Number(b.ton === 'kotu') - Number(a.ton === 'kotu'));
  const eski = !kart.konum && kart.yas !== null && kart.yas > BAYAT_SAAT;
  const acil = kart.ton === 'kotu' || eski;
  return {
    id: `marka-${kart.marka}`,
    anahtar: `marka:${kart.marka}`,
    seviye: acil ? 'acil' : 'takip',
    baslik: `${kart.marka}: ${(eski ? kart.uyarilar.find((u) => u.metin.includes('doğrulanmadı')) ?? uyari : uyari).metin}`,
    etki: eski ? 'Bu markanın fiyatları uygulamada gizlenmeye başlıyor.' : 'Bu markanın bazı istasyonlarında bilgi eksik ya da eski.',
    adimlar: acil ? BILDIR : bekle(simdi),
    teknik: kart.uyarilar.map((u) => u.metin).join('\n'),
  };
}

function yayinUyarisi(yayin, simdi) {
  const ortak = { id: 'yayin', anahtar: 'yayin:veri', adimlar: BILDIR, teknik: '' };
  if (yayin.yok) {
    return { ...ortak, seviye: 'acil', baslik: 'Uygulamanın fiyat dosyası yayında yok', etki: 'Uygulama yeni fiyatları alamıyor.' };
  }
  const seviye = yayin.ton === 'kotu' ? 'acil' : 'takip';
  if (yayin.yas === null || yayin.yas > KOSU_GECIKTI_SAAT) {
    return {
      ...ortak,
      seviye,
      baslik: yayin.yas === null ? 'Uygulamanın fiyat dosyasında tarih yok' : `Uygulamanın fiyat dosyası ${onceMetni(yayin.olusturma, simdi)} yenilendi`,
      etki: 'Kullanıcılar o saatteki fiyatları görüyor.',
      adimlar: seviye === 'acil' ? BILDIR : bekle(simdi),
    };
  }
  if (yayin.ilSayisi < YAYIN_MIN_IL) {
    return { ...ortak, seviye, baslik: `Uygulamanın fiyat dosyasında yalnız ${yayin.ilSayisi} il var`, etki: 'Eksik illerde fiyat görünmüyor.' };
  }
  const [, anahtar, baslik, etki] = YAYIN_ALARMLARI['Bildirim kararı verilemedi'];
  return { ...ortak, seviye, anahtar, baslik, etki, adimlar: bekle(simdi) };
}

function digerUyarisi(kosu, kosular, simdi) {
  const ortak = { id: `kosu-${kosu.bot}`, anahtar: `bot:${kosu.bot}`, bot: kosu.bot, zaman: kosu.baslangic, teknik: `${kosu.bot}: ${kosu.durum ?? 'kayıt yok'}` };
  if (kosu.durum && kosuTonu(kosu.durum) === 'kotu') return { ...ortak, ...botHatasi(kosu.bot, kosular, simdi) };
  const neden = !kosu.durum ? 'hiç kayıt yok'
    : kosu.gecikti ? `${suredir(kosu.yas)} güncellenmedi`
      : `son güncelleme ${durumAdi(kosu.durum).toLocaleLowerCase('tr')}`;
  return {
    ...ortak,
    seviye: 'takip',
    baslik: `${kosu.ad}: ${neden}`,
    etki: 'Fiyatlar doğru görünüyor.',
    adimlar: bekle(simdi, { bot: kosu.bot, sinir: 'O zamandan sonra da buradaysa' }),
  };
}

// Panelin kendi hesapları. Aynı sorunu bir alarm zaten anlatıyorsa eklenmez.
function hesaplananlar({
  alarmlar, kosular, fiyatKosusu, markalar, diger, sonHaber, yayin, gonderim, okunamayan, eskiVeri, hata,
}, simdi) {
  const sonuc = [];
  const veriYok = (ad) => okunamayan.includes(ad) && !(ad in eskiVeri);
  const alarmVar = (kaynak, baslik = '') => alarmlar.some((a) => a.source === kaynak && (a.title ?? '').startsWith(baslik));
  const botUyarisiVar = (bot) => alarmVar(`bot:${bot}`) || sonuc.some((u) => u.bot === bot);
  if (okunamayan.length) sonuc.push(okunamayanUyarisi(okunamayan, eskiVeri, hata, simdi));

  if (!veriYok('kosular')) {
    const { yas, yasTonu } = fiyatKosusu;
    if (yasTonu !== 'iyi' && !alarmVar('bekci')) {
      sonuc.push({
        id: 'fiyat-kosusu',
        anahtar: 'fiyat-kosusu',
        seviye: yasTonu === 'kotu' ? 'acil' : 'takip',
        baslik: yas === null ? 'Hiç fiyat kontrolü kaydı yok' : `Fiyatlar en son ${sureMetni(yas)} önce kontrol edildi`,
        etki: yasTonu === 'kotu' ? 'Uygulamada fiyatların yanında “bayat” yazmaya başladı.' : 'En az bir kontrol kaçtı. Fiyatlar hâlâ güncel sayılıyor.',
        adimlar: yasTonu === 'kotu' ? BILDIR : bekle(simdi),
        teknik: '',
      });
    }
    for (const bot of fiyatKosusu.botlar) {
      if (alarmVar(`bot:${bot.bot}`)) continue;
      const teknik = `${bot.bot}: ${bot.durum}${bot.ozet ? `\n${bot.ozet}` : ''}`;
      const ortak = { id: `kosu-${bot.bot}`, anahtar: `bot:${bot.bot}`, bot: bot.bot, zaman: bot.baslangic, teknik };
      if (kosuTonu(bot.durum) === 'kotu' || (bot.gecikti && yasTonu === 'iyi')) {
        sonuc.push({ ...ortak, ...botHatasi(bot.bot, kosular, simdi) });
      } else if (bot.durum === 'skipped') {
        sonuc.push({
          ...ortak,
          seviye: 'takip',
          baslik: `${bot.ad}: son fiyat kontrolü atlandı`,
          etki: 'Kullanıcılar önceki fiyatı görüyor.',
          adimlar: bekle(simdi),
        });
      } else if (kosuTonu(bot.durum) === 'uyari') {
        sonuc.push({ ...ortak, anahtar: `${ortak.anahtar}:kismi`, ...kismiVeri(bot.bot, bot.gelen, bot.toplam, simdi) });
      }
    }
    for (const kosu of diger) {
      if (kosu.ton !== 'iyi' && !alarmVar(`bot:${kosu.bot}`)) sonuc.push(digerUyarisi(kosu, kosular, simdi));
    }
    if (gonderim?.ton === 'kotu' && !alarmVar('yayin', 'Bildirim gönderimi')) {
      sonuc.push({
        id: 'gonderim',
        anahtar: 'yayin:gonderim',
        seviye: 'takip',
        baslik: 'Son bildirim herkese ulaşmamış olabilir',
        etki: gonderim.kabul === null ? 'Kaç bildirimin gittiği bilinmiyor.' : `Google ${sayiMetni(gonderim.adet)} mesajdan ${sayiMetni(gonderim.kabul)} tanesini kabul etti.`,
        adimlar: bekle(simdi),
        zaman: gonderim.zaman,
        teknik: BILDIRIM_KOSUSU,
      });
    }
  }
  for (const kart of markalar) {
    if (!kart.uyarilar.length) continue;
    const uyari = markaUyarisi(kart, simdi);
    // Fiyatı eskiten bot zaten listedeyse aynı sorun ikinci kez yazılmaz.
    const yalnizEski = kart.uyarilar.every((u) => u.metin.includes('doğrulanmadı'));
    const anlatildi = alarmVar('ops_report', `${kart.marka}:`)
      || (yalnizEski && FIYAT_BOTLARI.some((bot) => botAdi(bot).includes(kart.marka) && botUyarisiVar(bot)));
    if (uyari.seviye === 'acil' || !anlatildi) sonuc.push(uyari);
  }
  const haberYasi = saatOnce(sonHaber, simdi);
  if (!veriYok('haber') && (haberYasi === null || haberYasi > HABER_BAYAT_SAAT) && !botUyarisiVar('news_bot.py')) {
    sonuc.push({
      id: 'haber',
      anahtar: 'bot:news_bot.py',
      seviye: 'takip',
      baslik: haberYasi === null ? 'Hiç haber yok' : `${suredir(haberYasi)} yeni haber yok`,
      etki: 'Fiyatlar doğru görünüyor. Yalnız “zam bekleniyor” bildirimi gelmeyebilir.',
      adimlar: bekle(simdi, { bot: 'news_bot.py' }),
      teknik: '',
    });
  }
  if (yayin && yayin.ton !== 'iyi' && !(yayin.akis === null && alarmVar('yayin', 'Bildirim kararı'))) {
    sonuc.push(yayinUyarisi(yayin, simdi));
  }
  return sonuc;
}

export function uyarilariTopla(durum, simdi = Date.now()) {
  const cevrilen = tekille(durum.alarmlar.map((a) => alarmiCevir(a, { kosular: durum.kosular, simdi })));
  const hepsi = [...cevrilen, ...hesaplananlar(durum, simdi)];
  const an = (u) => zamanMs(u.zaman) ?? 0;
  return Object.fromEntries(SEVIYELER.map((seviye) => [
    seviye, hepsi.filter((u) => u.seviye === seviye).sort((a, b) => an(b) - an(a)),
  ]));
}

// Genel karar: bilinenler sayılmaz, yoksa ekran aylarca sarı kalır ve yeni bir
// sorun fark edilmez.
export function genelDurum({ acil, takip }) {
  if (acil.length) {
    return { ton: 'kotu', baslik: `${acil.length} sorun seni bekliyor`, alt: 'Ne yapacağın aşağıda adım adım yazıyor.' };
  }
  if (takip.length) {
    return { ton: 'uyari', baslik: 'Acil bir şey yok', alt: `Sistem ${takip.length} konuyu takip ediyor. Gerekirse ne yapacağın aşağıda yazıyor.` };
  }
  return { ton: 'iyi', baslik: 'Her şey yolunda', alt: 'Açık hata yok.' };
}
