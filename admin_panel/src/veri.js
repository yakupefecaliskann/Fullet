// Canlı veritabanından salt okuma. Telefon için sayımlar sunucuda yapılır
// (count + head): eski panel 17 bin fiyat ve 8 bin istasyon satırını tek tek
// indiriyordu, mobil bağlantıda megabaytlarca veri demekti. Tek istisna sürüm
// dağılımıdır (son 30 günün cihaz satırları, en çok SATIR_TAVANI).
import {
  BOLUMLER, DIGER_BOTLAR, FIYAT_BOTLARI, GECMIS_KOSU_SAYISI, KULLANIM_PENCERELERI, MARKALAR, YAKITLAR,
} from './ozet.js';

// ops_report.USER_VISIBLE_STATUSES: RLS'in istasyon satırlarını gösterdiği durumlar.
export const GORUNUR_DURUMLAR = ['visible', 'low_priority'];
// ops_report.SHOWN_PRICE_STATUSES: uygulamanın fiyat olarak gösterdiği durumlar;
// boş durum `fresh` sayılır (ops_report._is_shown, FuelPrice.fromJson).
export const GOSTERILEN_FIYAT_DURUMLARI = ['fresh', 'stale'];
const GOSTERILEN_FIYAT = `price_status.in.(${GOSTERILEN_FIYAT_DURUMLARI.join(',')}),price_status.is.null`;

// PostgREST'in max_rows ayarı (canlıda 1000): daha büyük limit sessizce kesilir.
export const SATIR_TAVANI = 1000;
// Bir okuma bundan uzun sürerse kesilir; asılı bir istek sonraki yenilemeleri
// durdurmasın (yenileme aynı anda yalnızca bir kez çalışır).
export const OKUMA_ZAMAN_ASIMI_MS = 20e3;

const YETKI_MESAJI = 'Kayıt dönmedi; oturumun yönetici yetkisi düşmüş olabilir.';

function sayi(sonuc) {
  if (sonuc.error) throw sonuc.error;
  return sonuc.count ?? 0;
}

function satirlar(sonuc) {
  if (sonuc.error) throw sonuc.error;
  return sonuc.data || [];
}

// RLS yalnızca aktif ve görünür istasyonları verir (bkz. ozet.MIN_AKTIF_ISTASYON);
// sorgudaki süzgeç ops_report ile aynı tanımı açıkça yazar.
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
  // ops_report gibi: doğrulama izi olmayan satırlarda son_guncelleme'ye düşülür.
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
  const p = KULLANIM_PENCERELERI;
  const [anlik, gun, hafta, ay, yeniHafta, surumler] = await Promise.all([
    cihaz('last_seen', p.simdi.ms),
    cihaz('last_seen', p.gun.ms),
    cihaz('last_seen', p.hafta.ms),
    cihaz('last_seen', p.ay.ms),
    cihaz('first_seen', p.hafta.ms),
    supabase.from('app_heartbeats').select('app_version').gte('last_seen', once(p.ay.ms))
      .limit(SATIR_TAVANI).abortSignal(sinyal),
  ]);
  const surumSatirlari = satirlar(surumler);
  return {
    sayim: { simdi: sayi(anlik), gun: sayi(gun), hafta: sayi(hafta), ay: sayi(ay), yeniHafta: sayi(yeniHafta) },
    surumler: surumSatirlari,
    kesildi: surumSatirlari.length >= SATIR_TAVANI,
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
  const { data, error } = await supabase.rpc('is_fullet_admin');
  if (error) throw error;
  return data === true;
}

// RLS'e takılan sorgu hata vermez, boş döner. Hiçbir botun hiç koşu kaydı yoksa
// bu gerçek bir boşluk değil yetki kaybıdır: yalnızca yöneticiye açık bölümler
// (koşular, alarmlar, kullanım) sıfır değil "okunamadı" sayılır.
export function yetkiBosluguYakala(veri, hatalar) {
  if (!Array.isArray(veri.kosular) || veri.kosular.length) return { veri, hatalar };
  const yalnizYonetici = ['kosular', 'alarmlar', 'kullanim'];
  const kalan = Object.fromEntries(Object.entries(veri).filter(([ad]) => !yalnizYonetici.includes(ad)));
  const ekHatalar = yalnizYonetici
    .filter((ad) => !hatalar.some((h) => h.bolum === ad))
    .map((bolum) => ({ bolum, mesaj: YETKI_MESAJI }));
  return { veri: kalan, hatalar: [...hatalar, ...ekHatalar] };
}

// Her bölüm ayrı yüklenir: biri okunamazsa diğerleri yine görünür.
export async function durumuYukle(supabase, simdi = Date.now()) {
  const sinyal = AbortSignal.timeout(OKUMA_ZAMAN_ASIMI_MS);
  const bolumler = {
    // Her bot kendi sorgusuyla okunur. Tek bir "son N koşu" sorgusunda
    // çalışmayı bırakan bot öbürlerinin koşuları altında listeden sessizce
    // düşerdi; haftalık istasyon koşusu da günlük koşuların altında kalırdı.
    kosular: async () => {
      const sonuclar = await Promise.all([
        ...FIYAT_BOTLARI.map((bot) => kosuSorgusu(supabase, bot, GECMIS_KOSU_SAYISI, sinyal)),
        ...DIGER_BOTLAR.map((bot) => kosuSorgusu(supabase, bot, 1, sinyal)),
      ]);
      return sonuclar.flatMap(satirlar);
    },
    alarmlar: async () => satirlar(await supabase
      .from('system_alerts')
      .select('id, severity, source, title, message, status, created_at')
      .eq('status', 'open')
      .order('created_at', { ascending: false })
      .limit(100)
      .abortSignal(sinyal)),
    markalar: async () => {
      const sayimlar = await Promise.all(MARKALAR.map((marka) => markaSayimi(supabase, marka, sinyal)));
      return Object.fromEntries(MARKALAR.map((marka, i) => [marka, sayimlar[i]]));
    },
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
  };
  const sonuclar = await Promise.allSettled(BOLUMLER.map((ad) => bolumler[ad]()));
  const veri = {};
  const hatalar = [];
  sonuclar.forEach((sonuc, i) => {
    if (sonuc.status === 'fulfilled') veri[BOLUMLER[i]] = sonuc.value;
    else hatalar.push({ bolum: BOLUMLER[i], mesaj: sonuc.reason?.message || String(sonuc.reason) });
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
