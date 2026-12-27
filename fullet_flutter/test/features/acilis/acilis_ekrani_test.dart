import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/acilis/acilis_ekrani.dart';
import 'package:fullet_flutter/features/acilis/ilk_acilis.dart';
import 'package:fullet_flutter/features/fiyatlar/fiyatlar_ekrani.dart';
import 'package:fullet_flutter/features/fiyatlar/konumdan_il.dart';
import 'package:fullet_flutter/models/station.dart';
import 'package:fullet_flutter/theme/pano.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../data/yayin/ornek_yayin.dart';
import '../../data/yayin/sahte_sunucu.dart';
import '../../destek/saglayicilar.dart';
import '../bildirimler/sahte_abonelik.dart';

const _konumYok = (il: null, sorun: KonumdanIlSorunu.konumYok);

class _BozukIzin extends SahteIzin {
  _BozukIzin() : super(verildi: false);

  @override
  bool get sorulunca => throw PlatformException(code: 'izin');
}

Future<void> _kur(
  WidgetTester tester, {
  FutureOr<KonumdanIlSonucu> konum = _konumYok,
  SahteAbonelik? abonelik,
  SahteIzin? izin,
  ThemeData? tema,
  double yazi = 1,
}) async {
  await tester.pumpWidget(await saglayicilarla(
    MaterialApp(
      theme: tema ?? PanoTema.acik(),
      builder: (context, child) => MediaQuery.withClampedTextScaling(
          minScaleFactor: yazi, maxScaleFactor: yazi, child: child!),
      home: AcilisEkrani(ilBul: () async => konum),
    ),
    istemci: SahteSunucu({
      'ozet.json': ornekOzet(),
      'il/istanbul.json': ornekIl(),
    }).istemci,
    abonelik: abonelik,
    izin: izin,
    ilkAcilisTamam: false,
  ));
  await tester.pumpAndSettle();
}

Future<void> _basla(WidgetTester tester) async {
  await tester.tap(find.text('Başla'));
  await tester.pumpAndSettle();
}

Station _istasyon(String il, double? enlem) => Station(
      id: il,
      brand: 'Opet',
      name: 'Opet',
      city: il,
      district: '',
      latitude: enlem,
      longitude: 29,
      isActive: true,
      visibilityStatus: 'visible',
      prices: const [],
    );

void main() {
  testWidgets('il, yakıt ve bildirim seçilip başlanır', (tester) async {
    final abonelik = SahteAbonelik();
    await _kur(tester,
        konum: (il: 'ISTANBUL', sorun: null),
        abonelik: abonelik,
        izin: SahteIzin(verildi: false));
    await tester.tap(find.text('Konumumdan bul'));
    await tester.pumpAndSettle();
    expect(find.text('İstanbul'), findsOneWidget);
    await tester.tap(find.text('LPG'));
    await tester.pumpAndSettle();
    expect(abonelik.istekler, isEmpty, reason: 'seçim bitmeden abone olunmaz');

    await _basla(tester);
    expect(find.byType(FiyatlarEkrani), findsOneWidget);
    expect(find.byType(AcilisEkrani), findsNothing);
    expect(abonelik.aboneler, {'il_istanbul_lpg', 'beklenti_lpg'});
    final prefs = await SharedPreferences.getInstance();
    expect(prefs.getBool(ilkAcilisAnahtari), isTrue);
  });

  testWidgets('hiçbir şey seçmeden başlanır; ili Fiyatlar sorar',
      (tester) async {
    await _kur(tester);
    await _basla(tester);
    expect(
        find.text('Hangi ilin fiyatlarını görmek istersin?'), findsOneWidget);
  });

  testWidgets('izin penceresi hata verse de ana ekrana geçilir',
      (tester) async {
    await _kur(tester, izin: _BozukIzin());
    await _basla(tester);
    expect(find.byType(FiyatlarEkrani), findsOneWidget);
  });

  testWidgets('bildirim istemeyen abone olmaz ve yeniden sorulmaz',
      (tester) async {
    // İzin Android 12 ve öncesinde baştan verilidir.
    for (final verildi in [true, false]) {
      final abonelik = SahteAbonelik();
      final izin = SahteIzin(verildi: verildi);
      await tester.pumpWidget(const SizedBox());
      await _kur(tester, abonelik: abonelik, izin: izin);
      await tester.tap(find.text('Zam gelince haber ver'));
      await tester.pump();
      await _basla(tester);
      expect(abonelik.istekler, isEmpty, reason: 'izin: $verildi');
      expect(izin.verildi, verildi, reason: 'izin sorulmaz');
      expect(find.text('Zam gelince haber verelim mi?'), findsNothing);
    }
  });

  testWidgets('konum bulunamazsa söylenir, listeden seçilir', (tester) async {
    await _kur(tester);
    await tester.tap(find.text('Konumumdan bul'));
    await tester.pumpAndSettle();
    expect(find.textContaining('Konumun bulunamadı'), findsOneWidget);
    await tester.tap(find.text('İlini listeden seç'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(ListTile, 'Adana'));
    await tester.pumpAndSettle();
    expect(find.text('Adana'), findsOneWidget);
  });

  testWidgets('konum aranırken listeden seçilen il ezilmez', (tester) async {
    final konum = Completer<KonumdanIlSonucu>();
    await _kur(tester, konum: konum.future);
    await tester.tap(find.text('Konumumdan bul'));
    await tester.pump();
    expect(find.text('Konumun aranıyor'), findsOneWidget);
    await tester.tap(find.text('İlini listeden seç'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(ListTile, 'Adana'));
    await tester.pumpAndSettle();
    konum.complete((il: 'ISTANBUL', sorun: null));
    await tester.pumpAndSettle();
    expect(find.text('Adana'), findsOneWidget);
    expect(find.text('İstanbul'), findsNothing);
  });

  for (final (ad, tema) in [
    ('açık', PanoTema.acik),
    ('koyu', PanoTema.koyu),
  ]) {
    testWidgets('320 dp, 2× yazı, $ad tema: taşma yok', (tester) async {
      tester.view.physicalSize = const Size(320, 640);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.reset);
      await _kur(tester, tema: tema(), yazi: 2);
      expect(tester.takeException(), isNull);
      await tester.fling(find.byType(ListView), const Offset(0, -3000), 3000);
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
    });
  }

  test('en yakın istasyonun ili; bilinmeyen il ve konumsuz istasyon atlanır',
      () {
    expect(
        enYakinIl([
          _istasyon('KOCAELI', 41.3),
          _istasyon('ISTANBUL', 41.1),
          _istasyon('BILINMEYEN', 41),
          _istasyon('ANKARA', null),
        ], 41, 29),
        'ISTANBUL');
    expect(enYakinIl([], 41, 29), isNull);
  });
}
