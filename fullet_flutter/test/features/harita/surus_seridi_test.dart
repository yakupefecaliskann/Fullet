import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/harita/surus_modu.dart';
import 'package:fullet_flutter/models/station.dart';
import 'package:fullet_flutter/theme/pano.dart';

final _opet = Station.fromJson({
  'id': 'opet-1',
  'marka': 'Opet',
  'il': 'ISTANBUL',
  'enlem': 41,
  'boylam': 29,
  'visibility_status': 'visible',
  'fiyatlar': [
    {'yakit_tipi': 'Motorin', 'fiyat': '90,26', 'price_status': 'fresh'},
  ],
});

Future<List<String>> _kur(WidgetTester tester,
    {Station? hedef, bool araniyor = false}) async {
  final olaylar = <String>[];
  await tester.pumpWidget(MaterialApp(
    theme: PanoTema.acik(),
    home: Scaffold(
      body: SurusSeridi(
        targetStation: hedef,
        distanceKm: hedef == null ? null : 1.24,
        selectedFuel: 'Motorin',
        isFetchingStations: araniyor,
        onStationTap: (s) => olaylar.add('istasyon ${s.id}'),
        onDirections: (s) => olaylar.add('yol ${s.id}'),
        onClose: () => olaylar.add('kapat'),
      ),
    ),
  ));
  return olaylar;
}

void main() {
  testWidgets('en yakın istasyon, uzaklığı ve fiyatı; düğmeler çalışır',
      (tester) async {
    final olaylar = await _kur(tester, hedef: _opet);
    await tester.tap(find.text('En yakın: Opet · 1,2 km · 90,26 TL'));
    await tester.tap(find.byTooltip('Yol tarifi'));
    await tester.tap(find.byTooltip('Sürüş takibini kapat'));
    expect(olaylar, ['istasyon opet-1', 'yol opet-1', 'kapat']);
  });

  testWidgets('istasyon yoksa aranıyor mu, yok mu söylenir', (tester) async {
    await _kur(tester, araniyor: true);
    expect(find.text('Yakındaki istasyonlar aranıyor'), findsOneWidget);
    await _kur(tester);
    expect(find.text('Yakında Motorin fiyatı bilinen istasyon yok'),
        findsOneWidget);
    expect(find.byTooltip('Yol tarifi'), findsNothing);
  });
}
