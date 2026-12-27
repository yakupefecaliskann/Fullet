import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/harita/surus_seridi.dart';
import 'package:fullet_flutter/models/station.dart';
import 'package:fullet_flutter/theme/pano.dart';

Station _opetKur(String durum) => Station.fromJson({
      'id': 'opet-1',
      'marka': 'Opet',
      'il': 'ISTANBUL',
      'enlem': 41,
      'boylam': 29,
      'visibility_status': 'visible',
      'fiyatlar': [
        {'yakit_tipi': 'Motorin', 'fiyat': '90,26', 'price_status': durum},
      ],
    });

final _opet = _opetKur('fresh');

Future<List<String>> _kur(WidgetTester tester,
    {Station? hedef,
    bool araniyor = false,
    bool yaklasik = false,
    bool hata = false}) async {
  final olaylar = <String>[];
  await tester.pumpWidget(MaterialApp(
    theme: PanoTema.acik(),
    home: Scaffold(
      body: SurusSeridi(
        targetStation: hedef,
        distanceKm: hedef == null ? null : 1.24,
        yaklasik: yaklasik,
        istasyonHatasi: hata,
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
    await tester.tap(find.text('En yakın: Opet · 1,2\u00A0km · 90,26\u00A0TL'));
    await tester.tap(find.byTooltip('Yol tarifi'));
    await tester.tap(find.byTooltip('Sürüş takibini kapat'));
    expect(olaylar, ['istasyon opet-1', 'yol opet-1', 'kapat']);
  });

  testWidgets('yaklaşık konumda uzaklık kesinmiş gibi yazılmaz',
      (tester) async {
    await _kur(tester, hedef: _opet, yaklasik: true);
    expect(find.text('Sürüş takibi açık · konumun yaklaşık'), findsOneWidget);
    expect(find.text('En yakın: Opet · yaklaşık 1\u00A0km · 90,26\u00A0TL'),
        findsOneWidget);
  });

  testWidgets('eski fiyat güncelmiş gibi yazılmaz', (tester) async {
    await _kur(tester, hedef: _opetKur('stale'));
    expect(
        find.text(
            'En yakın: Opet · 1,2\u00A0km · 90,26\u00A0TL, değişmiş olabilir'),
        findsOneWidget);
  });

  testWidgets('istasyon yoksa aranıyor mu, yok mu söylenir', (tester) async {
    await _kur(tester, araniyor: true);
    expect(find.text('Yakındaki istasyonlar aranıyor'), findsOneWidget);
    await _kur(tester);
    expect(find.text('Çevrende motorin fiyatını bildiğimiz istasyon yok'),
        findsOneWidget);
    await _kur(tester, hata: true);
    expect(find.text('İstasyonlar okunamadı'), findsOneWidget);
    expect(find.byTooltip('Yol tarifi'), findsNothing);
  });
}
