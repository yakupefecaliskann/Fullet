// Canlı veritabanından ve aynı sitedeki yayın dosyalarından (yayinOku) salt
// okuma. Telefon için sayımlar sunucuda yapılır (count + head): eski panel 17
// bin fiyat ve 8 bin istasyon satırını tek tek indiriyordu, mobil bağlantıda
// megabaytlarca veri demekti. Tek istisna son 30 günün cihaz satırlarıdır
// (sürüm dağılımı, geri dönenler ve grafik; en çok SATIR_TAVANI).
import {
  BILDIRIM_KOSUSU, BOLUMLER, DIGER_BOTLAR, FIYAT_BOTLARI, GECMIS_KOSU_SAYISI, GOSTERILEN_GONDERIM_SAYISI,
  GRAFIK_GUN, KULLANIM_PENCERELERI, MARKALAR, ONARILAN_GUN, YAKITLAR,
} from './ozet.js';

// models.USER_VISIBLE_STATUSES: RLS'in istasyon satırlarını gösterdiği durumlar.
export const GORUNUR_DURUMLAR = ['visible', 'low_priority'];
// models.SHOWN_PRICE_STATUSES: uygulamanın fiyat olarak gösterdiği durumlar;
// boş durum `fresh` sayılır (models.is_shown_price, FuelPrice.fromJson).
export const GOSTERILEN_FIYAT_DURUMLARI = ['fresh', 'stale'];
const GOSTERILEN_FIYAT = `price_status.in.(${GOSTERILEN_FIYAT_DURUMLARI.join(',')}),price_status.is.null`;

// PostgREST'in max_rows ayarı (canlıda 1000): daha büyük limit sessizce kesilir.
export const SATIR_TAVANI = 1000;
// Bir okuma bundan uzun sürerse kesilir; asılı bir istek sonraki yenilemeleri
// durdurmasın (yenileme aynı anda yalnızca bir kez çalışır).
export const OKUMA_ZAMAN_ASIMI_MS = 20e3;
export const CEVRIMDISI = 'Cihaz çevrimdışı.';

// Supabase ve tarayıcının bilinen İngilizce hataları; bilinmeyen olduğu gibi.
export function okumaHatasiMetni(mesaj) {
  if (/statement timeout|57014/i.test(mesaj)) return 'Veritabanı sorgusu zaman aşımına uğradı.';
  // Yalnızca istemcinin kendi kesmesi (AbortSignal.timeout): sunucunun 504'ü
  // ya da "upstream timeout" mesajı olduğu gibi kalır.
  if (/signal timed out|aborted/i.test(mesaj)) return `Okuma ${OKUMA_ZAMAN_ASIMI_MS / 1e3} sn içinde bitmedi.`;
  if (/failed to fetch|networkerror|load failed|network request failed/i.test(mesaj)) return 'Bağlantı kurulamadı.';
  if (/jwt expired|invalid jwt|refresh token/i.test(mesaj)) return 'Oturumun süresi doldu; yeniden giriş yap.';
  if (/permission denied|42501/i.test(mesaj)) return 'Veritabanı bu okumaya izin vermedi.';
  return mesaj;
}

// kullanim_gunluk migration'ı uygulanana kadar tablo yoktur: grafik görünmez,
// kullanım bölümü okunamadı sayılmaz (PostgREST şema önbelleği ve Postgres kodu).
const TABLO_YOK = new Set(['PGRST205', '42P01']);

const YETKI_MESAJI = 'Kayıt dönmedi; oturumun yönetici yetkisi düşmüş olabilir.';

function sayi(sonuc) {
  if (sonuc.error) throw sonuc.error;
  return sonuc.count ?? 0;
}

function satirlar(sonuc) {
  if (sonuc.error) throw sonuc.error;
  return sonuc.data || [];
}

