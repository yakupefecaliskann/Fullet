import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/data/yayin/yayin_deposu.dart';
import 'package:fullet_flutter/features/fiyatlar/fiyatlar_denetleyicisi.dart';
import 'package:fullet_flutter/features/fiyatlar/fiyatlar_ekrani.dart';
import 'package:fullet_flutter/providers/user_preferences_provider.dart';
import 'package:fullet_flutter/theme/pano.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../data/yayin/ornek_yayin.dart';
import '../../data/yayin/sahte_sunucu.dart';

final _simdi = DateTime.utc(2026, 12, 22, 5, 25);

Map<String, Object> _yayin() => {
      'ozet.json': ornekOzet(),
      'il/istanbul.json': ornekIl(),
      'il/ankara.json': {...ornekIl(), 'il': 'ANKARA', 'ad': 'Ankara'},
    };

Future<void> _kur(
  WidgetTester tester, {
  http.Client? istemci,
  String? il = 'ISTANBUL',
  String yakit = 'Motorin',
  DateTime? simdi,
  ThemeData? tema,
  double yazi = 1,
}) async {
  SharedPreferences.setMockInitialValues(
      {'defaultFuel': yakit, if (il != null) 'seciliIl': il});
  final prefs = await SharedPreferences.getInstance();
  await tester.pumpWidget(MultiProvider(
    providers: [
      ChangeNotifierProvider(create: (_) => UserPreferencesProvider()),
      ChangeNotifierProvider(
        create: (_) => FiyatlarDenetleyicisi(
          depo: YayinDeposu(
              istemci: istemci ?? SahteSunucu(_yayin()).istemci,
              tercihler: prefs,
              kok: ornekKok),
          tercihler: prefs,
          saat: () => simdi ?? _simdi,
        ),
      ),
    ],
    child: MaterialApp(
      theme: tema ?? PanoTema.acik(),
      builder: (context, child) => MediaQuery.withClampedTextScaling(
          minScaleFactor: yazi, maxScaleFactor: yazi, child: child!),
      home: Scaffold(body: FiyatlarEkrani(saat: () => simdi ?? _simdi)),
    ),
  ));
  await tester.pumpAndSettle();
}

/// Text.rich dahil, metni [parca] içeren yazı.
Finder _iceren(String parca) => find.textContaining(parca, findRichText: true);

