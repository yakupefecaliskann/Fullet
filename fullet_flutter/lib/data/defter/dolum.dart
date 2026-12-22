import 'dart:math';

import '../../providers/user_preferences_provider.dart';

/// Kayıt geçerli bir dolum değil (eksik alan ya da sınır dışı değer).
class DolumHatasi implements Exception {
  const DolumHatasi(this.neden);
  final String neden;

  @override
  String toString() => 'DolumHatasi: $neden';
}

/// Defterdeki tek dolum. Form, cihazdaki kayıt ve CSV aynı kurallardan geçer:
/// geçersiz değerle [Dolum] kurulamaz.
class Dolum {
  const Dolum._({
    required this.kimlik,
    required this.tarih,
    required this.yakit,
    required this.litre,
    required this.tutar,
    required this.km,
    required this.marka,
  });

  /// Litre ve tutar iki haneye yuvarlanır (pompa da öyle gösterir): ekranda
  /// görünen, saklanan ve dışa aktarılan sayı aynıdır. Geçersizse [DolumHatasi].
  factory Dolum({
    required String kimlik,
    required DateTime tarih,
    required String yakit,
    required double litre,
    required double tutar,
    int? km,
    String? marka,
  }) {
    if (kimlik.isEmpty) throw const DolumHatasi('kimlik boş');
    if (!UserPreferencesProvider.supportedFuels.contains(yakit)) {
      throw DolumHatasi('yakıt: $yakit');
    }
    if (km != null && gecerliKm(km.toDouble()) == null) {
      throw DolumHatasi('km: $km');
    }
    final kirpik = marka?.trim() ?? '';
    return Dolum._(
      kimlik: kimlik,
      tarih: DateTime.utc(tarih.year, tarih.month, tarih.day),
      yakit: yakit,
      litre: gecerliLitre(litre) ?? (throw DolumHatasi('litre: $litre')),
      tutar: gecerliTutar(tutar) ?? (throw DolumHatasi('tutar: $tutar')),
      km: km,
      marka: kirpik.isEmpty ? null : kirpik,
    );
  }

  factory Dolum.fromJson(Object? j) {
    if (j
        case {
          'kimlik': final String kimlik,
          'tarih': final String tarih,
          'yakit': final String yakit,
          'litre': final num litre,
          'tutar': final num tutar,
        }) {
      return Dolum(
        kimlik: kimlik,
        tarih: gunOku(tarih) ?? (throw DolumHatasi('tarih: $tarih')),
        yakit: yakit,
        litre: litre.toDouble(),
        tutar: tutar.toDouble(),
        km: _istege<int>(j['km']),
        marka: _istege<String>(j['marka']),
      );
    }
    throw const DolumHatasi('zorunlu alan yok');
  }

  /// Aynı kayıt yedekten gelirse kimliğinden tanınır.
  final String kimlik;

  /// Takvim günü (UTC gece yarısı, saatsiz).
  final DateTime tarih;

  /// Veritabanındaki adı (`Kursunsuz 95`, `Motorin`, `LPG`).
  final String yakit;
  final double litre;

  /// TL.
  final double tutar;

  /// Kilometre sayacı.
  final int? km;
  final String? marka;

  Map<String, Object> toJson() => {
        'kimlik': kimlik,
        'tarih': tarih.toIso8601String().substring(0, 10),
        'yakit': yakit,
        'litre': litre,
        'tutar': tutar,
        if (km case final km?) 'km': km,
        if (marka case final marka?) 'marka': marka,
      };

  /// Yazılan sayının saklanacak hâli; kabul edilmiyorsa boş. Üst sınırlar ağır
  /// vasıtayı da kapsar, daha büyüğü yazım hatasıdır.
  static double? gecerliLitre(double? litre) => _ikiHane(litre, 2000);
  static double? gecerliTutar(double? tutar) => _ikiHane(tutar, 1000000);

  /// Yedi haneli sayaç, küsuratsız.
  static int? gecerliKm(double? km) =>
      km != null && km > 0 && km < 10000000 && km == km.truncateToDouble()
          ? km.toInt()
          : null;

  static double? _ikiHane(double? deger, double enCok) {
    if (deger == null || !deger.isFinite || deger > enCok) return null;
    final yuvarlak = (deger * 100).round() / 100;
    return yuvarlak > 0 ? yuvarlak : null;
  }

  static T? _istege<T extends Object>(Object? deger) => switch (deger) {
        null => null,
        final T uygun => uygun,
        _ => throw DolumHatasi('beklenmeyen değer: $deger'),
      };

  /// Harfle başlar: Excel sayı sanıp `1,7E+12`'ye çevirmesin.
  static String yeniKimlik() {
    final rastgele = Random.secure();
    return 'd${[
      for (var i = 0; i < 16; i++) rastgele.nextInt(36).toRadixString(36),
    ].join()}';
  }
}

/// Daha eski tarih yazım hatasıdır (`0206`); tarih seçici de buradan başlar.
final enEskiDolumGunu = DateTime.utc(2000);

final _isoGun = RegExp(r'^(\d{4})-(\d{2})-(\d{2})$');
final _noktaliGun = RegExp(r'^(\d{1,2})\.(\d{1,2})\.(\d{4})$');

/// `2026-12-03` ya da `3.12.2026`; takvimde olmayan gün (31 Şubat) boş.
DateTime? gunOku(String metin) {
  final int yil, ay, gun;
  if (_isoGun.firstMatch(metin) case final m?) {
    (yil, ay, gun) = (int.parse(m[1]!), int.parse(m[2]!), int.parse(m[3]!));
  } else if (_noktaliGun.firstMatch(metin) case final m?) {
    (yil, ay, gun) = (int.parse(m[3]!), int.parse(m[2]!), int.parse(m[1]!));
  } else {
    return null;
  }
  final tarih = DateTime.utc(yil, ay, gun);
  final takvimde = tarih.month == ay && tarih.day == gun;
  return takvimde && !tarih.isBefore(enEskiDolumGunu) ? tarih : null;
}
