// Sayı biçimi: ekrandaki bütün sayılar tr-TR (1.286, 1.104/1.286).
const SAYI = new Intl.NumberFormat('tr-TR');

export function sayiMetni(n) {
  return n === null || n === undefined ? '-' : SAYI.format(n);
}

const TL = new Intl.NumberFormat('tr-TR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export function tlMetni(n) {
  return n === null || n === undefined ? '-' : TL.format(n);
}
