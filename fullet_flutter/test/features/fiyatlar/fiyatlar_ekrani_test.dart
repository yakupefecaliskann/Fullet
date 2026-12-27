import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/bildirimler/bildirimler_ekrani.dart';
import 'package:fullet_flutter/features/fiyatlar/fiyatlar_ekrani.dart';
import 'package:fullet_flutter/providers/user_preferences_provider.dart';
import 'package:fullet_flutter/theme/pano.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:provider/provider.dart';

import '../../data/yayin/ornek_yayin.dart';
import '../../data/yayin/sahte_sunucu.dart';
import '../../destek/saglayicilar.dart';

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
  SahteIzin? izin,
  bool bildirimSecildi = true,
  bool yerles = true,
  DateTime Function()? saatten,
  Map<String, Object> tercihler = const {},
}) async {
  DateTime saat() => saatten?.call() ?? simdi ?? _simdi;
  await tester.pumpWidget(await saglayicilarla(
    MaterialApp(
      theme: tema ?? PanoTema.acik(),
      builder: (context, child) => MediaQuery.withClampedTextScaling(
          minScaleFactor: yazi, maxScaleFactor: yazi, child: child!),
      home: Scaffold(body: FiyatlarEkrani(saat: saat)),
    ),
    istemci: istemci ?? SahteSunucu(_yayin()).istemci,
    tercihler: {
      'defaultFuel': yakit,
      if (il != null) 'seciliIl': il,
      ...tercihler,
    },
    saat: saat,
    izin: izin,
    bildirimSecildi: bildirimSecildi,
  ));
  await (yerles ? tester.pumpAndSettle() : tester.pump());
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
        find.byWidgetPredicate(
            (w) => w is Icon && w.semanticLabel == 'Fiyat değişmiş olabilir'),
        findsOneWidget,
        reason: 'yalnızca zamanı bilinmeyen satır uyarılır');
    expect(
        find.text('Motorin fiyatını bulamadığımız markalar: Aytemiz, '
            'Petrol Ofisi, Shell ve TotalEnergies.'),
        findsOneWidget);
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
    expect(find.text('Bu ilde benzin fiyatı bulamadık.'), findsOneWidget);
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
    expect(
        find.text('Hangi ilin fiyatlarını görmek istersin?'), findsOneWidget);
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

  testWidgets('görünürken dakikada bir ve öne gelince yenilenir, arkada durur',
      (tester) async {
    var simdi = _simdi;
    final sunucu = SahteSunucu(_yayin());
    await _kur(tester, istemci: sunucu.istemci, saatten: () => simdi);
    expect(sunucu.istekler, hasLength(2));

    Future<void> gecsin(Duration sure) async {
      simdi = simdi.add(sure);
      await tester.pump(const Duration(minutes: 1));
      await tester.pumpAndSettle();
    }

    await gecsin(const Duration(minutes: 11));
    expect(sunucu.istekler, hasLength(4));

    for (final durum in [
      AppLifecycleState.inactive,
      AppLifecycleState.hidden,
      AppLifecycleState.paused,
    ]) {
      tester.binding.handleAppLifecycleStateChanged(durum);
    }
    await gecsin(const Duration(hours: 1));
    expect(sunucu.istekler, hasLength(4), reason: 'arka planda durur');

    for (final durum in [
      AppLifecycleState.hidden,
      AppLifecycleState.inactive,
      AppLifecycleState.resumed,
    ]) {
      tester.binding.handleAppLifecycleStateChanged(durum);
    }
    await tester.pumpAndSettle();
    expect(sunucu.istekler, hasLength(6));
    expect(find.text('3 sa önce doğrulandı'), findsOneWidget);

    await gecsin(const Duration(minutes: 11));
    expect(sunucu.istekler, hasLength(8), reason: 'sayaç yeniden kurulur');
  });

  testWidgets('zam akışı okunamazsa fiyatlar kalır, yalnızca o söylenir',
      (tester) async {
    await _kur(tester,
        istemci: SahteSunucu({..._yayin(), 'ozet.json': 503}).istemci);
    expect(find.text('Zam akışı şu an okunamadı.'), findsOneWidget);
    expect(_iceren('61,89'), findsWidgets);
    expect(_iceren('Yenilenemedi'), findsNothing);
  });

  testWidgets('veri yokken okuma düşerse hata ve yeniden deneme',
      (tester) async {
    final sunucu = SahteSunucu({});
    await _kur(tester, istemci: sunucu.istemci);
    expect(_iceren('Fiyatlar şu an okunamadı'), findsOneWidget);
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
    await _kur(tester, istemci: MockClient((_) => bekle.future), yerles: false);
    expect(find.byType(CircularProgressIndicator), findsOneWidget);
    bekle.complete(http.Response('', 503));
    await tester.pumpAndSettle();
    expect(_iceren('Fiyatlar şu an okunamadı'), findsOneWidget);
  });

  testWidgets('yanıtlamamış kullanıcıya bildirim daveti; kapatılınca gider',
      (tester) async {
    await _kur(tester, bildirimSecildi: false);
    expect(find.text('Zam gelince haber verelim mi?'), findsOneWidget);
    await tester.tap(find.text('Şimdi değil'));
    await tester.pumpAndSettle();
    expect(find.text('Zam gelince haber verelim mi?'), findsNothing);
  });

  testWidgets('izin kaybolunca söylenir ve buradan açılır', (tester) async {
    await _kur(tester,
        izin: SahteIzin(verildi: false),
        tercihler: {'bildirimCalisiyordu': true});
    expect(find.text('Zam bildirimlerin gelmiyor'), findsOneWidget);
    await tester.tap(find.text('Bildirimleri aç'));
    await tester.pumpAndSettle();
    expect(find.text('Zam bildirimlerin gelmiyor'), findsNothing);
  });

  testWidgets('davetten izin verilince davet gider', (tester) async {
    await _kur(tester, izin: SahteIzin(verildi: false), bildirimSecildi: false);
    await tester.tap(find.text('Bildirimleri aç'));
    await tester.pumpAndSettle();
    expect(find.text('Zam gelince haber verelim mi?'), findsNothing);
    expect(find.byType(SnackBar), findsNothing);
  });

  testWidgets('Android izin penceresini göstermiyorsa ayarlara yönlendirir',
      (tester) async {
    await _kur(tester,
        izin: SahteIzin(verildi: false, sorulunca: false),
        bildirimSecildi: false);
    await tester.tap(find.text('Bildirimleri aç'));
    await tester.pumpAndSettle();
    expect(find.widgetWithText(SnackBarAction, 'Ayarlar'), findsOneWidget);
  });

  testWidgets('zil bildirim merkezini açar', (tester) async {
    await _kur(tester);
    await tester.tap(find.byTooltip('Bildirimler'));
    await tester.pumpAndSettle();
    expect(find.byType(BildirimlerEkrani), findsOneWidget);
  });

  for (final (ad, tema) in [
    ('açık', PanoTema.acik),
    ('koyu', PanoTema.koyu),
  ]) {
    testWidgets('320 dp, 2× yazı, $ad tema: taşma yok', (tester) async {
      tester.view.physicalSize = const Size(320, 640);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.reset);
      await _kur(tester,
          tema: tema(),
          yazi: 2,
          izin: SahteIzin(verildi: false),
          bildirimSecildi: false);
      expect(tester.takeException(), isNull);
      await tester.fling(find.byType(ListView), const Offset(0, -3000), 3000);
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
    });
  }

  for (final yazi in [1.0, 2.0]) {
    testWidgets('ekran okuyucu fiyatı markadan hemen sonra okur, yazı ×$yazi',
        (tester) async {
      await _kur(tester, yazi: yazi);
      final satir = tester.getSemantics(find.text('2 sa önce doğrulandı'));
      expect(satir.label, matches(RegExp(r'^[^,\n]+, 61,\d\d TL\n')));
      expect(RegExp(r'\d TL\n').allMatches(satir.label), hasLength(2),
          reason: 'fiyat bir kez, ardından il aralığı');
    });
  }
}
