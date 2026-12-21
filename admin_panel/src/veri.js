// Canlı veritabanından salt okuma. Telefon için sayımlar sunucuda yapılır
// (count + head): eski panel 17 bin fiyat ve 8 bin istasyon satırını tek tek
// indiriyordu, mobil bağlantıda megabaytlarca veri demekti.
import {
  DIGER_BOTLAR, FIYAT_BOTLARI, GECMIS_KOSU_SAYISI, MARKALAR, YAKITLAR,
} from './ozet.js';

// RLS'in anon rolüne açtığı görünürlük durumları (ops_report.USER_VISIBLE_STATUSES).
const GORUNUR_DURUMLAR = '(visible,low_priority)';
// Uygulamanın fiyat olarak gösterdiği durumlar; boş durum `fresh` sayılır
// (ops_report._is_shown, FuelPrice.fromJson).
const GOSTERILEN_FIYAT = 'price_status.in.(fresh,stale),price_status.is.null';

const GUN_MS = 864e5;

function sayi(sonuc) {
  if (sonuc.error) throw sonuc.error;
  return sonuc.count ?? 0;
}

function satirlar(sonuc) {
  if (sonuc.error) throw sonuc.error;
  return sonuc.data || [];
}

async function markaSayimi(supabase, marka) {
  const istasyon = () => supabase
    .from('istasyonlar')
    .select('id', { count: 'exact', head: true })
    .eq('marka', marka)
    .eq('aktif', true);
  const fiyat = (secim, secenek) => supabase
    .from('fiyatlar')
    .select(secim, secenek)
    .eq('istasyonlar.marka', marka)
    .eq('istasyonlar.aktif', true);

  const [aktif, gorunur, sonDogrulama, ...yakitlar] = await Promise.all([
    istasyon(),
    istasyon().filter('visibility_status', 'in', GORUNUR_DURUMLAR),
    fiyat('son_dogrulama, istasyonlar!inner(marka, aktif)')
      .not('son_dogrulama', 'is', null)
      .order('son_dogrulama', { ascending: false })
      .limit(1),
    ...YAKITLAR.map((yakit) => fiyat('id, istasyonlar!inner(marka, aktif)', { count: 'exact', head: true })
      .eq('yakit_tipi', yakit)
      .or(GOSTERILEN_FIYAT)),
  ]);
  return {
    aktif: sayi(aktif),
    gorunur: sayi(gorunur),
    sonDogrulama: satirlar(sonDogrulama)[0]?.son_dogrulama ?? null,
    yakitlar: Object.fromEntries(YAKITLAR.map((yakit, i) => [yakit, sayi(yakitlar[i])])),
  };
}

async function kullanimSayimi(supabase, simdi) {
  const once = (ms) => new Date(simdi - ms).toISOString();
  const cihaz = () => supabase.from('app_heartbeats').select('install_id', { count: 'exact', head: true });
  const [anlik, gun, hafta, ay, yeniHafta, surumler] = await Promise.all([
    cihaz().gte('last_seen', once(15 * 60e3)),
    cihaz().gte('last_seen', once(GUN_MS)),
    cihaz().gte('last_seen', once(7 * GUN_MS)),
    cihaz().gte('last_seen', once(30 * GUN_MS)),
    cihaz().gte('first_seen', once(7 * GUN_MS)),
    supabase.from('app_heartbeats').select('app_version').gte('last_seen', once(30 * GUN_MS)).limit(5000),
  ]);
  return {
    sayim: { simdi: sayi(anlik), gun: sayi(gun), hafta: sayi(hafta), ay: sayi(ay), yeniHafta: sayi(yeniHafta) },
    surumler: satirlar(surumler),
  };
}

const KOSU_ALANLARI = 'id, bot_name, run_mode, status, started_at, duration_seconds, records_written, '
  + 'targets_ok, targets_total, summary, created_at';

function kosuSorgusu(supabase, bot, adet) {
  return supabase
    .from('bot_runs')
    .select(KOSU_ALANLARI)
    .eq('bot_name', bot)
    .order('created_at', { ascending: false })
    .limit(adet);
}

export async function adminMi(supabase, eposta) {
  const sonuc = await supabase.from('admin_emails').select('email').eq('email', eposta).limit(1);
  return satirlar(sonuc).length > 0;
}

// Her bölüm ayrı yüklenir: biri okunamazsa diğerleri yine görünür.
export async function durumuYukle(supabase, simdi = Date.now()) {
  const bolumler = {
    // Her bot kendi sorgusuyla okunur. Tek bir "son N koşu" sorgusunda
    // çalışmayı bırakan bot öbürlerinin koşuları altında listeden sessizce
    // düşerdi; haftalık istasyon koşusu da günlük koşuların altında kalırdı.
    kosular: async () => {
      const sonuclar = await Promise.all([
        ...FIYAT_BOTLARI.map((bot) => kosuSorgusu(supabase, bot, GECMIS_KOSU_SAYISI)),
        ...DIGER_BOTLAR.map((bot) => kosuSorgusu(supabase, bot, 1)),
      ]);
      return sonuclar.flatMap(satirlar);
    },
    alarmlar: () => supabase
      .from('system_alerts')
      .select('id, severity, source, title, message, status, created_at')
      .eq('status', 'open')
      .order('created_at', { ascending: false })
      .limit(100)
      .then(satirlar),
    markalar: async () => {
      const sayimlar = await Promise.all(MARKALAR.map((marka) => markaSayimi(supabase, marka)));
      return Object.fromEntries(MARKALAR.map((marka, i) => [marka, sayimlar[i]]));
    },
    kullanim: () => kullanimSayimi(supabase, simdi),
    haber: async () => {
      const [son, gun] = await Promise.all([
        supabase.from('haberler').select('tarih').order('tarih', { ascending: false }).limit(1),
        supabase.from('haberler').select('id', { count: 'exact', head: true })
          .gte('tarih', new Date(simdi - GUN_MS).toISOString()),
      ]);
      return { sonHaber: satirlar(son)[0]?.tarih ?? null, gunluk: sayi(gun) };
    },
  };
  const adlar = Object.keys(bolumler);
  const sonuclar = await Promise.allSettled(adlar.map((ad) => bolumler[ad]()));
  const veri = {};
  const hatalar = [];
  sonuclar.forEach((sonuc, i) => {
    if (sonuc.status === 'fulfilled') veri[adlar[i]] = sonuc.value;
    else hatalar.push({ bolum: adlar[i], mesaj: sonuc.reason?.message || String(sonuc.reason) });
  });
  return { veri, hatalar, okunma: simdi };
}
