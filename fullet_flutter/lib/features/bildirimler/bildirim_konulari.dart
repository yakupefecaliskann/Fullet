// Firebase bildirim konuları. Adlar gönderenle aynı olmalı: scraper/bildirim.py
// (il_konusu, beklenti_konusu, KANAL). Uyum test/data/yayin/sozlesme/konular.json
// ile denetlenir; ad değişirse bildirimler sessizce kesilir.

/// Android bildirim kanalı.
const zamKanali = 'zam_bildirimleri';

const _konuEkleri = {
  'Kursunsuz 95': 'benzin',
  'Motorin': 'motorin',
  'LPG': 'lpg',
};

/// İlde yakıta zam ya da indirim geldi. [il]: il kimliği (`ISTANBUL`).
String ilKonusu(String il, String yakit) =>
    'il_${il.toLowerCase()}_${_konuEkleri[yakit]!}';

/// Haberler yakıta zam ya da indirim bekliyor (bütün ülke).
String beklentiKonusu(String yakit) => 'beklenti_${_konuEkleri[yakit]!}';
