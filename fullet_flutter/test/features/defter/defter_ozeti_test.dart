import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/data/defter/dolum.dart';
import 'package:fullet_flutter/features/defter/defter_ozeti.dart';

import '../../data/defter/ornek_dolum.dart';

/// Günleri birer artan, (km, litre) çiftlerinden dolumlar.
List<Dolum> _dolumlar(List<(int?, double)> kmLitre,
        {String yakit = 'Motorin'}) =>
    [
      for (final (i, (km, litre)) in kmLitre.indexed)
        ornekDolum('$yakit$i', '2026-12-${'${i + 1}'.padLeft(2, '0')}',
            yakit: yakit, km: km, litre: litre),
    ];

void main() {
  group('ay özeti', () {
    test('yalnızca o ayın dolumları; ortalama = toplam tutar / toplam litre',
        () {
      final ozet = AyOzeti([
        ornekDolum('a', '2026-12-01', litre: 10, tutar: 600),
        ornekDolum('b', '2026-12-31', litre: 30, tutar: 2000),
        ornekDolum('c', '2026-11-30', litre: 50, tutar: 9999),
        ornekDolum('d', '2025-12-15', litre: 50, tutar: 9999),
      ], DateTime.utc(2026, 12, 22));
      expect(ozet.harcama, 2600);
      // Litre fiyatlarının ortalaması (63,33) değil.
      expect(ozet.litreFiyatlari, {'Motorin': 65.0});
    });

    test('yakıtların litre fiyatı karışmaz, harcama toplanır', () {
      final ozet = AyOzeti([
        ornekDolum('a', '2026-12-01', litre: 10, tutar: 600),
        ornekDolum('b', '2026-12-02', yakit: 'LPG', litre: 40, tutar: 1200),
      ], DateTime.utc(2026, 12, 22));
      expect(ozet.harcama, 1800);
      expect(ozet.litreFiyatlari, {'Motorin': 60.0, 'LPG': 30.0});
    });

    test('dolumsuz ay: sıfır harcama, ortalama yok', () {
      final ozet = AyOzeti([], DateTime.utc(2026, 12, 22));
      expect(ozet.harcama, 0);
      expect(ozet.litreFiyatlari, isEmpty);
    });
  });

  group('yaklaşık tüketim', () {
    test('ilk dolumun litresi sayılmaz, km\'siz aradaki sayılır', () {
      final t = yaklasikTuketim(
          _dolumlar([(1000, 50), (1500, 30), (null, 10), (2000, 30)]),
          'Motorin');
      expect(t, (litre: 7.0, dolum: 3)); // 70 L / 1000 km
    });

    test('kayıt sırası önemsiz', () {
      final d = _dolumlar([(1000, 50), (1500, 30), (2000, 40)]);
      expect(yaklasikTuketim(d.reversed, 'Motorin')?.litre, 7);
      // Aynı gün iki dolum: km sırası kullanılır.
      expect(
          yaklasikTuketim([
            ornekDolum('b', '2026-12-01', km: 1500, litre: 30),
            ornekDolum('a', '2026-12-01', km: 1000, litre: 50),
            ornekDolum('c', '2026-12-02', km: 2000, litre: 40),
          ], 'Motorin')
              ?.litre,
          7);
    });

    test('tek aralığa ve 100 km\'den kısa yola güvenilmez', () {
      expect(yaklasikTuketim([], 'Motorin'), isNull);
      expect(yaklasikTuketim(_dolumlar([(1000, 50), (2000, 70)]), 'Motorin'),
          isNull);
      expect(
          yaklasikTuketim(
              _dolumlar([(1000, 50), (1050, 3), (1099, 3)]), 'Motorin'),
          isNull);
      expect(
          yaklasikTuketim(
              _dolumlar([(1000, 50), (1000, 3), (1000, 3)]), 'Motorin'),
          isNull);
    });

    test('art arda aynı km artışı kesmez', () {
      final dolumlar = _dolumlar([(1000, 40), (1200, 10), (1200, 10)]);
      expect(yaklasikTuketim(dolumlar, 'Motorin')?.litre, 10);
    });

    test('yakıtlar karışmaz', () {
      final d = [
        ..._dolumlar([(1000, 50), (1500, 30), (2000, 40)]),
        ..._dolumlar([(1100, 50), (1600, 50)], yakit: 'LPG'),
      ];
      expect(yaklasikTuketim(d, 'Motorin')?.litre, 7);
      expect(yaklasikTuketim(d, 'LPG'), isNull);
    });

    test('km geriye gidince öncesi hesaba katılmaz', () {
      final once = [(80000, 50.0), (80500, 90.0), (81000, 90.0)];
      final sonra = [(1000, 50.0), (1500, 30.0), (2000, 40.0)];
      expect(
          yaklasikTuketim(_dolumlar([...once, ...sonra]), 'Motorin')?.litre, 7);
      expect(yaklasikTuketim(_dolumlar([...once, ...sonra.take(2)]), 'Motorin'),
          isNull);
    });

    test('yalnızca son on km\'li dolum', () {
      final t = yaklasikTuketim(
          _dolumlar([
            (1000, 50), (1500, 400), //
            for (var i = 0; i < 9; i++) (2000 + i * 500, 35),
          ]),
          'Motorin');
      expect(t?.dolum, 10);
      expect(t?.litre, closeTo(7, 0.001));
    });

    test('olanaksız sonuç (yanlış yazılmış km) gösterilmez', () {
      expect(
          yaklasikTuketim(
              _dolumlar([(1000, 50), (1500, 30), (200000, 40)]), 'Motorin'),
          isNull);
      expect(
          yaklasikTuketim(
              _dolumlar([(1000, 50), (1050, 90), (1100, 90)]), 'Motorin'),
          isNull);
    });
  });

  test('km komşularıyla çelişiyor mu', () {
    final d = [
      ornekDolum('a', '2026-12-01', km: 1000),
      ornekDolum('b', '2026-12-10', km: 2000),
      ornekDolum('c', '2026-12-05', yakit: 'LPG', km: 90000),
    ];
    bool bozuk(String gun, int km, {String? kimlik}) => kmSirayiBozuyor(d,
        kimlik: kimlik, yakit: 'Motorin', tarih: gunOku(gun)!, km: km);
    expect(bozuk('2026-12-05', 1500), isFalse);
    expect(bozuk('2026-12-05', 999), isTrue);
    expect(bozuk('2026-12-05', 2001), isTrue);
    expect(bozuk('2026-12-11', 1999), isTrue);
    expect(bozuk('2026-12-10', 1500), isFalse); // aynı gün: sıra bilinmiyor
    // Düzenlenen dolum kendi eski km'siyle karşılaştırılmaz.
    expect(bozuk('2026-12-12', 1500, kimlik: 'b'), isFalse);
  });
}
