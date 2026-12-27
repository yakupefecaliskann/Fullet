import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/bildirimler/bildirim_konulari.dart';
import 'package:fullet_flutter/features/bildirimler/bildirimler_ekrani.dart';
import 'package:fullet_flutter/services/notification_service.dart';
import 'package:fullet_flutter/theme/pano.dart';

import '../../data/yayin/ornek_yayin.dart';
import '../../data/yayin/sahte_sunucu.dart';
import '../../destek/saglayicilar.dart';
import 'sahte_abonelik.dart';

final _simdi = DateTime.utc(2026, 12, 22, 5, 25);

Future<void> _kur(
  WidgetTester tester, {
  SahteSunucu? sunucu,
  Map<String, Object> tercihler = const {
    'seciliIl': 'ISTANBUL',
    'defaultFuel': 'Motorin',
  },
  SahteAbonelik? abonelik,
  SahteIzin? izin,
  ThemeData? tema,
  double yazi = 1,
  bool bildirimSecildi = true,
}) async {
  await tester.pumpWidget(await saglayicilarla(
    MaterialApp(
      theme: tema ?? PanoTema.acik(),
      builder: (context, child) => MediaQuery.withClampedTextScaling(
          minScaleFactor: yazi, maxScaleFactor: yazi, child: child!),
      home: BildirimlerEkrani(saat: () => _simdi),
    ),
    istemci: (sunucu ?? SahteSunucu({'bildirimler.json': ornekAkis()})).istemci,
    tercihler: tercihler,
    abonelik: abonelik,
    izin: izin,
    bildirimSecildi: bildirimSecildi,
  ));
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('seçili yakıtların bildirimleri ve ili', (tester) async {
    final abonelik = SahteAbonelik();
    await _kur(tester, abonelik: abonelik);
    expect(find.textContaining('İlin: İstanbul.'), findsOneWidget);
    expect(find.text('Motorine 1,20 TL zam geldi'), findsOneWidget);
    expect(find.text('21 Ara · 31 sa önce'), findsOneWidget);
    expect(find.text("LPG'ye indirim bekleniyor"), findsNothing);
    expect(find.text('Bildirimleri aç'), findsNothing);

    await tester.tap(find.widgetWithText(FilterChip, 'LPG'));
    await tester.pumpAndSettle();
    expect(find.text("LPG'ye indirim bekleniyor"), findsOneWidget);
    expect(abonelik.aboneler, contains('il_istanbul_lpg'));
  });

  testWidgets('anahtarlar aboneliği değiştirir', (tester) async {
    final abonelik = SahteAbonelik();
    await _kur(tester, abonelik: abonelik);
    await tester.tap(find.text('Zam ya da indirim beklenince'));
    await tester.pumpAndSettle();
    expect(abonelik.aboneler, {'il_istanbul_motorin'});
    await tester.tap(find.text('Zam ya da indirim gelince'));
    await tester.pumpAndSettle();
    expect(abonelik.aboneler, isEmpty);
  });

  testWidgets('yakıt kalmayınca söylenir', (tester) async {
    await _kur(tester);
    await tester.tap(find.widgetWithText(FilterChip, 'Motorin'));
    await tester.pumpAndSettle();
    expect(find.text('Yakıt seçmezsen bildirim gelmez.'), findsOneWidget);
    expect(find.textContaining('henüz bildirim yok'), findsNothing);
  });

  testWidgets('telefonlara gönderilmeyen kayıt gösterilmez', (tester) async {
    for (final (alan, deger) in [('gonderim', 'kuru'), ('konu_sayisi', 0)]) {
      final akis = ornekAkis();
      for (final kayit in akis['bildirimler']! as List) {
        (kayit as Map)[alan] = deger;
      }
      await tester.pumpWidget(const SizedBox());
      await _kur(tester, sunucu: SahteSunucu({'bildirimler.json': akis}));
      expect(find.text('Motorine 1,20 TL zam geldi'), findsNothing);
      expect(
          find.text('Seçtiğin yakıtlarda henüz bildirim yok.'), findsOneWidget,
          reason: '$alan: $deger');
    }
  });

  testWidgets('hiç yanıtlamamış kullanıcıda anahtarlar kapalı', (tester) async {
    final abonelik = SahteAbonelik();
    await _kur(tester, abonelik: abonelik, bildirimSecildi: false);
    final anahtarlar =
        tester.widgetList<SwitchListTile>(find.byType(SwitchListTile));
    expect(anahtarlar.map((a) => a.value), [false, false]);
    expect(abonelik.belirtecIstegi, 0);
  });

  testWidgets('izin kapalıysa söylenir ve buradan açılır', (tester) async {
    final abonelik = SahteAbonelik();
    await _kur(tester, abonelik: abonelik, izin: SahteIzin(verildi: false));
    expect(abonelik.aboneler, isEmpty);
    await tester.tap(find.text('Bildirimleri aç'));
    await tester.pumpAndSettle();
    expect(find.text('Bildirimleri aç'), findsNothing);
    expect(abonelik.aboneler, hasLength(2));
  });

  testWidgets('yalnızca zam kanalı kapalıysa telefon ayarlarına gönderir',
      (tester) async {
    var acilan = 0;
    tester.binding.defaultBinaryMessenger
        .setMockMethodCallHandler(NotificationService.ayarKanali, (_) async {
      acilan++;
      return null;
    });
    await _kur(tester, izin: SahteIzin(kanalKapali: true));
    expect(find.textContaining('"Zam ve indirim" bildirimleri kapalı'),
        findsOneWidget);
    await tester.tap(find.text('Ayarları aç'));
    expect(acilan, 1);
  });

  testWidgets('abonelik uygulanamazsa ve il yoksa söylenir', (tester) async {
    await _kur(tester,
        tercihler: const {},
        abonelik: SahteAbonelik()..hata = StateError('ağ yok'));
    expect(find.textContaining('Seçimin henüz uygulanamadı'), findsOneWidget);
    expect(
        find.text('Fiyatlar ekranında ilini seçince başlar.'), findsOneWidget);
  });

  testWidgets('bildirimler okunamazsa söylenir; yenilenemeyince eldeki kalır',
      (tester) async {
    final sunucu = SahteSunucu({'bildirimler.json': 503});
    await _kur(tester, sunucu: sunucu);
    expect(find.text('Bildirimler okunamadı.'), findsOneWidget);

    Future<void> cek() async {
      await tester.fling(find.byType(ListView), const Offset(0, 300), 1000);
      await tester.pumpAndSettle();
    }

    sunucu.dosyalar['bildirimler.json'] = ornekAkis();
    await tester.tap(find.text('Yeniden dene'));
    await tester.pumpAndSettle();
    expect(find.text('Motorine 1,20 TL zam geldi'), findsOneWidget);
    sunucu.dosyalar['bildirimler.json'] = 503;
    await cek();
    expect(find.text('Motorine 1,20 TL zam geldi'), findsOneWidget);
    expect(find.textContaining('Yenilenemedi'), findsOneWidget);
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
          tema: tema(), yazi: 2, izin: SahteIzin(verildi: false));
      expect(tester.takeException(), isNull);
      await tester.fling(find.byType(ListView), const Offset(0, -3000), 3000);
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
    });
  }

  testWidgets('merkez açıkken yeniden açmak ikincisini eklemez',
      (tester) async {
    final gezgin = GlobalKey<NavigatorState>();
    await tester.pumpWidget(await saglayicilarla(
      MaterialApp(navigatorKey: gezgin, home: const Text('ana')),
      istemci: SahteSunucu({'bildirimler.json': ornekAkis()}).istemci,
    ));
    for (var i = 0; i < 2; i++) {
      BildirimlerEkrani.ac(gezgin.currentState!);
      await tester.pumpAndSettle();
      expect(find.byType(BildirimlerEkrani), findsOneWidget);
    }
    gezgin.currentState!.pop();
    await tester.pumpAndSettle();
    expect(find.text('ana'), findsOneWidget);
  });

  test('manifest kanalı uygulamanın kanalıyla aynı', () {
    final manifest =
        File('android/app/src/main/AndroidManifest.xml').readAsStringSync();
    expect(
        manifest,
        matches(RegExp(
            'default_notification_channel_id"\\s+android:value="$zamKanali"')));
  });
}
