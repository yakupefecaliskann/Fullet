// Sayı biçimi: ekrandaki bütün sayılar tr-TR (1.286, 1.104/1.286).
const SAYI = new Intl.NumberFormat('tr-TR');

export function sayiMetni(n) {
  return n === null || n === undefined ? '-' : SAYI.format(n);
}
