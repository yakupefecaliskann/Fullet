import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/haberler/haberler_ekrani.dart';
import 'package:fullet_flutter/theme/pano.dart';

import '../../data/yayin/ornek_yayin.dart';
import '../../data/yayin/sahte_sunucu.dart';
import '../../destek/saglayicilar.dart';

Future<void> _kur(WidgetTester tester, Map<String, Object?> ozet,
    {double yazi = 1}) async {
  tester.view.physicalSize = const Size(360, 1600);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  DateTime saat() => DateTime.utc(2026, 12, 22, 5);
  await tester.pumpWidget(await saglayicilarla(
    MaterialApp(
      theme: PanoTema.acik(),
      builder: (context, child) => MediaQuery.withClampedTextScaling(
          minScaleFactor: yazi, maxScaleFactor: yazi, child: child!),
      home: Scaffold(body: HaberlerEkrani(saat: saat)),
    ),
    istemci:
        SahteSunucu({'ozet.json': ozet, 'il/istanbul.json': ornekIl()}).istemci,
    // Özet cihazdaki kopyadan ya da çekip yenilemeyle gelir.
    tercihler: {'seciliIl': 'ISTANBUL'},
    saat: saat,
  ));
  await tester.fling(find.text('Haberler'), const Offset(0, 400), 1000);
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('beklenen, gerçekleşen ve başlıklar; yakıt seçilince süzülür',
      (tester) async {
    await _kur(tester, ornekOzet());
    expect(find.text("LPG'ye indirim bekleniyor"), findsOneWidget);
    expect(find.text('Motorine 1,20 TL zam'), findsOneWidget);
    expect(find.text('NTV · 17 sa önce'), findsOneWidget);

    await tester.tap(find.text('Motorin'));
    await tester.pumpAndSettle();
    expect(find.text("LPG'ye indirim bekleniyor"), findsNothing);
    expect(find.text('Motorine 1,20 TL zam'), findsOneWidget);
    expect(find.text('LPG’ye indirim geliyor'), findsNothing);
    // Yakıt adı vermeyen haber herkesi ilgilendirir.
    expect(find.text('Akaryakıta zam ve indirim haberleri'), findsOneWidget);
  });

  testWidgets('dokununca haber açılır; açılamazsa söylenir', (tester) async {
    final acilan = <Object?>[];
    const kanal =
        MethodChannel('plugins.flutter.io/url_launcher', StandardMethodCodec());
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(kanal,
        (cagri) async {
      acilan.add((cagri.arguments as Map)['url']);
      return false;
    });
    addTearDown(() => tester.binding.defaultBinaryMessenger
        .setMockMethodCallHandler(kanal, null));
    await _kur(tester, ornekOzet());
    await tester.tap(find.text('LPG’ye indirim geliyor'));
    await tester.pumpAndSettle();
    expect(acilan, ['https://ornek.test/lpg']);
    expect(find.text('Haber açılamadı.'), findsOneWidget);
  });

  testWidgets('uzun liste on başlıkla başlar, düğmeyle tamamlanır',
      (tester) async {
    final haber = (ornekOzet()['haberler']! as List).first as Map;
    await _kur(tester, {
      ...ornekOzet(),
      'haberler': [
        for (var i = 0; i < 12; i++) {...haber, 'baslik': 'Haber $i'},
      ],
    });
    expect(find.text('Haber 10'), findsNothing);
    await tester.tap(find.text('12 haberin tümünü göster'));
    await tester.pumpAndSettle();
    expect(find.text('Haber 11'), findsOneWidget);
  });

  testWidgets('eski yayında haber yok; boş bölümler söylenir, büyük yazı sığar',
      (tester) async {
    await _kur(
        tester,
        {
          ...ornekOzet()..remove('haberler'),
          'zam_akisi': <Object>[],
          'beklentiler': <Object>[],
        },
        yazi: 2);
    expect(find.textContaining('Şu an haberlerde beklenen'), findsOneWidget);
    expect(find.text('Son iki haftada fiyat değişmedi.'), findsOneWidget);
    expect(find.textContaining('haberi yok'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
}