// Yönetici gizli istasyonları da okur; kullanıcının gördüğünü süzgeç belirler
// (ops_report ile aynı tanım, bkz. ozet.MIN_AKTIF_ISTASYON).
async function markaSayimi(supabase, marka, sinyal) {
  const fiyat = (secim, secenek) => supabase
    .from('fiyatlar')
    .select(secim, secenek)
    .eq('istasyonlar.marka', marka)
    .eq('istasyonlar.aktif', true)
    .in('istasyonlar.visibility_status', GORUNUR_DURUMLAR)
    .abortSignal(sinyal);
  const sonAn = (kolon) => fiyat(`${kolon}, istasyonlar!inner(marka, aktif, visibility_status)`)
    .not(kolon, 'is', null)
    .order(kolon, { ascending: false })
    .limit(1);

  const [istasyon, sonDogrulama, ...yakitlar] = await Promise.all([
    supabase.from('istasyonlar')
      .select('id', { count: 'exact', head: true })
      .eq('marka', marka)
      .eq('aktif', true)
      .in('visibility_status', GORUNUR_DURUMLAR)
      .abortSignal(sinyal),
    sonAn('son_dogrulama'),
    ...YAKITLAR.map((yakit) => fiyat('id, istasyonlar!inner(marka, aktif, visibility_status)', { count: 'exact', head: true })
      .eq('yakit_tipi', yakit)
      .or(GOSTERILEN_FIYAT)),
  ]);
  // Hiçbir satırda doğrulama izi yoksa son_guncelleme'ye düşülür (ops_report
  // satır başına düşer; canlıda son_dogrulama varsayılanı NOW(), fark doğmaz).
  let an = satirlar(sonDogrulama)[0]?.son_dogrulama ?? null;
  if (an === null) an = satirlar(await sonAn('son_guncelleme'))[0]?.son_guncelleme ?? null;
  return {
    istasyon: sayi(istasyon),
    sonDogrulama: an,
    yakitlar: Object.fromEntries(YAKITLAR.map((yakit, i) => [yakit, sayi(yakitlar[i])])),
  };
}

async function kullanimSayimi(supabase, simdi, sinyal) {
  const once = (ms) => new Date(simdi - ms).toISOString();
  const cihaz = (kolon, ms) => supabase.from('app_heartbeats')
    .select('install_id', { count: 'exact', head: true })
    .gte(kolon, once(ms))
    .abortSignal(sinyal);
  const pencere = KULLANIM_PENCERELERI;
  const [anlik, gun, hafta, ay, yeniHafta, cihazSonucu, gunlukSonucu] = await Promise.all([
    cihaz('last_seen', pencere.simdi.ms),
    cihaz('last_seen', pencere.gun.ms),
    cihaz('last_seen', pencere.hafta.ms),
    cihaz('last_seen', pencere.ay.ms),
    cihaz('first_seen', pencere.hafta.ms),
    supabase.from('app_heartbeats').select('app_version, first_seen, last_seen, heartbeat_count')
      .gte('last_seen', once(pencere.ay.ms))
      .order('last_seen', { ascending: false })
      .limit(SATIR_TAVANI).abortSignal(sinyal),
    supabase.from('kullanim_gunluk').select('gun, etkin')
      .order('gun', { ascending: false }).limit(GRAFIK_GUN).abortSignal(sinyal),
  ]);
  const cihazlar = satirlar(cihazSonucu);
  return {
    sayim: { simdi: sayi(anlik), gun: sayi(gun), hafta: sayi(hafta), ay: sayi(ay), yeniHafta: sayi(yeniHafta) },
    cihazlar,
    gunluk: TABLO_YOK.has(gunlukSonucu.error?.code) ? null : satirlar(gunlukSonucu),
    kesildi: cihazlar.length >= SATIR_TAVANI,
  };
}

const KOSU_ALANLARI = 'id, bot_name, status, started_at, duration_seconds, records_written, '
  + 'targets_ok, targets_total, summary, created_at';

function kosuSorgusu(supabase, bot, adet, sinyal) {
  return supabase
    .from('bot_runs')
    .select(KOSU_ALANLARI)
    .eq('bot_name', bot)
    .order('created_at', { ascending: false })
    .limit(adet)
    .abortSignal(sinyal);
}

// RLS ile aynı kural (büyük/küçük harf duyarsız e-posta), veritabanındaki tek tanımdan.
export async function adminMi(supabase) {
  const { data, error } = await supabase.rpc('is_fullet_admin')
    .abortSignal(AbortSignal.timeout(OKUMA_ZAMAN_ASIMI_MS));
  if (error) throw error;
  return data === true;
}

