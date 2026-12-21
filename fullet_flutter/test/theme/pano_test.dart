import 'dart:convert';
import 'dart:io';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/theme/pano.dart';

/// WCAG 2.x kontrast oranı.
double kontrast(Color on, Color arka) {
  final a = on.computeLuminance();
  final b = arka.computeLuminance();
  return (math.max(a, b) + 0.05) / (math.min(a, b) + 0.05);
}

void main() {
  for (final (ad, r) in [('açık', PanoRenkleri.acik), ('koyu', PanoRenkleri.koyu)]) {
    group('$ad tema kontrastı', () {
      // Yazı: en az 4,5:1 (WCAG AA). Zemin ve yüzey, yazının durabileceği her yer.
      final yazilar = {
        'mürekkep': r.murekkep,
        'soluk': r.soluk,
        'zam': r.zam,
        'indirim': r.indirim,
      };
      for (final MapEntry(key: yaziAdi, value: yazi) in yazilar.entries) {
        for (final (zeminAdi, zemin) in [('zemin', r.zemin), ('yüzey', r.yuzey), ('bölüm', r.bolum)]) {
          test('$yaziAdi / $zeminAdi ≥ 4,5', () {
            expect(kontrast(yazi, zemin), greaterThanOrEqualTo(4.5));
          });
        }
      }

      test('kehribar üstü yazı ≥ 7 (ana eylem düğmesi)', () {
        expect(kontrast(r.kehribarUstu, r.kehribar), greaterThanOrEqualTo(7));
      });

      test('indirim, kendi zemininde ≥ 4,5', () {
        expect(kontrast(r.indirim, r.indirimZemin), greaterThanOrEqualTo(4.5));
      });

      test('form alanı sınırı (soluk) ≥ 3 (WCAG 1.4.11)', () {
        expect(kontrast(r.soluk, r.yuzey), greaterThanOrEqualTo(3));
      });

      test('fark rengi: artış zam, düşüş indirim, sıfır soluk', () {
        expect(r.farkRengi(2.1), r.zam);
        expect(r.farkRengi(-0.5), r.indirim);
        expect(r.farkRengi(0), r.soluk);
      });
    });
  }

  test('kehribar açık zeminde yazı olarak okunmaz: tema düğme yazısını mürekkep yapar', () {
    expect(kontrast(PanoRenkleri.acik.kehribar, PanoRenkleri.acik.zemin), lessThan(3));
    final tema = PanoTema.acik();
    expect(tema.colorScheme.primary, PanoRenkleri.acik.murekkep);
    final dolu = tema.filledButtonTheme.style!;
    expect(dolu.backgroundColor!.resolve({}), PanoRenkleri.acik.kehribar);
    expect(dolu.foregroundColor!.resolve({}), PanoRenkleri.acik.kehribarUstu);
    expect(tema.textButtonTheme.style!.foregroundColor!.resolve({}), PanoRenkleri.acik.murekkep);
  });

  test('temalar Pano uzantısını ve yazı tiplerini taşır', () {
    for (final (tema, r) in [(PanoTema.acik(), PanoRenkleri.acik), (PanoTema.koyu(), PanoRenkleri.koyu)]) {
      expect(tema.extension<PanoRenkleri>(), same(r));
      expect(tema.scaffoldBackgroundColor, r.zemin);
      expect(tema.textTheme.displaySmall!.fontFamily, PanoYazi.baslik);
      expect(tema.textTheme.bodyLarge!.fontFamily, PanoYazi.metin);
      expect(tema.textTheme.bodyLarge!.color, r.murekkep);
    }
    expect(PanoTema.koyu().brightness, Brightness.dark);
  });

  test('rakam stili eşit genişlikli rakam kullanır', () {
    final stil = PanoYazi.rakam(32);
    expect(stil.fontFamily, PanoYazi.baslik);
    expect(stil.fontFeatures, contains(const FontFeature.tabularFigures()));
  });

  test('lerp uçlarda kendi değerlerini verir', () {
    final ara = PanoRenkleri.acik.lerp(PanoRenkleri.koyu, 1);
    expect(ara.zemin, PanoRenkleri.koyu.zemin);
    expect(PanoRenkleri.acik.lerp(PanoRenkleri.koyu, 0).zam, PanoRenkleri.acik.zam);
    expect(PanoRenkleri.acik.copyWith(zam: const Color(0xFF000000)).zam, const Color(0xFF000000));
  });

  test('harita stili Pano renklerini kullanır ve geçerli JSON', () {
    final stil = PanoTema.haritaStili(PanoRenkleri.koyu, koyu: true);
    expect(stil, contains('#131315'));
    expect(stil, contains('#26262A'));
    expect(jsonDecode(stil), isA<List<dynamic>>());
  });

  test('pubspec\'teki her yazı tipi dosyası ve lisansı var', () {
    final pubspec = File('pubspec.yaml').readAsStringSync();
    final dosyalar = RegExp(r'asset: (assets/fonts/\S+\.ttf)').allMatches(pubspec).map((m) => m[1]!).toList();
    expect(dosyalar, hasLength(6));
    for (final dosya in [...dosyalar, 'assets/lisanslar/OFL_Inter.txt', 'assets/lisanslar/OFL_SpaceGrotesk.txt']) {
      expect(File(dosya).existsSync(), isTrue, reason: dosya);
    }
  });
}
