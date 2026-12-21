// Supabase Auth'un bilinen İngilizce hataları; bilinmeyen olduğu gibi gösterilir.
export function girisHatasiMetni(mesaj) {
  if (/signups not allowed/i.test(mesaj)) return 'Bu e-posta yönetici listesinde değil.';
  const bekle = /after (\d+) seconds?/i.exec(mesaj);
  if (bekle) return `Az önce bağlantı istendi; ${bekle[1]} saniye sonra yeniden dene.`;
  if (/rate limit/i.test(mesaj)) return 'Çok fazla deneme yapıldı; bir süre sonra yeniden dene.';
  if (/failed to fetch|network/i.test(mesaj)) return 'Bağlantı yok; internetini kontrol et.';
  return mesaj;
}