void main() {
  testWidgets('seçili ilde seçili yakıtın fiyatları ve açıklamaları',
      (tester) async {
    await _kur(tester);
    expect(find.text('İstanbul'), findsOneWidget);
    expect(_iceren('61,89'), findsWidgets);
    expect(find.text('2 sa önce doğrulandı'), findsOneWidget);
    expect(find.text('İl içinde 61,79–61,89 TL'), findsOneWidget);
    expect(find.text('1,20 TL zam · 21 Ara'), findsOneWidget);
    expect(find.text('Ne zaman doğrulandığı bilinmiyor'), findsOneWidget);
    expect(
        _iceren('Bu ilde Motorin fiyatı olmayan markalar: '), findsOneWidget);
    expect(_iceren('il düzeyinde yayımlar'), findsOneWidget);
    expect(_iceren('değişmiş olabilir'), findsNothing);
  });

  testWidgets('yakıt seçimi listeyi ve genel yakıt tercihini değiştirir',
      (tester) async {
    await _kur(tester);
    await tester.tap(find.text('LPG'));
    await tester.pumpAndSettle();
    expect(_iceren('29,49'), findsOneWidget);
    expect(_iceren('61,89'), findsNothing);
    final baglam = tester.element(find.byType(FiyatlarEkrani));
    expect(baglam.read<UserPreferencesProvider>().selectedFuel, 'LPG');

    await tester.tap(find.text('Benzin'));
    await tester.pumpAndSettle();
    expect(find.text('Bu ilde Benzin fiyatı yok.'), findsOneWidget);
  });

  testWidgets('il araması Türkçe harf ayırmaz; seçilen il açılır',
      (tester) async {
    await _kur(tester);
    await tester.tap(find.text('İstanbul'));
    await tester.pumpAndSettle();
    expect(find.byIcon(Icons.check), findsOneWidget);
    await tester.enterText(find.byType(TextField), 'istan');
    await tester.pump();
    expect(find.widgetWithText(ListTile, 'İstanbul'), findsOneWidget);
    expect(find.widgetWithText(ListTile, 'Ankara'), findsNothing);
    await tester.enterText(find.byType(TextField), 'xyz');
    await tester.pump();
    expect(find.text('Bu adla il yok.'), findsOneWidget);
    await tester.enterText(find.byType(TextField), '');
    await tester.pump();
    await tester.tap(find.widgetWithText(ListTile, 'Ankara'));
    await tester.pumpAndSettle();
    expect(find.text('Ankara'), findsOneWidget);
    expect(find.text('İstanbul'), findsNothing);
  });

  testWidgets('il seçilmemişken ekran ili sorar', (tester) async {
    await _kur(tester, il: null);
    expect(find.text('Hangi ilin fiyatlarını göstereyim?'), findsOneWidget);
    await tester.tap(find.widgetWithText(FilledButton, 'İl seç'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(ListTile, 'Ankara'));
    await tester.pumpAndSettle();
    expect(_iceren('61,89'), findsWidgets);
  });

  testWidgets('18 saatten eski doğrulama ekranın üstünde söylenir',
      (tester) async {
    // En yeni Motorin doğrulaması 03.24.41Z.
    final dogrulama = DateTime.utc(2026, 12, 22, 3, 24, 41);
    await _kur(tester, simdi: dogrulama.add(const Duration(hours: 18)));
    expect(_iceren('değişmiş olabilir'), findsNothing);
    await tester.pumpWidget(const SizedBox());
    await _kur(tester,
        simdi: dogrulama.add(const Duration(hours: 18, minutes: 1)));
    expect(
        find.text('Fiyatlar en son 18 sa önce doğrulandı; değişmiş olabilir.'),
        findsOneWidget);
  });

  testWidgets('veri yokken okuma düşerse hata ve yeniden deneme',
      (tester) async {
    final sunucu = SahteSunucu({});
    await _kur(tester, istemci: sunucu.istemci);
    expect(_iceren('Fiyatlar okunamadı'), findsOneWidget);
    sunucu.dosyalar.addAll(_yayin());
    await tester.tap(find.text('Yeniden dene'));
    await tester.pumpAndSettle();
    expect(_iceren('61,89'), findsWidgets);
  });

  testWidgets('eldeki veri varken yenileme düşerse fiyatlar kalır ve söylenir',
      (tester) async {
    final sunucu = SahteSunucu(_yayin());
    await _kur(tester, istemci: sunucu.istemci);
    sunucu.dosyalar['il/istanbul.json'] = 503;
    await tester.fling(find.byType(ListView), const Offset(0, 300), 1000);
    await tester.pumpAndSettle();
    expect(find.text('Yenilenemedi, son okunan fiyatlar gösteriliyor.'),
        findsOneWidget);
    expect(_iceren('61,89'), findsWidgets);
  });

  testWidgets('okuma sürerken gösterge', (tester) async {
    final bekle = Completer<http.Response>();
    SharedPreferences.setMockInitialValues({'seciliIl': 'ISTANBUL'});
    final prefs = await SharedPreferences.getInstance();
    await tester.pumpWidget(MultiProvider(
      providers: [
        ChangeNotifierProvider(create: (_) => UserPreferencesProvider()),
        ChangeNotifierProvider(
          create: (_) => FiyatlarDenetleyicisi(
            depo: YayinDeposu(
                istemci: MockClient((_) => bekle.future),
                tercihler: prefs,
                kok: ornekKok),
            tercihler: prefs,
          ),
        ),
      ],
      child: MaterialApp(
          theme: PanoTema.acik(), home: const Scaffold(body: FiyatlarEkrani())),
    ));
    await tester.pump();
    expect(find.byType(CircularProgressIndicator), findsOneWidget);
    bekle.complete(http.Response('', 503));
    await tester.pumpAndSettle();
    expect(_iceren('Fiyatlar okunamadı'), findsOneWidget);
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
}