// RLS'e takılan sorgu hata vermez, boş döner. Hiçbir botun hiç koşu kaydı yoksa
// bu gerçek bir boşluk değil yetki kaybıdır: yalnızca yöneticiye açık bölümler
// (koşular, alarmlar, istasyon değişimleri, kullanım) sıfır değil "okunamadı" sayılır.
export function yetkiBosluguYakala(veri, hatalar) {
  if (!Array.isArray(veri.kosular) || veri.kosular.length) return { veri, hatalar };
  const yalnizYonetici = ['kosular', 'alarmlar', 'istasyonlar', 'kullanim'];
  const kalan = Object.fromEntries(Object.entries(veri).filter(([ad]) => !yalnizYonetici.includes(ad)));
  const ekHatalar = yalnizYonetici
    .filter((ad) => !hatalar.some((h) => h.bolum === ad))
    .map((bolum) => ({ bolum, mesaj: YETKI_MESAJI }));
  return { veri: kalan, hatalar: [...hatalar, ...ekHatalar] };
}

// B8 yayın verisi aynı Pages sitesinde durur: Supabase'e ve oturuma bağlı
// değildir. 404 "yayında yok" (bildirim akışında "karar verilemedi") demektir;
// başka her yanıt okuma hatasıdır. CDN 10 dakikaya kadar eski verebilir.
async function dosyaOku(getir, kok, ad, sinyal) {
  const yanit = await getir(new URL(`veri/v1/${ad}`, kok), { signal: sinyal, cache: 'no-store' });
  if (yanit.status === 404) return null;
  if (!yanit.ok) throw new Error(`${ad}: HTTP ${yanit.status}`);
  try {
    return await yanit.json();
  } catch (hata) {
    // Vite'ın geliştirme sunucusu olmayan dosyaya 200 ile index.html döner.
    if (hata instanceof SyntaxError) throw new Error(`${ad}: yanıt JSON değil`);
    throw hata;
  }
}

export async function yayinOku(getir, kok, sinyal) {
  const [ozet, akis] = await Promise.all([
    dosyaOku(getir, kok, 'ozet.json', sinyal), dosyaOku(getir, kok, 'bildirimler.json', sinyal),
  ]);
  if (!ozet) return { yok: true };
  const bildirimler = akis?.bildirimler;
  return {
    olusturma: ozet.olusturma ?? null,
    ilSayisi: Object.keys(ozet.iller ?? {}).length,
    iller: Object.values(ozet.iller ?? {}).filter((il) => il.ad && il.dosya),
    zamlar: ozet.zam_akisi ?? [],
    beklentiler: ozet.beklentiler ?? [],
    // Akıştaki her kayıt gönderilmiş değildir: Firebase anahtarı yokken "kuru",
    // ilk kurulumda "ilk_kurulum" yazılır (bildirim.py).
    akis: Array.isArray(bildirimler) ? bildirimler : null,
  };
}

// localhost yalnızca Node'daki testler için: orada `location` yoktur.
const SITE_KOKU = new URL(import.meta.env.BASE_URL, globalThis.location?.origin ?? 'http://localhost/');

// Bir ilin fiyatları; `dosya` özetteki yoldur (il/istanbul.json).
export function ilOku(dosya) {
  return dosyaOku(globalThis.fetch, SITE_KOKU, dosya, AbortSignal.timeout(OKUMA_ZAMAN_ASIMI_MS));
}

