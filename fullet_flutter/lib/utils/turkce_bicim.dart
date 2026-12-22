/// Fiyat, tarih ve yakıtın ekranda okunduğu Türkçe biçimler.
library;

/// `76.8` → `76,80`.
String tlMetni(double tutar) => tutar.toStringAsFixed(2).replaceAll('.', ',');

/// Türkiye 2016'dan beri sürekli UTC+3. Telefonun saat dilimi kullanılmaz:
/// zamlar Türkiye saatiyle gece yarısı uygulanır, gün ona göre yazılır.
const _tsiFarki = Duration(hours: 3);

const _aylar = [
  'Oca', 'Şub', 'Mar', 'Nis', 'May', 'Haz', //
  'Tem', 'Ağu', 'Eyl', 'Eki', 'Kas', 'Ara',
];

/// Türkiye saatiyle gün: `3 Ara`.
String gunMetni(DateTime an) {
  final tsi = an.toUtc().add(_tsiFarki);
  return '${tsi.day} ${_aylar[tsi.month - 1]}';
}

/// `az önce`, `12 dk önce`, `5 sa önce`, `3 gün önce`. 48 saate kadar saat
/// yazılır. Gelecekteki an (telefonun saati geride) `az önce` sayılır.
String onceMetni(DateTime an, DateTime simdi) {
  final fark = simdi.difference(an);
  if (fark.inMinutes < 1) return 'az önce';
  if (fark.inHours < 1) return '${fark.inMinutes} dk önce';
  if (fark.inHours < 48) return '${fark.inHours} sa önce';
  return '${fark.inDays} gün önce';
}

/// Veritabanındaki yakıt adı → ekrandaki adı. Bilinmeyen olduğu gibi.
String yakitAdi(String yakit) => switch (yakit) {
      'Kursunsuz 95' => 'Benzin',
      _ => yakit,
    };

/// [yakitAdi], cümle içinde: `benzin`, `motorin`, `LPG`.
String yakitAdiCumlede(String yakit) =>
    yakit == 'LPG' ? yakit : yakitAdi(yakit).toLowerCase();

/// Yönelme hâliyle, cümle başında: `Benzine zam`, `LPG'ye indirim`.
String yakitaMetni(String yakit) => switch (yakit) {
      'Kursunsuz 95' => 'Benzine',
      'Motorin' => 'Motorine',
      'LPG' => "LPG'ye",
      _ => '$yakit için',
    };

/// `Opet`, `Opet ve Shell`, `Aytemiz, Opet ve Shell`.
String veIleSirala(List<String> adlar) => switch (adlar) {
      [] => '',
      [final tek] => tek,
      [...final once, final son] => '${once.join(', ')} ve $son',
    };

const _alfabe = 'abcçdefgğhıijklmnoöprsştuüvyz';

/// Türk alfabesine göre sıralama (`Sivas` < `Şanlıurfa`); Dart'ın dize
/// karşılaştırması Ç, İ ve Ş'yi Z'den sonraya atar.
int turkceKarsilastir(String a, String b) {
  List<int> sira(String metin) => [
        for (final harf in metin
            .replaceAll('I', 'ı')
            .replaceAll('İ', 'i')
            .toLowerCase()
            .split(''))
          _alfabe.indexOf(harf),
      ];
  final (x, y) = (sira(a), sira(b));
  for (var i = 0; i < x.length && i < y.length; i++) {
    if (x[i] != y[i]) return x[i].compareTo(y[i]);
  }
  return x.length.compareTo(y.length);
}

/// "850 m", "1,2 km", "34 km".
String uzaklikMetni(double km) {
  if (km < 0.995) return '${(km * 100).round() * 10} m';
  return km < 9.95
      ? '${km.toStringAsFixed(1).replaceAll('.', ',')} km'
      : '${km.round()} km';
}
