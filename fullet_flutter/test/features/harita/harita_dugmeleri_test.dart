import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/harita/harita_dugmeleri.dart';
import 'package:fullet_flutter/providers/tema_tercihi.dart';
import 'package:fullet_flutter/theme/pano.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  testWidgets(
      'tema düğmesi açık ile koyu arasında geçer, uzun basış telefona döndürür',
      (tester) async {
    tester.platformDispatcher.platformBrightnessTestValue = Brightness.light;
    addTearDown(tester.platformDispatcher.clearPlatformBrightnessTestValue);
    SharedPreferences.setMockInitialValues({});
    final tercih = await TemaTercihi.yukle();

    await tester.pumpWidget(ChangeNotifierProvider.value(
      value: tercih,
      child: Builder(
        builder: (context) => MaterialApp(
          theme: PanoTema.acik(),
          darkTheme: PanoTema.koyu(),
          themeMode: context.watch<TemaTercihi>().mod,
          home: const Scaffold(body: Center(child: TemaDugmesi())),
        ),
      ),
    ));
    expect(find.byIcon(Icons.dark_mode_rounded), findsOneWidget);

    await tester.tap(find.byType(TemaDugmesi));
    await tester.pumpAndSettle();
    expect(tercih.mod, ThemeMode.dark);
    expect(find.byIcon(Icons.light_mode_rounded), findsOneWidget);

    await tester.tap(find.byType(TemaDugmesi));
    await tester.pumpAndSettle();
    expect(tercih.mod, ThemeMode.light);

    await tester.longPress(find.byType(TemaDugmesi));
    await tester.pump();
    expect(tercih.mod, ThemeMode.system);
    expect(find.text('Tema telefonun ayarını takip ediyor'), findsOneWidget);
  });
}