// Her bölüm ayrı yüklenir: biri okunamazsa diğerleri yine görünür.
export async function durumuYukle(supabase, simdi = Date.now()) {
  // Cihaz çevrimdışıysa istek atılmaz: supabase-js ağ hatasında her okumayı
  // 1, 2 ve 4 sn arayla yeniden dener (çevrimdışı ilk açılışta ~200 istek,
  // 7,6 sn bekleme). 503/520 gibi geçici hatalarda o yeniden deneme kalır.
  if (typeof navigator !== 'undefined' && navigator.onLine === false) {
    return { veri: {}, hatalar: BOLUMLER.map((bolum) => ({ bolum, mesaj: CEVRIMDISI })), okunma: simdi };
  }
  const sinyal = AbortSignal.timeout(OKUMA_ZAMAN_ASIMI_MS);
  const bolumler = {
    // Her bot kendi sorgusuyla okunur. Tek bir "son N koşu" sorgusunda
    // çalışmayı bırakan bot öbürlerinin koşuları altında listeden sessizce
    // düşerdi; haftalık istasyon koşusu da günlük koşuların altında kalırdı.
    kosular: async () => {
      const sonuclar = await Promise.all([
        ...FIYAT_BOTLARI.map((bot) => kosuSorgusu(supabase, bot, GECMIS_KOSU_SAYISI, sinyal)),
        ...DIGER_BOTLAR.map((bot) => kosuSorgusu(supabase, bot, 1, sinyal)),
        kosuSorgusu(supabase, BILDIRIM_KOSUSU, GOSTERILEN_GONDERIM_SAYISI, sinyal),
      ]);
      return sonuclar.flatMap(satirlar);
    },
    // Açık olanlar ve son günlerde kapananlar (Onarıldı listesi).
    alarmlar: async () => {
      const alarm = (durum) => supabase.from('system_alerts')
        .select('id, severity, source, title, message, metadata, status, created_at, resolved_at')
        .eq('status', durum);
      const sonuclar = await Promise.all([
        alarm('open').order('created_at', { ascending: false }).limit(100).abortSignal(sinyal),
        alarm('resolved').gte('resolved_at', new Date(simdi - ONARILAN_GUN * 864e5).toISOString())
          .order('resolved_at', { ascending: false }).limit(100).abortSignal(sinyal),
      ]);
      return sonuclar.flatMap(satirlar);
    },
    markalar: async () => {
      const sayimlar = await Promise.all(MARKALAR.map((marka) => markaSayimi(supabase, marka, sinyal)));
      return Object.fromEntries(MARKALAR.map((marka, i) => [marka, sayimlar[i]]));
    },
    istasyonlar: async () => satirlar(await supabase
      .from('istasyonlar')
      .select('id, marka, isim, il, ilce, listede_yok_ilk, kapanma_tarihi')
      .or('listede_yok_ilk.not.is.null,kapanma_tarihi.not.is.null')
      .order('listede_yok_ilk', { ascending: false })
      .limit(SATIR_TAVANI)
      .abortSignal(sinyal)),
    kullanim: () => kullanimSayimi(supabase, simdi, sinyal),
    haber: async () => {
      const [son, gun] = await Promise.all([
        supabase.from('haberler').select('tarih').order('tarih', { ascending: false }).limit(1).abortSignal(sinyal),
        supabase.from('haberler').select('id', { count: 'exact', head: true })
          .gte('tarih', new Date(simdi - KULLANIM_PENCERELERI.gun.ms).toISOString())
          .abortSignal(sinyal),
      ]);
      return { sonHaber: satirlar(son)[0]?.tarih ?? null, gunluk: sayi(gun) };
    },
    yayin: () => yayinOku(globalThis.fetch, SITE_KOKU, sinyal),
  };
  const sonuclar = await Promise.allSettled(BOLUMLER.map((ad) => bolumler[ad]()));
  const veri = {};
  const hatalar = [];
  sonuclar.forEach((sonuc, i) => {
    if (sonuc.status === 'fulfilled') veri[BOLUMLER[i]] = sonuc.value;
    else hatalar.push({ bolum: BOLUMLER[i], mesaj: okumaHatasiMetni(sonuc.reason?.message || String(sonuc.reason)) });
  });
  return { ...yetkiBosluguYakala(veri, hatalar), okunma: simdi };
}

// Yeni okumayı öncekiyle birleştirir. Okunamayan bölümün önceki verisi
// korunur ve hatasına o verinin okunduğu an (`eski`) yazılır. `okunmalar` her
// bölümün en son okunduğu andır; `okunma` en az bir bölümün okunduğu son an:
// hiçbir bölüm okunamadıysa ilerlemez (ekrandaki "güncellendi" yalan olmasın,
// yenileme de beklemeden yeniden denensin).
export function birlestir(onceki, yeni) {
  const veri = { ...yeni.veri };
  const okunmalar = {};
  for (const ad of Object.keys(yeni.veri)) okunmalar[ad] = yeni.okunma;
  const hatalar = yeni.hatalar.map((hata) => {
    const eskiAn = onceki?.okunmalar?.[hata.bolum];
    if (!eskiAn || onceki.veri[hata.bolum] === undefined) return hata;
    veri[hata.bolum] = onceki.veri[hata.bolum];
    okunmalar[hata.bolum] = eskiAn;
    return { ...hata, eski: eskiAn };
  });
  const hicOkunmadi = Object.keys(yeni.veri).length === 0;
  return {
    veri,
    hatalar,
    okunmalar,
    okunma: hicOkunmadi ? (onceki?.okunma ?? null) : yeni.okunma,
  };
}
