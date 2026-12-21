// Yalnızca geliştirmede (`?ornek`, `?ornek=sorun`): oturum açmadan ekranı örnek
// veriyle göstermek için. Sayılar 21 Aralık 2026 canlı okumasına yakındır
// (Fullet-plan/kapi/F9/sorgu_dogrulama_cikti.txt). Üretim derlemesine girmez.
const SAAT = 36e5;

function kosular(simdi, sorun) {
  // En son planlı koşu: 03:20, 09:20, 15:20, 21:20 UTC; GitHub ~25 dk geç başlatır.
  const d = new Date(simdi);
  const planli = [3, 9, 15, 21]
    .map((s) => Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate(), s, 20))
    .filter((t) => t + 25 * 60e3 < simdi);
  const son = planli.length ? planli[planli.length - 1] : Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate() - 1, 21, 20);
  const botlar = [
    ['po_bot.py', 5178, 38],
    ['opet_bot.py', 2572, 51],
    ['total_bot.py', 1658, 22],
    ['aytemiz_bot.py', 1852, 64],
    ['tp_bot.py', 424, 17],
  ];
  const satirlar = [];
  let id = 1;
  for (const [bot, kayit, sure] of botlar) {
    for (let i = 0; i < 8; i += 1) {
      const basla = son - i * 6 * SAAT + 25 * 60e3;
      let status = 'success';
      let summary = null;
      if (sorun && bot === 'tp_bot.py' && i === 0) {
        status = 'failed';
        summary = 'HTTP 503: tp.com.tr/fiyatlar yanıt vermedi (3 deneme)';
      }
      if (sorun && bot === 'opet_bot.py' && i < 2) {
        status = 'degraded';
        summary = '81 ilden 74 il okundu';
      }
      if (bot === 'aytemiz_bot.py' && i === 5) status = 'timeout';
      satirlar.push({
        id: id++,
        bot_name: bot,
        status,
        started_at: new Date(basla).toISOString(),
        created_at: new Date(basla + sure * 1e3).toISOString(),
        duration_seconds: sure,
        records_written: status === 'failed' ? 0 : kayit,
        targets_ok: bot === 'opet_bot.py' ? (status === 'degraded' ? 74 : 81) : null,
        targets_total: bot === 'opet_bot.py' ? 81 : null,
        summary,
      });
    }
  }
  const haberBaslangic = sorun ? simdi - 74 * SAAT : simdi - 3.2 * SAAT;
  satirlar.push({ id: id++, bot_name: 'news_bot.py', status: sorun ? 'failed' : 'success', started_at: new Date(haberBaslangic).toISOString() });
  const pazar = simdi - (((new Date(simdi).getUTCDay() + 7) % 7) * 24 + 2) * SAAT;
  for (const bot of ['po_station_bot.py', 'opet_station_bot.py', 'shell_station_bot.py', 'total_station_bot.py',
    'aytemiz_station_bot.py', 'tp_station_bot.py']) {
    satirlar.push({ id: id++, bot_name: bot, status: 'success', started_at: new Date(pazar).toISOString() });
  }
  return satirlar;
}

function markalar(simdi, sorun) {
  const dogrulama = new Date(simdi - 2.1 * SAAT).toISOString();
  return {
    'Petrol Ofisi': { aktif: 2589, gorunur: 2589, sonDogrulama: dogrulama, yakitlar: { 'Kursunsuz 95': 2589, Motorin: 2589, LPG: 2589 } },
    Opet: { aktif: 1286, gorunur: 1286, sonDogrulama: dogrulama, yakitlar: { 'Kursunsuz 95': sorun ? 1104 : 1280, Motorin: sorun ? 1102 : 1281, LPG: 0 } },
    Shell: { aktif: 1326, gorunur: 1326, sonDogrulama: null, yakitlar: { 'Kursunsuz 95': 0, Motorin: 0, LPG: 0 } },
    TotalEnergies: { aktif: 829, gorunur: 829, sonDogrulama: dogrulama, yakitlar: { 'Kursunsuz 95': 829, Motorin: 829, LPG: 0 } },
    Aytemiz: { aktif: 926, gorunur: 921, sonDogrulama: dogrulama, yakitlar: { 'Kursunsuz 95': 921, Motorin: 921, LPG: 0 } },
    'Türkiye Petrolleri': {
      aktif: 212,
      gorunur: 212,
      sonDogrulama: sorun ? new Date(simdi - 26 * SAAT).toISOString() : dogrulama,
      yakitlar: { 'Kursunsuz 95': 212, Motorin: 212, LPG: 0 },
    },
  };
}

function alarmlar(simdi, sorun) {
  const liste = [{
    id: 1,
    severity: 'warning',
    source: 'ops_report',
    title: 'Aytemiz: 5 istasyon görünmüyor',
    message: '926 aktif istasyonun 5\'i visibility_status=hidden. Kaynakta adres eşleşmedi.',
    status: 'open',
    created_at: new Date(simdi - 30 * SAAT).toISOString(),
  }];
  if (sorun) {
    liste.push({
      id: 2,
      severity: 'error',
      source: 'bot:tp_bot.py',
      title: 'tp_bot.py başarısız',
      message: 'HTTP 503: tp.com.tr/fiyatlar yanıt vermedi (3 deneme). Çıkış kodu 1.',
      status: 'open',
      created_at: new Date(simdi - 1.2 * SAAT).toISOString(),
    });
  }
  return liste;
}

// tur: boş = sağlıklı gün; 'sorun' = başarısız bot, eksik kapsam, eski haber;
// 'okunamadi' = markalar bölümü okunamadı.
export function ornekYuk(simdi, tur) {
  const sorun = tur === 'sorun';
  const okunamadi = tur === 'okunamadi';
  const surum = (v, n) => Array.from({ length: n }, () => ({ app_version: v }));
  return {
    veri: {
      kosular: kosular(simdi, sorun),
      alarmlar: alarmlar(simdi, sorun),
      ...(okunamadi ? {} : { markalar: markalar(simdi, sorun) }),
      kullanim: {
        sayim: { simdi: 2, gun: 9, hafta: 18, ay: 93, yeniHafta: 4 },
        surumler: [...surum('1.0.7', 61), ...surum('1.0.6', 19), ...surum('1.0.5', 9), ...surum('1.0.4', 4)],
      },
      haber: { sonHaber: new Date(simdi - (sorun ? 74 : 3.2) * SAAT).toISOString(), gunluk: sorun ? 0 : 9 },
    },
    hatalar: okunamadi ? [{ bolum: 'markalar', mesaj: 'canceling statement due to statement timeout' }] : [],
    okunma: simdi,
  };
}
