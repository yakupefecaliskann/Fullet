import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/ayarlar/ayarlar_ekrani.dart';
import 'package:fullet_flutter/providers/tema_tercihi.dart';
import 'package:fullet_flutter/theme/pano.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

Future<TemaTercihi> _kur(WidgetTester tester,
    {double yazi = 1, Map<String, Object> tercihler = const {}}) async {
  SharedPreferences.setMockInitialValues(tercihler);
  final tema = await TemaTercihi.yukle();
  await tester.pumpWidget(ChangeNotifierProvider.value(
    value: tema,
    child: MaterialApp(
      theme: PanoTema.acik(),
      builder: (context, child) => MediaQuery.withClampedTextScaling(
          minScaleFactor: yazi, maxScaleFactor: yazi, child: child!),
      home: const AyarlarEkrani(),
    ),
  ));
  return tema;
}

void main() {
  testWidgets('tema seçilir ve telefona geri bırakılır', (tester) async {
    final tema = await _kur(tester);
    await tester.tap(find.text('Koyu'));
    await tester.pump();
    expect(tema.mod, ThemeMode.dark);
    await tester.tap(find.text('Telefonun teması'));
    await tester.pump();
    expect(tema.mod, ThemeMode.system);
  });

  testWidgets('kurulum kimliği kopyalanır', (tester) async {
    String? pano;
    tester.binding.defaultBinaryMessenger
        .setMockMethodCallHandler(SystemChannels.platform, (cagri) async {
      if (cagri.method == 'Clipboard.setData') {
        pano = (cagri.arguments as Map)['text'] as String;
      }
      return null;
    });
    await _kur(tester, tercihler: {'fullet_install_id': 'kimlik-1'});
    await tester.scrollUntilVisible(find.text('Kurulum kimliği'), 200,
        scrollable: find.byType(Scrollable).first);
    await tester.tap(find.text('Kurulum kimliği'));
    await tester.pumpAndSettle();
    expect(pano, 'kimlik-1');
    expect(find.text('Kurulum kimliği kopyalandı.'), findsOneWidget);
  });

  testWidgets('bağlantı açılamazsa adres söylenir', (tester) async {
    await _kur(tester);
    // Testte tarayıcı yok; platform yanıtı sahte saatin dışında gelir.
    await tester.runAsync(() async {
      await tester.tap(find.text('Bize yaz'));
      await Future<void>.delayed(const Duration(milliseconds: 100));
    });
    await tester.pumpAndSettle();
    expect(find.text('Açılamadı: fulletapp@gmail.com'), findsOneWidget);
  });

  testWidgets('320 dp, 2× yazı: taşma yok, hedefler 48 dp', (tester) async {
    tester.view.physicalSize = const Size(320, 640);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    await _kur(tester, yazi: 2);
    await tester.fling(find.byType(ListView), const Offset(0, -2000), 3000);
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
    await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
  });
}
