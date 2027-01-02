// Yalnızca geliştirmede (`?ornek`, `?ornek=takip`, `?ornek=sorun`, `?ornek=okunamadi`, `?ornek=baglanti`): oturum
// açmadan ekranı örnek veriyle göstermek için. Üretim derlemesine girmez.
// Sayılar 28 Aralık 2026 canlı okumasına yakındır; cihazlar uydurmadır. Metinler sistemin gerçekten
// ürettiği kalıplardır: koşu özeti run_all_bots ("<bot> <durum> in <sn>s"),
// alarm başlık ve mesajları ops_report ve run_all_bots'taki gibi.
import { BOLUMLER, GRAFIK_GUN } from './ozet.js';
import { CEVRIMDISI } from './veri.js';

const SAAT = 36e5;

function kosular(simdi, sorun, takip) {
  // En son planlı koşu: 03:20, 09:20, 15:20, 21:20 UTC (pg_cron); botlar birkaç dakika sonra başlar.
  const d = new Date(simdi);
  const planli = [3, 9, 15, 21]
    .map((s) => Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate(), s, 20))
    .filter((t) => t + 5 * 60e3 < simdi);
  const son = planli.length ? planli[planli.length - 1] : Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate() - 1, 21, 20);
  const botlar = [
    ['po_bot.py', 5178, 38],
    ['shell_bot.py', 2654, 30],
    ['epdk_bot.py', 2570, 240],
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
      if (sorun && bot === 'tp_bot.py' && i < 3) status = 'failed';
      if (takip && bot === 'total_bot.py' && i === 0) status = 'failed';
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
        targets_ok: bot === 'epdk_bot.py' ? (status === 'degraded' ? 75 : 82) : null,
        targets_total: bot === 'epdk_bot.py' ? 82 : null,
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
    satirlar.push({ id: id++, bot_name: bot, status: bot === 'opet_station_bot.py' ? 'skipped' : 'success', started_at: new Date(basla).toISOString() });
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

function alarmlar(simdi, sorun, takip) {
  const alarm = (id, saat, severity, source, title, message, metadata = {}) => ({
    id, severity, source, title, message, metadata, status: 'open', created_at: new Date(simdi - saat * SAAT).toISOString(),
  });
  const gun = (fark) => new Date(simdi + fark * 24 * SAAT).toISOString().slice(0, 10);
  return [
    alarm(1, 40, 'warning', 'bot:opet_station_bot.py', 'opet_station_bot.py kaynağı kapalı (bilinen arıza)',
      "opet_station_bot.py atlandı: bilinen arıza. Opet API'si GitHub sunucularına 403 dönüyor.", { review_by: gun(49) }),
    alarm(2, 200, 'warning', 'sanity_gate_lpg_orani:TotalEnergies', 'TotalEnergies LPG satır oranı tutarsız',
      "TotalEnergies: 1 kaynak satırında LPG, aynı satırdaki benzine göre imkânsız (oran bandı 0.30-0.85). Bu satırların LPG'si YAZILMADI."),
    ...(sorun || takip ? [
      alarm(3, 1.1, 'warning', 'epdk_lpg', "Shell: EPDK'dan LPG fiyatı gelmedi",
        "Shell LPG'si yenilenemedi (en az 70 bölge gerekli). Son bilinen fiyat en çok 48 saat gösterilir."),
    ] : []),
    ...(takip ? [
      alarm(4, 1.2, 'critical', 'bot:total_bot.py', 'total_bot.py arka arkaya başarısız',
        'total_bot.py son 2 çalışmada hata verdi. Son durum: failed.'),
      alarm(5, 1.2, 'error', 'bot:total_bot.py', 'total_bot.py failed', 'total_bot.py 2 denemeden sonra başarısız oldu.'),
    ] : []),
    ...(sorun ? [
      alarm(6, 1.2, 'critical', 'bot:tp_bot.py', 'tp_bot.py arka arkaya başarısız',
        'tp_bot.py son 3 çalışmada hata verdi. Son durum: failed. Veri güncellemesi durmuş olabilir.'),
      alarm(7, 1.2, 'error', 'bot:tp_bot.py', 'tp_bot.py failed', 'tp_bot.py 2 denemeden sonra başarısız oldu.'),
      alarm(8, 1, 'error', 'yayin', 'Bildirim gönderimi başarısız', 'Bildirim gönderimi düştü ya da süresi doldu.'),
      alarm(9, 1.1, 'warning', 'ops_report', 'Opet: Kursunsuz 95 çoğu istasyonda gösterilmiyor',
        'Opet: Kursunsuz 95 price shown on too few stations (1104/1286, 85.8% < 90%)'),
    ] : []),
    ...[
      [20, 90, 84, 'error', 'yayin', 'Uygulama verisi yayınlanamadı'],
      [21, 60, 54, 'warning', 'epdk_lpg', "Aytemiz: EPDK'dan LPG fiyatı gelmedi"],
      [22, 140, 126, 'critical', 'bot:aytemiz_bot.py', 'aytemiz_bot.py arka arkaya başarısız'],
    ].map(([id, acildi, kapandi, severity, source, title]) => ({
      ...alarm(id, acildi, severity, source, title, ''), status: 'resolved', resolved_at: new Date(simdi - kapandi * SAAT).toISOString(),
    })),
  ];
}

// Son 30 günün cihazları: çoğu bir kez açar, bir kısmı geri döner.
function cihazlar(simdi) {
  return Array.from({ length: 87 }, (_, i) => {
    const ilk = simdi - ((i * i + (i % 4) * 3) % 29) * 24 * SAAT - (i % 9) * SAAT;
    const donen = i % 3 === 0;
    const son = donen ? Math.min(simdi - (i % 11) * 20 * SAAT, simdi) : ilk;
    return {
      app_version: i % 7 === 0 ? '1.1.0' : i % 31 === 0 ? '1.0.5' : '1.0.7',
      first_seen: new Date(ilk).toISOString(),
      last_seen: new Date(Math.max(ilk, son)).toISOString(),
      heartbeat_count: donen ? 6 : 1 + (i % 2),
    };
  });
}

function yayin(simdi, sorun) {
  const once = (saat) => new Date(simdi - saat * SAAT).toISOString();
  const markalari = (fark) => ({ Aytemiz: fark, Opet: fark, 'Petrol Ofisi': fark, Shell: fark, TotalEnergies: fark, 'Türkiye Petrolleri': fark });
  return {
    olusturma: once(sorun ? 14 : 1.6),
    ilSayisi: 81,
    iller: [{ ad: 'Ankara', dosya: 'il/ankara.json' }, { ad: 'İstanbul', dosya: 'il/istanbul.json' }, { ad: 'İzmir', dosya: 'il/izmir.json' }],
    zamlar: [
      { yakit: 'Kursunsuz 95', yon: 'zam', fark: 2.3, zaman: once(117), markalar: markalari(2.3), supheli: false },
      { yakit: 'Motorin', yon: 'zam', fark: 3.2, zaman: once(163), markalar: markalari(3.2), supheli: false },
      { yakit: 'Motorin', yon: 'indirim', fark: -1.15, zaman: once(420), markalar: markalari(-1.15), supheli: false },
    ],
    beklentiler: sorun ? [{ yakit: 'Motorin', yon: 'zam', tutar: 1.8, kaynak_sayisi: 5, karsi_kaynak_sayisi: 1, beklenen_gun: '2027-01-01', durum: 'beklenen' }] : [],
    akis: [
      { kimlik: 'a', tur: 'gerceklesti', baslik: 'Benzine 2,30 TL zam geldi', metin: '5 marka uyguladı.', konu_sayisi: 81, karar: once(48.2), gonderim: 'planlandi' },
      { kimlik: 'b', tur: 'beklenen', baslik: 'Benzine zam bekleniyor', metin: '5 haber kaynağı yazıyor. Kesinleşmedi; uygulanırsa ayrıca bildiririz.', konu_sayisi: 1, karar: once(130), gonderim: 'planlandi' },
      { kimlik: 'c', tur: 'gerceklesti', baslik: 'Motorine 3,20 TL zam geldi', metin: '5 marka uyguladı.', konu_sayisi: 81, karar: once(160), gonderim: 'ilk_kurulum' },
    ],
  };
}

export function ornekIl(simdi) {
  const satirlar = (fiyatlar) => Object.entries(fiyatlar).map(([marka, fiyat]) => ({ marka, fiyat }));
  return {
    olusturma: new Date(simdi - 1.6 * SAAT).toISOString(),
    yakitlar: {
      'Kursunsuz 95': satirlar({ Aytemiz: 77.29, Opet: 77.31, 'Petrol Ofisi': 77.4, Shell: 77.4, TotalEnergies: 77.4, 'Türkiye Petrolleri': 77.07 }),
      Motorin: satirlar({ Aytemiz: 89.18, Opet: 89.19, 'Petrol Ofisi': 89.2, Shell: 89.2, TotalEnergies: 89.2, 'Türkiye Petrolleri': 88.92 }),
      LPG: satirlar({ Aytemiz: 46.71, 'Petrol Ofisi': 46.5, Shell: 47.34 }),
    },
  };
}

// tur: boş = sağlıklı gün (yalnız bilinen konular); 'takip' = kendiliğinden
// düzelecek uyarılar; 'sorun' = üç koşudur gelmeyen marka, düşen gönderim, eksik
// kapsam, eski haber, duran istasyon botu;
// 'okunamadi' = markalar bölümü okunamadı; 'baglanti' = hiçbir bölüm
// okunamadı (çevrimdışı).
export function ornekYuk(simdi, tur) {
  if (tur === 'baglanti') {
    return { veri: {}, hatalar: BOLUMLER.map((bolum) => ({ bolum, mesaj: CEVRIMDISI })), okunma: simdi };
  }
  const sorun = tur === 'sorun';
  const takip = tur === 'takip';
  const okunamadi = tur === 'okunamadi';
  return {
    veri: {
      kosular: kosular(simdi, sorun, takip),
      alarmlar: alarmlar(simdi, sorun, takip),
      ...(okunamadi ? {} : { markalar: markalar(simdi, sorun) }),
      istasyonlar: sorun ? [
        ...Array.from({ length: 51 }, (_, i) => ({
          id: `g${i}`, marka: 'Opet', isim: `ÖRNEK İSTASYON ${i + 1}`, il: 'ANKARA', ilce: 'ÇANKAYA', listede_yok_ilk: null, kapanma_tarihi: new Date(simdi - 48 * SAAT).toISOString(),
        })),
        { id: 'a', marka: 'Petrol Ofisi', isim: 'ÖRNEK PETROL', il: 'BOLU', ilce: 'GEREDE', listede_yok_ilk: new Date(simdi - 8 * 24 * SAAT).toISOString(), kapanma_tarihi: new Date(simdi - 24 * SAAT).toISOString() },
        { id: 'b', marka: 'Shell', isim: 'ÖRNEK AKARYAKIT', il: 'KONYA', ilce: null, listede_yok_ilk: new Date(simdi - 24 * SAAT).toISOString(), kapanma_tarihi: null },
      ] : [],
      kullanim: {
        sayim: { simdi: 1, gun: 9, hafta: 33, ay: 87, yeniHafta: 21 },
        cihazlar: cihazlar(simdi),
        gunluk: Array.from({ length: GRAFIK_GUN }, (_, i) => ({
          gun: new Date(simdi + 3 * SAAT - i * 24 * SAAT).toISOString().slice(0, 10), etkin: 5 + ((i * 5) % 9),
        })),
        kesildi: false,
      },
      haber: { sonHaber: new Date(simdi - (sorun ? 74 : 3.2) * SAAT).toISOString(), gunluk: sorun ? 0 : 9 },
      yayin: yayin(simdi, sorun),
    },
    hatalar: okunamadi ? [{ bolum: 'markalar', mesaj: 'canceling statement due to statement timeout' }] : [],
    okunma: simdi,
  };
}
