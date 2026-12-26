// Yalnızca geliştirmede (`?ornek`, `?ornek=sorun`, `?ornek=okunamadi`, `?ornek=baglanti`): oturum
// açmadan ekranı örnek veriyle göstermek için. Üretim derlemesine girmez.
// Sayılar 21 Aralık 2026 canlı okumasına yakındır. Metinler sistemin gerçekten
// ürettiği kalıplardır: koşu özeti run_all_bots ("<bot> <durum> in <sn>s"),
// alarm başlık ve mesajları ops_report ve run_all_bots'taki gibi.
import { BOLUMLER } from './ozet.js';
import { CEVRIMDISI } from './veri.js';

const SAAT = 36e5;

function kosular(simdi, sorun) {
  // En son planlı koşu: 03:20, 09:20, 15:20, 21:20 UTC (pg_cron); botlar birkaç dakika sonra başlar.
  const d = new Date(simdi);
  const planli = [3, 9, 15, 21]
    .map((s) => Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate(), s, 20))
    .filter((t) => t + 5 * 60e3 < simdi);
  const son = planli.length ? planli[planli.length - 1] : Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate() - 1, 21, 20);
  const botlar = [
    ['po_bot.py', 5178, 38],
    ['epdk_bot.py', 5224, 480],
    ['total_bot.py', 1658, 22],
    ['aytemiz_bot.py', 1852, 64],
    ['tp_bot.py', 424, 17],
  ];
  const satirlar = [];
  let id = 1;
  for (const [bot, kayit, sure] of botlar) {
    for (let i = 0; i < 8; i += 1) {
      const basla = son - i * 6 * SAAT + 5 * 60e3;
      let status = 'success';
      if (sorun && bot === 'tp_bot.py' && i === 0) status = 'failed';
      if (sorun && bot === 'epdk_bot.py' && i < 2) status = 'degraded';
      if (bot === 'aytemiz_bot.py' && i === 5) status = 'timeout';
      satirlar.push({
        id: id++,
        bot_name: bot,
        status,
        started_at: new Date(basla).toISOString(),
        created_at: new Date(basla + sure * 1e3).toISOString(),
        duration_seconds: sure,
        records_written: status === 'failed' ? 0 : kayit,
        targets_ok: bot === 'epdk_bot.py' ? (status === 'degraded' ? 157 : 164) : null,
        targets_total: bot === 'epdk_bot.py' ? 164 : null,
        // run_all_bots.py'nin özet kalıpları.
        summary: status === 'timeout' ? `${bot} timed out after ${sure.toFixed(0)}s` : `${bot} ${status} in ${sure.toFixed(1)}s`,
      });
    }
  }
  const haberBaslangic = sorun ? simdi - 74 * SAAT : simdi - 3.2 * SAAT;
  satirlar.push({ id: id++, bot_name: 'news_bot.py', status: sorun ? 'failed' : 'success', started_at: new Date(haberBaslangic).toISOString() });
  // Son pazar 01:40 UTC civarı haftalık istasyon koşusu; sorunlu günde Shell'inki 10 gün önce.
  const pazar = simdi - (new Date(simdi).getUTCDay() * 24 + 2) * SAAT;
  for (const bot of ['po_station_bot.py', 'opet_station_bot.py', 'shell_station_bot.py', 'total_station_bot.py',
    'aytemiz_station_bot.py', 'tp_station_bot.py']) {
    const basla = sorun && bot === 'shell_station_bot.py' ? simdi - 10 * 24 * SAAT : pazar;
    satirlar.push({ id: id++, bot_name: bot, status: 'success', started_at: new Date(basla).toISOString() });
  }
  // yayin_alarmi.gonderimi_kaydet; sorunlu günde Google mesajların bir kısmını reddetti.
  for (const gun of [2, 5]) {
    const hatali = sorun && gun === 2;
    satirlar.push({
      id: id++, bot_name: 'bildirim.py', status: hatali ? 'failed' : 'success', targets_ok: hatali ? 79 : 81, targets_total: 81,
      started_at: new Date(simdi - gun * 24 * SAAT).toISOString(),
    });
  }
  return satirlar;
}

