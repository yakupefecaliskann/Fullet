import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/harita/harita_dugmeleri.dart';
import 'package:fullet_flutter/features/harita/harita_filtreleri.dart';
import 'package:fullet_flutter/theme/pano.dart';
import 'package:fullet_flutter/utils/brand_utils.dart';

Future<void> _pompala(WidgetTester tester, Widget govde, {double yazi = 1}) =>
    tester.pumpWidget(MaterialApp(
      theme: PanoTema.acik(),
      builder: (context, child) => MediaQuery.withClampedTextScaling(
          minScaleFactor: yazi, maxScaleFactor: yazi, child: child!),
      home: Scaffold(body: govde),
    ));

void main() {
  testWidgets('düğme: 48 dp, adı okunur, beklerken ikon yerine gösterge',
      (tester) async {
    var basildi = 0;
    Widget dugme({bool bekliyor = false}) => Center(
          child: HaritaDugmesi(
              ikon: Icons.my_location,
              ipucu: 'Konumuma git',
              bekliyor: bekliyor,
              basildi: () => basildi++),
        );
    await _pompala(tester, dugme());
    await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
    await expectLater(tester, meetsGuideline(labeledTapTargetGuideline));
    await tester.tap(find.byIcon(Icons.my_location));
    expect(basildi, 1);

    await _pompala(tester, dugme(bekliyor: true));
    expect(find.byIcon(Icons.my_location), findsNothing);
    expect(find.byType(CircularProgressIndicator), findsOneWidget);
  });

  testWidgets('marka çipleri: seçim, temizleme ve verisi olmayan marka',
      (tester) async {
    final olaylar = <String>[];
    await _pompala(
      tester,
      MarkaFiltreCubugu(
        selectedBrands: const {'opet'},
        availableBrandKeys: const {'opet'},
        onClear: () => olaylar.add('temizle'),
        onToggle: olaylar.add,
      ),
      yazi: 2,
    );
    expect(tester.takeException(), isNull);
    expect(find.byType(FilterChip), findsNWidgets(brandOptions.length + 1));
    expect(
        tester
            .widgetList<FilterChip>(find.byType(FilterChip))
            .where((cip) => cip.selected),
        hasLength(1));
    expect(find.bySemanticsLabel('Shell, şu anda veri yok'), findsOneWidget);
    await tester.tap(find.text('Shell'));
    await tester.tap(find.text('Tümü'));
    expect(olaylar, ['shell', 'temizle']);
  });
}
