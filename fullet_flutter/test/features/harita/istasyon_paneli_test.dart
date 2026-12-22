import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/harita/istasyon_paneli.dart';
import 'package:fullet_flutter/models/station.dart';
import 'package:fullet_flutter/theme/pano.dart';

Station _istasyon(Map<String, String> durumlar,
        {String marka = 'Opet', String kapsam = 'regional'}) =>
    Station.fromJson({
      'id': '1',
      'marka': marka,
      'il': 'ISTANBUL',
      'ilce': 'Kadıköy',
      'enlem': 41,
      'boylam': 29,
      'visibility_status': 'visible',
      'fiyatlar': [
        for (final MapEntry(:key, :value) in durumlar.entries)
          {
            'yakit_tipi': key,
            'fiyat': '75,04',
            'price_status': value,
            'fiyat_kapsami': kapsam,
          },
      ],
    });

Future<List<String>> _kur(WidgetTester tester, Station istasyon,
    {bool favori = false, double? km = 1.24}) async {
  final olaylar = <String>[];
  await tester.pumpWidget(MaterialApp(
    theme: PanoTema.koyu(),
    home: Scaffold(
      body: IstasyonPaneli(
        istasyon: istasyon,
        secilenYakit: 'Kursunsuz 95',
        uzaklikKm: km,
        favori: favori,
        favoriDegisti: () => olaylar.add('favori'),
        yolTarifi: () => olaylar.add('yol'),
        kapat: () => olaylar.add('kapat'),
      ),
    ),
  ));
  return olaylar;
}

void main() {
  testWidgets('yer, üç yakıt, kaynak; düğmeler doğru eylemi çağırır',
      (tester) async {
    final olaylar = await _kur(
        tester, _istasyon({'Kursunsuz 95': 'fresh', 'Motorin': 'unknown'}));
    expect(find.text('Kadıköy · İstanbul · 1,2 km'), findsOneWidget);
    expect(find.text('75,04 TL'), findsOneWidget);
    expect(find.text('Fiyat yok'), findsNWidgets(2),
        reason: 'doğrulanmamış motorin ve hiç olmayan LPG');
    expect(find.textContaining('Markanın bu il için bildirdiği fiyat'),
        findsOneWidget);
    expect(find.textContaining('doğrulanamadı'), findsNothing);
    await tester.tap(find.byTooltip('Favorilere ekle'));
    await tester.tap(find.text('Yol tarifi'));
    await tester.tap(find.byTooltip('Kapat'));
    expect(olaylar, ['favori', 'yol', 'kapat']);
    await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
    await expectLater(tester, meetsGuideline(textContrastGuideline));
  });

  testWidgets('bayat fiyat söylenir; favori ve konumsuz hâl', (tester) async {
    await _kur(tester, _istasyon({'Kursunsuz 95': 'stale'}),
        favori: true, km: null);
    expect(find.textContaining('bir süredir doğrulanamadı'), findsOneWidget);
    expect(find.text('Kadıköy · İstanbul'), findsOneWidget);
    expect(find.byTooltip('Favorilerden çıkar'), findsOneWidget);
  });

  testWidgets('istasyonun kendi fiyatı ile il fiyatı ayrı anlatılır',
      (tester) async {
    await _kur(tester, _istasyon({'Kursunsuz 95': 'fresh'}, kapsam: 'station'));
    expect(find.textContaining('Bu istasyonun kendi fiyatı'), findsOneWidget);
  });

  testWidgets('seçili yakıtı olmayan istasyon', (tester) async {
    await _kur(tester, _istasyon({'Motorin': 'fresh'}));
    expect(find.text('Bu istasyon için Benzin fiyatı yok.'), findsOneWidget);
  });

  testWidgets('fiyat yayımlamayan marka yalnızca konum', (tester) async {
    await _kur(tester, _istasyon({}, marka: 'Shell'));
    expect(
        find.textContaining('Shell fiyatlarını yayımlamıyor'), findsOneWidget);
    expect(find.text('Fiyat yok'), findsNothing);
    expect(find.text('Yol tarifi'), findsOneWidget);
  });
}
