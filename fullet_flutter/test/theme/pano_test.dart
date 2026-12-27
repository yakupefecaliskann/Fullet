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
  for (final (ad, r) in [
    ('açık', PanoRenkleri.acik),
    ('koyu', PanoRenkleri.koyu)
  ]) {
    group('$ad tema kontrastı', () {
      // Yazı: en az 4,5:1 (WCAG AA). Zemin, yüzey ve bölüm: yazının durabileceği
      // her yer.
      final yazilar = {
        'mürekkep': r.murekkep,
        'soluk': r.soluk,
        'zam': r.zam,
        'indirim': r.indirim,
        'hata': r.hata,
      };
      for (final MapEntry(key: yaziAdi, value: yazi) in yazilar.entries) {
        for (final (zeminAdi, zemin) in [
          ('zemin', r.zemin),
          ('yüzey', r.yuzey),
          ('bölüm', r.bolum)
        ]) {
          test('$yaziAdi / $zeminAdi ≥ 4,5', () {
            expect(kontrast(yazi, zemin), greaterThanOrEqualTo(4.5));
          });
        }
      }

      test('marka üstü yazı ≥ 7 (ana eylem düğmesi)', () {
        expect(kontrast(r.markaUstu, r.marka), greaterThanOrEqualTo(7));
      });

      test('indirim, kendi zemininde ≥ 4,5', () {
        expect(kontrast(r.indirim, r.indirimZemin), greaterThanOrEqualTo(4.5));
      });

      test('su karadan ayrılır (≥ 1,25)', () {
        expect(kontrast(r.su, r.harita), greaterThanOrEqualTo(1.25));
      });

      test('marka zeminden ayrılır (≥ 3: düğme ve seçili sekme)', () {
        for (final zemin in [r.zemin, r.yuzey, r.bolum]) {
          expect(kontrast(r.marka, zemin), greaterThanOrEqualTo(3));
        }
      });

      test('fark rengi: artış zam, düşüş indirim, sıfır soluk', () {
        expect(r.farkRengi(2.1), r.zam);
        expect(r.farkRengi(-0.5), r.indirim);
        expect(r.farkRengi(0), r.soluk);
      });
    });
  }

  // Token çiftleri yetmez: temanın bir bileşene atadığı renkler de token
  // kuralını çiğneyebilir (F2 kapısı: koyu snackbar eylemi 1,68:1, form hata
  // yazısı 4,0:1 idi).
  for (final (ad, tema) in [
    ('açık', PanoTema.acik()),
    ('koyu', PanoTema.koyu())
  ]) {
    group('$ad tema: bileşenlere atanan çiftler', () {
      final sema = tema.colorScheme;
      void yazi(String ne, Color? on, Color? arka, {double sinir = 4.5}) {
        test('$ne ≥ $sinir', () {
          expect(on, isNotNull);
          expect(arka, isNotNull);
          expect(kontrast(on!, arka!), greaterThanOrEqualTo(sinir));
        });
      }

      yazi('onSurface / surface', sema.onSurface, sema.surface);
      yazi('onSurfaceVariant / surface', sema.onSurfaceVariant, sema.surface);
      yazi('onPrimary / primary', sema.onPrimary, sema.primary);
      yazi('onSecondary / secondary', sema.onSecondary, sema.secondary);
      for (final (zeminAdi, zemin) in [
        ('surface', sema.surface),
        ('scaffold', tema.scaffoldBackgroundColor),
        ('surfaceContainerHighest', sema.surfaceContainerHighest),
      ]) {
        yazi('error / $zeminAdi (form hata yazısı)', sema.error, zemin);
      }
      yazi('onError / error', sema.onError, sema.error);
      yazi('form hata stili / surface',
          tema.inputDecorationTheme.errorStyle?.color, sema.surface);
      yazi('form ipucu / surface', tema.inputDecorationTheme.hintStyle?.color,
          sema.surface);
      final snack = tema.snackBarTheme;
      yazi('snackbar yazısı', snack.contentTextStyle?.color,
          snack.backgroundColor);
      yazi('snackbar eylemi', snack.actionTextColor, snack.backgroundColor);
      final nav = tema.navigationBarTheme;
      yazi('sekme etiketi', nav.labelTextStyle?.resolve({})?.color,
          nav.backgroundColor);
      yazi(
          'seçili sekme ikonu',
          nav.iconTheme?.resolve({WidgetState.selected})?.color,
          nav.indicatorColor);
      final cip = tema.chipTheme;
      yazi('çip etiketi', cip.labelStyle?.color, cip.backgroundColor);
      // ChoiceChip secondaryLabelStyle'ı, FilterChip labelStyle'ı kullanır.
      yazi('seçili ChoiceChip etiketi', cip.secondaryLabelStyle?.color,
          cip.selectedColor);
      yazi(
          'seçili FilterChip etiketi',
          WidgetStateProperty.resolveAs(
              cip.labelStyle?.color, {WidgetState.selected}),
          cip.selectedColor);
      final sayfa = tema.bottomSheetTheme;
      yazi('alt sayfa tutamacı', sayfa.dragHandleColor, sayfa.backgroundColor,
          sinir: 3);

      test('1.0.x ekranlarını bozan varsayılanlar kapalı', () {
        // Harita araması dolguyu temadan alıp okunmaz oluyordu; alt sayfalar
        // kendi tutamacını çiziyor, tema ikincisini ekliyordu.
        expect(tema.inputDecorationTheme.filled, isFalse);
        expect(sayfa.showDragHandle, isNot(true));
      });
    });
  }

  test(
      'ana eylem marka zemininde, metin düğmesi mürekkep: mavi yalnızca ana eylem',
      () {
    final tema = PanoTema.acik();
    expect(tema.colorScheme.primary, PanoRenkleri.acik.murekkep);
    final dolu = tema.filledButtonTheme.style!;
    expect(dolu.backgroundColor!.resolve({}), PanoRenkleri.acik.marka);
    expect(dolu.foregroundColor!.resolve({}), PanoRenkleri.acik.markaUstu);
    expect(tema.textButtonTheme.style!.foregroundColor!.resolve({}),
        PanoRenkleri.acik.murekkep);
  });

  test('temalar Pano uzantısını ve yazı tiplerini taşır', () {
    for (final (tema, r) in [
      (PanoTema.acik(), PanoRenkleri.acik),
      (PanoTema.koyu(), PanoRenkleri.koyu)
    ]) {
      expect(tema.extension<PanoRenkleri>(), same(r));
      expect(tema.scaffoldBackgroundColor, r.zemin);
      expect(tema.textTheme.displaySmall!.fontFamily, PanoYazi.baslik);
      expect(tema.textTheme.bodyLarge!.fontFamily, PanoYazi.metin);
      expect(tema.textTheme.bodyLarge!.color, r.murekkep);
    }
    expect(PanoTema.koyu().brightness, Brightness.dark);
  });

  testWidgets(
      'context.pano, uzantısız iç içe temada parlaklığa uygun paleti verir',
      (tester) async {
    final paletler = <PanoRenkleri>[];
    for (final parlaklik in [Brightness.light, Brightness.dark]) {
      await tester.pumpWidget(Theme(
        data: ThemeData(brightness: parlaklik),
        child: Builder(builder: (c) {
          paletler.add(c.pano);
          return const SizedBox();
        }),
      ));
    }
    expect(paletler, [same(PanoRenkleri.acik), same(PanoRenkleri.koyu)]);
  });

  test('rakam stili eşit genişlikli rakam kullanır', () {
    final stil = PanoYazi.rakam(32);
    expect(stil.fontFamily, PanoYazi.baslik);
    expect(stil.fontFeatures, contains(const FontFeature.tabularFigures()));
  });

  test('lerp ve copyWith her alanı kendi yerine bağlar', () {
    const acik = PanoRenkleri.acik;
    const koyu = PanoRenkleri.koyu;
    // Açık ve koyu paletlerde ayrı değerli alanlar yanlış bağlamayı yakalar.
    expect(_renkler(acik.lerp(koyu, 0)), _renkler(acik));
    expect(_renkler(acik.lerp(koyu, 1)), _renkler(koyu));
    expect(_renkler(acik.copyWith()), _renkler(acik));
    expect(acik.copyWith(zam: const Color(0xFF000000)).zam,
        const Color(0xFF000000));
  });

  test('harita stili Pano renklerini kullanır ve geçerli JSON', () {
    for (final r in [PanoRenkleri.acik, PanoRenkleri.koyu]) {
      final kurallar = jsonDecode(PanoTema.haritaStili(r)) as List<dynamic>;
      String renk(String tur, String oge) => (kurallar.firstWhere(
            (k) => k['featureType'] == tur && k['elementType'] == oge,
          )['stylers'] as List<dynamic>)
              .first['color'] as String;
      expect(renk('water', 'geometry'), panoHex(r.su));
      expect(renk('road', 'geometry'), panoHex(r.yol));
    }
  });

  test('pubspec\'teki her yazı tipi dosyası ve lisansı var', () {
    final pubspec = File('pubspec.yaml').readAsStringSync();
    final dosyalar = RegExp(r'asset: (assets/fonts/\S+\.ttf)')
        .allMatches(pubspec)
        .map((m) => m[1]!)
        .toList();
    expect(dosyalar, hasLength(6));
    for (final dosya in [
      ...dosyalar,
      'assets/lisanslar/OFL_Inter.txt',
      'assets/lisanslar/OFL_SpaceGrotesk.txt'
    ]) {
      expect(File(dosya).existsSync(), isTrue, reason: dosya);
    }
  });
}

List<Color> _renkler(PanoRenkleri r) => [
      r.zemin, r.yuzey, r.bolum, r.murekkep, r.soluk, r.cizgi, r.marka,
      r.markaUstu, r.zam, //
      r.indirim, r.indirimZemin, r.harita, r.yol, r.su, r.hata, r.iyi, r.uyari,
      r.kotu,
    ];
