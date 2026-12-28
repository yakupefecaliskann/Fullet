// Okunan veriden (durumuYukle ve birlestir) ekranın bütün hesapları.
import {
  MARKALAR, VERITABANI_BOLUMLERI, bildirimListesi, digerKosular, enKotuTon, fiyatKosusuOzeti, gonderimOzeti,
  istasyonDegisimleri, kullanimOzeti, markaDurumu, yayinDurumu,
} from './ozet.js';
import { alarmiCevir, genelDurum, uyarilariTopla } from './uyarilar.js';

// Verisi olmayan bölüm boş veriyle "sağlıklı" hesaplanmaz: markalar okunamadıysa
// marka listesi boştur. Veritabanından hiçbir bölüm gelmediyse ekran tek bir
// "veriler okunamadı" durumu gösterir: uygulama verisi tek başına okunmuş olsa da
// (ör. oturumun süresi dolmuşken) sistemin durumu hakkında bir şey söylemez.
export function durumuHesapla({ veri, hatalar }, simdi) {
  const okunamayan = hatalar.map((h) => h.bolum);
  const eskiVeri = Object.fromEntries(hatalar.filter((h) => h.eski).map((h) => [h.bolum, h.eski]));
  const hata = hatalar[0]?.mesaj ?? null;
  if (VERITABANI_BOLUMLERI.every((b) => veri[b] === undefined)) {
    return { baglantiYok: true, hata, okunamayan, eskiVeri };
  }
  const kosular = veri.kosular || [];
  const alarmlar = (veri.alarmlar || []).filter((a) => a.status === 'open');
  const kapananlar = (veri.alarmlar || []).filter((a) => a.status === 'resolved')
    .map((a) => ({ ...alarmiCevir(a, { kosular, simdi }), kapanis: a.resolved_at }))
    .filter((u) => u.seviye !== 'bilinen');
  const fiyatKosusu = fiyatKosusuOzeti(kosular, simdi);
  const diger = veri.kosular ? digerKosular(kosular, simdi) : [];
  const markalar = veri.markalar ? MARKALAR.map((m) => markaDurumu(m, veri.markalar[m], simdi)) : [];
  const yayin = yayinDurumu(veri.yayin, simdi);
  const gonderim = gonderimOzeti(kosular);
  const uyarilar = uyarilariTopla({
    alarmlar, kosular, fiyatKosusu, markalar, diger, sonHaber: veri.haber?.sonHaber, yayin, gonderim,
    okunamayan, eskiVeri, hata,
  }, simdi);
  // Listelerdeki renk uyarı gruplarıyla aynıdır: kırmızı yalnız acil olandadır,
  // nedeni bilinen atlanmış koşu sarı yanmaz.
  const botlari = (seviye) => new Set(uyarilar[seviye].map((u) => u.bot));
  const acilBotlar = botlari('acil');
  const bilinenBotlar = botlari('bilinen');
  const renklendir = (kosu) => {
    if (kosu.durum === 'skipped' && bilinenBotlar.has(kosu.bot)) return { ...kosu, ton: 'bilinen' };
    return kosu.ton === 'kotu' && !acilBotlar.has(kosu.bot) ? { ...kosu, ton: 'uyari' } : kosu;
  };
  const botlar = fiyatKosusu.botlar.map(renklendir);
  return {
    baglantiYok: false,
    okunamayan,
    eskiVeri,
    kosular,
    uyarilar,
    kapananlar,
    genel: genelDurum(uyarilar),
    fiyatKosusu: { ...fiyatKosusu, botlar, ton: enKotuTon([fiyatKosusu.yasTonu, ...botlar.map((b) => b.ton)]) },
    diger: diger.map(renklendir),
    markalar,
    istasyonlar: veri.istasyonlar ? istasyonDegisimleri(veri.istasyonlar) : null,
    kullanim: veri.kullanim ? kullanimOzeti(veri.kullanim, simdi) : null,
    haber: veri.haber || null,
    yayin,
    zamlar: veri.yayin?.zamlar ?? [],
    beklenenler: (veri.yayin?.beklentiler ?? []).filter((b) => b.durum === 'beklenen'),
    iller: veri.yayin?.iller ?? [],
    bildirimler: bildirimListesi(veri.yayin?.akis, kosular),
    gonderim,
  };
}
