/// Fiyat, tarih ve yakıtın ekranda okunduğu Türkçe biçimler.
library;

import 'dart:math' as math;

/// `76.8` → `76,80`.
String tlMetni(double tutar) => tutar.toStringAsFixed(2).replaceAll('.', ',');

final _binlikYeri = RegExp(r'(?<=\d)(?=(\d{3})+$)');

/// `123456` → `123.456`.
String tamsayiMetni(int sayi) => '$sayi'.replaceAll(_binlikYeri, '.');

/// `3450.5` → `3.450,50`: dört haneyi aşabilen tutarlar için.
String tutarMetni(double tutar) {
  final [tam, kurus] = tutar.toStringAsFixed(2).split('.');
  return '${tam.replaceAll(_binlikYeri, '.')},$kurus';
}

final _sayi = RegExp(r'^(\d{1,3}(\.\d{3})+|\d+)(,\d+)?$');
final _noktaliOndalik = RegExp(r'^\d+\.\d+$');

/// Kullanıcının yazdığı sayı: `45,5`, `1.250`, `1.250,75` ve virgülü olmayan
/// telefon klavyeleri için `45.5`. Türkçede nokta binlik ayraçtır: `1.250` bin
/// iki yüz ellidir. Sayı değilse boş.
double? sayiOku(String metin) {
  final m = metin.trim();
  if (_sayi.hasMatch(m)) {
    return double.parse(m.replaceAll('.', '').replaceAll(',', '.'));
  }
  return _noktaliOndalik.hasMatch(m) ? double.parse(m) : null;
}

/// Türkiye 2016'dan beri sürekli UTC+3. Telefonun saat dilimi kullanılmaz:
/// zamlar Türkiye saatiyle gece yarısı uygulanır, gün ona göre yazılır.
const _tsiFarki = Duration(hours: 3);

const _aylar = [
  'Oca', 'Şub', 'Mar', 'Nis', 'May', 'Haz', //
  'Tem', 'Ağu', 'Eyl', 'Eki', 'Kas', 'Ara',
];

const _uzunAylar = [
  'Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran', //
  'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık',
];

/// Türkiye saatiyle takvim günü; saatsiz, UTC gece yarısı olarak.
DateTime turkiyeGunu(DateTime an) {
  final tsi = an.toUtc().add(_tsiFarki);
  return DateTime.utc(tsi.year, tsi.month, tsi.day);
}

/// Takvim gününün ayı: `Aralık 2026`.
String ayMetni(DateTime gun) => '${_uzunAylar[gun.month - 1]} ${gun.year}';

/// Takvim günü: `3 Aralık 2026`.
String uzunGunMetni(DateTime gun) => '${gun.day} ${ayMetni(gun)}';

/// Takvim günü, yılsız: `1 Ocak`.
String ayinGunuMetni(DateTime gun) => '${gun.day} ${_uzunAylar[gun.month - 1]}';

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

/// [yakitAdi]'nın tersi.
String yakitKodu(String ad) => switch (ad) {
      'Benzin' => 'Kursunsuz 95',
      _ => ad,
    };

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

/// "850 m", "1,2 km", "34 km"; [yaklasik] ise "yaklaşık 3 km" (konum
/// kilometrelerce sapabilir, metre yazılmaz).
String uzaklikMetni(double km, {bool yaklasik = false}) {
  if (yaklasik) return 'yaklaşık ${math.max(1, km.round())} km';
  if (km < 0.995) return '${(km * 100).round() * 10} m';
  return km < 9.95
      ? '${km.toStringAsFixed(1).replaceAll('.', ',')} km'
      : '${km.round()} km';
}
