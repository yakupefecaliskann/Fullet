// Yöneticinin "Claude'a bildirdim" işareti.
//
// İşaret uyarıyı kapatmaz. Uyarıyı yalnız sistem kapatır: bot yeniden başarılı
// koşunca alarmı kendisi kapatır, panelin hesapları da yeni veriyle düzelir.
// Buradaki işaret, bildirimden sonraki ilk kontrolün sonucunu söylemek içindir:
// kapandıysa "Onarıldı", kontrol geçti ve hâlâ açıksa "sürüyor".
//
// İşaretler bu cihazın tarayıcısında durur; veritabanına yazılmaz.
import { FIYAT_BOTLARI, ONARILAN_GUN } from './ozet.js';
import { zamanMs } from './zaman.js';

const ANAHTAR = 'fullet-durum-isaretler';
const GUN_MS = 864e5;
// Fiyat kontrolü başladıktan bu kadar sonra yayın dahil her adım bitmiştir;
// daha önce "düzelmemiş" denmez.
const KONTROL_SURESI_MS = 45 * 60e3;

export function isaretleriOku() {
  try {
    const kayit = JSON.parse(window.localStorage.getItem(ANAHTAR));
    return kayit && typeof kayit === 'object' && !Array.isArray(kayit) ? kayit : {};
  } catch {
    return {};
  }
}

export function isaretleriYaz(isaretler) {
  try {
    window.localStorage.setItem(ANAHTAR, JSON.stringify(isaretler));
  } catch {
    // Depolama kapalıysa işaretler yalnız bu açılışta geçerli.
  }
}

// Yeniden bildirmek beklemeyi baştan başlatır.
export function isaretle(isaretler, uyari, simdi) {
  return { ...isaretler, [uyari.anahtar]: { baslik: uyari.kapaliBaslik ?? uyari.baslik, bildirildi: simdi } };
}

export function isaretiKaldir(isaretler, uyari) {
  const { [uyari.anahtar]: _, ...kalan } = isaretler;
  return kalan;
}

// Kapanmış bir sorunun işareti, aynı sorun yeniden çıkınca geçmez.
function gecerliIsaret(uyari, isaret) {
  if (!isaret?.bildirildi || isaret.kapandi) return null;
  return (zamanMs(uyari.acilis) ?? 0) > isaret.bildirildi ? null : isaret;
}

// null | bildirildi (kontrol gelmedi) | kontrolde (kontrol sürüyor) | suruyor
// (kontrol geçti, uyarı hâlâ açık).
export function isaretDurumu(uyari, isaretler, kosular, simdi) {
  const isaret = gecerliIsaret(uyari, isaretler[uyari.anahtar]);
  if (!isaret) return null;
  const botlar = uyari.bot ? [uyari.bot] : FIYAT_BOTLARI;
  const kontroller = kosular.filter((k) => botlar.includes(k.bot_name)).map((k) => zamanMs(k.started_at))
    .filter((an) => an > isaret.bildirildi);
  if (!kontroller.length) return { tur: 'bildirildi', an: isaret.bildirildi };
  const ilk = Math.min(...kontroller);
  return { tur: simdi - ilk >= KONTROL_SURESI_MS ? 'suruyor' : 'kontrolde', an: ilk };
}

// Hâlâ açık uyarıların anahtarları. Bilinenler de açıktır: o gruba geçen uyarı onarılmış sayılmaz.
export function acikAnahtarlar(uyarilar) {
  return new Set(Object.values(uyarilar ?? {}).flat().map((u) => u.anahtar).filter(Boolean));
}

// Listeden düşen uyarının işaretine kapanma anını yazar. Yalnız her bölüm yeni
// okunmuşken çağrılmalı: okunamayan bölümün uyarısı da listede olmaz.
export function kapananlariIsle(isaretler, acikAnahtarlar, simdi) {
  let degisti = false;
  const sonuc = {};
  for (const [anahtar, isaret] of Object.entries(isaretler)) {
    if (isaret.kapandi && simdi - isaret.kapandi > ONARILAN_GUN * GUN_MS) degisti = true;
    else if (!isaret.kapandi && !acikAnahtarlar.has(anahtar)) {
      sonuc[anahtar] = { ...isaret, kapandi: simdi };
      degisti = true;
    } else sonuc[anahtar] = isaret;
  }
  return degisti ? sonuc : isaretler;
}

// Son günlerde kapanan sorunlar, en yeni başta; aynı sorundan yalnız sonuncusu.
// Yeniden açılmış olan onarılmış sayılmaz.
export function onarilanlar(kapananlar, isaretler, acikAnahtarlar, simdi) {
  const liste = new Map();
  const ekle = (satir) => {
    const onceki = liste.get(satir.anahtar);
    if (!acikAnahtarlar.has(satir.anahtar) && (!onceki || satir.kapanis > onceki.kapanis)) liste.set(satir.anahtar, satir);
  };
  for (const u of kapananlar) {
    const kapanis = zamanMs(u.kapanis);
    const bildirildi = isaretler[u.anahtar]?.bildirildi;
    ekle({
      anahtar: u.anahtar,
      baslik: u.kapaliBaslik ?? u.baslik,
      acilis: zamanMs(u.acilis),
      kapanis,
      isaretli: Boolean(bildirildi) && kapanis >= bildirildi,
    });
  }
  // Panelin kendi hesabından gelen sorunların alarm kaydı yoktur.
  for (const [anahtar, i] of Object.entries(isaretler)) {
    if (i.kapandi && !liste.has(anahtar) && simdi - i.kapandi <= ONARILAN_GUN * GUN_MS) {
      ekle({ anahtar, baslik: i.baslik, acilis: null, kapanis: i.kapandi, isaretli: Boolean(i.bildirildi) });
    }
  }
  return [...liste.values()].sort((a, b) => b.kapanis - a.kapanis);
}

// Claude'a yapıştırılacak metin; tek başına iş isteği olarak okunur.
export function bildirimMetni(uyari, simdi) {
  const acilis = zamanMs(uyari.acilis);
  return [
    'Fullet Durum panelinde şu uyarı açık. Nedenini bul, düzelt ve gerçekten düzeldiğini doğrula.',
    '',
    `Uyarı: ${uyari.baslik}`,
    `Etkisi: ${uyari.etki}`,
    acilis ? `Açıldığı an: ${new Date(acilis).toISOString()}` : null,
    `Bildirildiği an: ${new Date(simdi).toISOString()}`,
    uyari.teknik ? `\nTeknik ayrıntı:\n${uyari.teknik}` : null,
  ].filter((satir) => satir !== null).join('\n');
}
