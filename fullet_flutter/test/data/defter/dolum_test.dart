import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/data/defter/dolum.dart';

import 'ornek_dolum.dart';

void main() {
  final gecersiz = throwsA(isA<DolumHatasi>());

  test('JSON gidip gelir; boş alanlar yazılmaz', () {
    final dolu =
        ornekDolum('a', '2026-12-03', litre: 45.5, km: 84250, marka: 'Opet');
    expect(dolu.toJson(), {
      'kimlik': 'a',
      'tarih': '2026-12-03',
      'yakit': 'Motorin',
      'litre': 45.5,
      'tutar': 2400.0,
      'km': 84250,
      'marka': 'Opet',
    });
    expect(Dolum.fromJson(dolu.toJson()).toJson(), dolu.toJson());
    final bos = ornekDolum('b', '2026-12-03', marka: '  ');
    expect(bos.toJson().keys, ['kimlik', 'tarih', 'yakit', 'litre', 'tutar']);
    expect(Dolum.fromJson(bos.toJson()).marka, isNull);
  });

  test('geçersiz değerle dolum kurulamaz', () {
    for (final litre in [0.0, -1.0, 0.004, 2000.1, double.nan, 1 / 0]) {
      expect(() => ornekDolum('a', '2026-12-03', litre: litre), gecersiz,
          reason: 'litre $litre');
    }
    for (final tutar in [0.0, -1.0, 1000001.0, double.nan]) {
      expect(() => ornekDolum('a', '2026-12-03', tutar: tutar), gecersiz,
          reason: 'tutar $tutar');
    }
    for (final km in [0, -5, 10000000]) {
      expect(() => ornekDolum('a', '2026-12-03', km: km), gecersiz,
          reason: 'km $km');
    }
    expect(() => ornekDolum('', '2026-12-03'), gecersiz);
    expect(() => ornekDolum('a', '2026-12-03', yakit: 'Elektrik'), gecersiz);
  });

  test('bozuk JSON kaydı DolumHatasi verir, başka hata değil', () {
    final saglam = ornekDolum('a', '2026-12-03').toJson();
    for (final bozuk in <Object?>[
      null,
      'metin',
      {...saglam}..remove('litre'),
      {...saglam, 'litre': '40'},
      {...saglam, 'tarih': '2026-02-31'},
      {...saglam, 'km': '84250'},
      {...saglam, 'km': 84250.5},
      {...saglam, 'marka': 5},
    ]) {
      expect(() => Dolum.fromJson(bozuk), gecersiz, reason: '$bozuk');
    }
  });

  test('litre ve tutar iki haneye yuvarlanır', () {
    final d = ornekDolum('a', '2026-12-03', litre: 45.567, tutar: 2799.999);
    expect((d.litre, d.tutar), (45.57, 2800.0));
  });

  test('km tam sayıdır', () {
    expect(Dolum.gecerliKm(84250), 84250);
    expect(Dolum.gecerliKm(84250.5), isNull);
    expect(Dolum.gecerliKm(null), isNull);
  });

  test('gün iki biçimde okunur; takvimde olmayan gün okunmaz', () {
    expect(gunOku('2026-12-03'), DateTime.utc(2026, 12, 3));
    expect(gunOku('3.12.2026'), DateTime.utc(2026, 12, 3));
    expect(gunOku('03.12.2026'), DateTime.utc(2026, 12, 3));
    expect(gunOku('29.2.2028'), DateTime.utc(2028, 2, 29));
    for (final bozuk in [
      '', '31.2.2026', '29.2.2026', '2026-13-01', '3.12.26', '3/12/2026', //
      '3.12.0206', '2026-12-3',
    ]) {
      expect(gunOku(bozuk), isNull, reason: '"$bozuk"');
    }
  });

  test('kimlikler benzersizdir ve harfle başlar', () {
    final kimlikler = {for (var i = 0; i < 500; i++) Dolum.yeniKimlik()};
    expect(kimlikler, hasLength(500));
    expect(kimlikler, everyElement(matches(r'^d[0-9a-z]{16}$')));
  });
}
