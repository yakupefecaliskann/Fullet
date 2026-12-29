// Zaman yardımcıları. Türkiye 2016'dan beri sürekli UTC+3; yaz saati yok.
const SAAT_MS = 36e5;
const TSI_FARKI_MS = 3 * SAAT_MS;

export function zamanMs(deger) {
  if (!deger) return null;
  const ms = new Date(deger).getTime();
  return Number.isNaN(ms) ? null : ms;
}

// İki an arası saat; gelecekteki an 0 sayılır (sunucu ile cihaz saati arasındaki
// küçük kayma "−1 dk önce" yazmasın).
export function saatOnce(deger, simdi = Date.now()) {
  const ms = zamanMs(deger);
  if (ms === null) return null;
  return Math.max(0, (simdi - ms) / SAAT_MS);
}

// Bu kadar saatten eski süre gün olarak yazılır ("3 gün önce").
export const GUN_ESIGI_SAAT = 48;

export function onceMetni(deger, simdi = Date.now()) {
  const saat = saatOnce(deger, simdi);
  if (saat === null) return 'hiç';
  const dakika = Math.floor(saat * 60);
  if (dakika < 1) return 'az önce';
  if (dakika < 60) return `${dakika} dk önce`;
  if (saat < GUN_ESIGI_SAAT) return `${Math.floor(saat)} sa önce`;
  return `${Math.floor(saat / 24)} gün önce`;
}

export function tsiSaat(deger) {
  const ms = zamanMs(deger);
  if (ms === null) return '-';
  const tsi = new Date(ms + TSI_FARKI_MS);
  const ss = String(tsi.getUTCHours()).padStart(2, '0');
  const dd = String(tsi.getUTCMinutes()).padStart(2, '0');
  return `${ss}:${dd}`;
}

export function sureMetni(saniye) {
  if (saniye === null || saniye === undefined || Number.isNaN(Number(saniye))) return '-';
  const s = Math.round(Number(saniye));
  if (s < 60) return `${s} sn`;
  return `${Math.floor(s / 60)} dk ${String(s % 60).padStart(2, '0')} sn`;
}

// Bir cron programının (UTC saatleri, sabit dakika) `simdi`den sonraki ilk anı.
export function sonrakiZamanlama(saatlerUtc, dakika, simdi = Date.now()) {
  const gun = new Date(simdi);
  for (let ek = 0; ek < 2; ek += 1) {
    for (const saat of [...saatlerUtc].sort((a, b) => a - b)) {
      const aday = Date.UTC(gun.getUTCFullYear(), gun.getUTCMonth(), gun.getUTCDate() + ek, saat, dakika);
      if (aday > simdi) return new Date(aday);
    }
  }
  return null;
}

const AYLAR = ['Oca', 'Şub', 'Mar', 'Nis', 'May', 'Haz', 'Tem', 'Ağu', 'Eyl', 'Eki', 'Kas', 'Ara'];
// Türkiye takviminde gün numarası (1970'ten beri).
export const tsiGunu = (ms) => Math.floor((ms + TSI_FARKI_MS) / 864e5);

// Gün numarası → "25 Ara".
export function gunMetni(gun) {
  const tarih = new Date(gun * 864e5);
  return `${tarih.getUTCDate()} ${AYLAR[tarih.getUTCMonth()]}`;
}

// Takvim tarihi → "1 Oca" ("2027-01-01").
export function takvimGunuMetni(tarih) {
  return gunMetni(Date.parse(tarih) / 864e5);
}

// Günüyle saat (TSİ): "bugün 18:45", "dün 18:45", "19 Ara 18:45".
export function gunluSaat(deger, simdi = Date.now()) {
  const ms = zamanMs(deger);
  if (ms === null) return '-';
  const fark = tsiGunu(simdi) - tsiGunu(ms);
  if (fark === 0) return `bugün ${tsiSaat(ms)}`;
  if (fark === 1) return `dün ${tsiSaat(ms)}`;
  const tsi = new Date(ms + TSI_FARKI_MS);
  return `${tsi.getUTCDate()} ${AYLAR[tsi.getUTCMonth()]} ${tsiSaat(ms)}`;
}