function markalar(simdi, sorun) {
  const dogrulama = new Date(simdi - 2.1 * SAAT).toISOString();
  return {
    'Petrol Ofisi': { istasyon: 2589, sonDogrulama: dogrulama, yakitlar: { 'Kursunsuz 95': 2589, Motorin: 2589, LPG: 2589 } },
    Opet: { istasyon: 1286, sonDogrulama: dogrulama, yakitlar: { 'Kursunsuz 95': sorun ? 1104 : 1280, Motorin: sorun ? 1102 : 1281, LPG: 0 } },
    Shell: { istasyon: 1326, sonDogrulama: dogrulama, yakitlar: { 'Kursunsuz 95': 1322, Motorin: 1322, LPG: 0 } },
    TotalEnergies: { istasyon: 829, sonDogrulama: dogrulama, yakitlar: { 'Kursunsuz 95': 829, Motorin: 829, LPG: 0 } },
    Aytemiz: { istasyon: 926, sonDogrulama: dogrulama, yakitlar: { 'Kursunsuz 95': 921, Motorin: 921, LPG: 0 } },
    'Türkiye Petrolleri': {
      istasyon: 212,
      sonDogrulama: sorun ? new Date(simdi - 26 * SAAT).toISOString() : dogrulama,
      yakitlar: { 'Kursunsuz 95': 212, Motorin: 212, LPG: 0 },
    },
  };
}

function alarmlar(simdi, sorun) {
  if (!sorun) return [];
  return [
    {
      id: 1,
      severity: 'error',
      source: 'bot:tp_bot.py',
      title: 'tp_bot.py failed',
      message: 'tp_bot.py 2 denemeden sonra başarısız oldu.',
      status: 'open',
      created_at: new Date(simdi - 1.2 * SAAT).toISOString(),
    },
    {
      id: 2,
      severity: 'warning',
      source: 'ops_report',
      title: 'Opet: Kursunsuz 95 çoğu istasyonda gösterilmiyor',
      message: 'Opet: Kursunsuz 95 price shown on too few stations (1104/1286, 85.8% < 90%)',
      status: 'open',
      created_at: new Date(simdi - 1.1 * SAAT).toISOString(),
    },
  ];
}

// tur: boş = sağlıklı gün; 'sorun' = başarısız bot, eksik kapsam, eski haber,
// duran istasyon botu, bildirim akışı olmayan eski uygulama verisi;
// 'okunamadi' = markalar bölümü okunamadı; 'baglanti' = hiçbir bölüm
// okunamadı (çevrimdışı).
export function ornekYuk(simdi, tur) {
  if (tur === 'baglanti') {
    return { veri: {}, hatalar: BOLUMLER.map((bolum) => ({ bolum, mesaj: CEVRIMDISI })), okunma: simdi };
  }
  const sorun = tur === 'sorun';
  const okunamadi = tur === 'okunamadi';
  const surum = (v, n) => Array.from({ length: n }, () => ({ app_version: v }));
  return {
    veri: {
      kosular: kosular(simdi, sorun),
      alarmlar: alarmlar(simdi, sorun),
      ...(okunamadi ? {} : { markalar: markalar(simdi, sorun) }),
      istasyonlar: sorun ? [
        ...Array.from({ length: 51 }, (_, i) => ({
          id: `g${i}`, marka: 'Opet', isim: `ÖRNEK İSTASYON ${i + 1}`, il: 'ANKARA', ilce: 'ÇANKAYA', listede_yok_ilk: null, kapanma_tarihi: new Date(simdi - 48 * SAAT).toISOString(),
        })),
        { id: 'a', marka: 'Petrol Ofisi', isim: 'ÖRNEK PETROL', il: 'BOLU', ilce: 'GEREDE', listede_yok_ilk: new Date(simdi - 8 * 24 * SAAT).toISOString(), kapanma_tarihi: new Date(simdi - 24 * SAAT).toISOString() },
        { id: 'b', marka: 'Shell', isim: 'ÖRNEK AKARYAKIT', il: 'KONYA', ilce: null, listede_yok_ilk: new Date(simdi - 24 * SAAT).toISOString(), kapanma_tarihi: null },
      ] : [],
      kullanim: {
        sayim: { simdi: 2, gun: 9, hafta: 18, ay: 93, yeniHafta: 4 },
        surumler: [...surum('1.0.7', 61), ...surum('1.0.6', 19), ...surum('1.0.5', 9), ...surum('1.0.4', 4)],
        kesildi: false,
      },
      haber: { sonHaber: new Date(simdi - (sorun ? 74 : 3.2) * SAAT).toISOString(), gunluk: sorun ? 0 : 9 },
      yayin: { olusturma: new Date(simdi - (sorun ? 20 : 1.6) * SAAT).toISOString(), ilSayisi: 81, akis: sorun ? null : { toplam: 4, gonderilen: 0 } },
    },
    hatalar: okunamadi ? [{ bolum: 'markalar', mesaj: 'canceling statement due to statement timeout' }] : [],
    okunma: simdi,
  };
}
