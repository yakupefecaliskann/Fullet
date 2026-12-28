import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/data/yayin/yayin_modelleri.dart';
import 'package:fullet_flutter/features/fiyatlar/zam_akisi.dart';
import 'package:fullet_flutter/theme/pano.dart';

import '../../data/yayin/ornek_yayin.dart';

Map<String, Object?> _beklenti(Map<String, Object?> degisen) => {
      ...(ornekOzet()['beklentiler']! as List).last as Map<String, Object?>,
      ...degisen,
    };

void main() {
  test('akış: değişimler ve bekleyenler, en yeni önce', () {
    final ozet = YayinOzeti.fromJson({
      ...ornekOzet(),
      'beklentiler': [
        ...ornekOzet()['beklentiler']! as List,
        _beklenti({
          'yakit': 'Kursunsuz 95',
          'yon': 'zam',
          'tutar': 2.5,
          'karsi_kaynak_sayisi': 0,
          'son_haber': '2026-12-15T12:00:00Z',
          'durum': 'yansimadi',
        }),
      ],
    });
    // Şüpheli değişim (Aytemiz -3) ve gerçekleşen beklenti yok.
    expect([
      for (final o in zamAkisiOgeleri(ozet)) (o.baslik, o.durum.ad, o.ayrinti)
    ], [
      (
        "LPG'ye indirim bekleniyor",
        'Beklenen',
        '2 haber kaynağı, 1 kaynak tersini yazıyor'
      ),
      ('Motorine 1,20 TL zam', 'Gerçekleşti', 'Opet ve Petrol Ofisi'),
      ('Benzine 2,50 TL zam haberi', 'Yansımadı', '2 haber kaynağı'),
    ]);
  });

  test('haberlerin söylediği gün ayrıntıya yazılır', () {
    final beklenti =
        Beklenti.fromJson(_beklenti({'beklenen_gun': '2027-01-01'}));
    expect(ZamAkisiOgesi.beklenti(beklenti).ayrinti,
        startsWith('1 Ocak için 2 haber kaynağı'));
  });

  ZamAkisiOgesi oge(int gun, [AkisDurumu durum = AkisDurumu.gerceklesti]) =>
      ZamAkisiOgesi(
          an: DateTime.utc(2026, 12, gun),
          yon: Yon.zam,
          baslik: 'öge $gun',
          durum: durum,
          ayrinti: 'Opet');

  Future<void> kur(WidgetTester tester, List<ZamAkisiOgesi> ogeler) =>
      tester.pumpWidget(MaterialApp(
          theme: PanoTema.acik(),
          home: Scaffold(body: ZamAkisiKarti(ogeler: ogeler))));

  testWidgets('kart üç öge gösterir; Tümü bütün akışı açar', (tester) async {
    await kur(tester, [for (var g = 9; g > 5; g--) oge(g)]);
    expect(find.byType(ZamAkisiSatiri), findsNWidgets(3));
    expect(find.text('öge 6'), findsNothing);
    await tester.tap(find.text('Tümü'));
    await tester.pumpAndSettle();
    expect(find.text('öge 6'), findsOneWidget);
  });

  testWidgets('üç ögede Tümü yok; boş akış söylenir', (tester) async {
    await kur(tester, [oge(9), oge(8), oge(7)]);
    expect(find.text('Tümü'), findsNothing);
    await kur(tester, []);
    expect(find.text('Son günlerde zam ya da indirim yok.'), findsOneWidget);
  });

  testWidgets(
      'kesinleşmediği yalnızca beklenen varken yazılır; yansımayan soluk',
      (tester) async {
    await kur(tester, [oge(9), oge(8, AkisDurumu.yansimadi)]);
    expect(find.textContaining('kesinleşmemiştir'), findsNothing);
    expect([
      for (final ikon
          in tester.widgetList<Icon>(find.byIcon(Icons.trending_up_rounded)))
        ikon.color
    ], [
      PanoRenkleri.acik.zam,
      PanoRenkleri.acik.soluk
    ]);
    await kur(tester, [oge(9, AkisDurumu.beklenen)]);
    expect(find.textContaining('kesinleşmemiştir'), findsOneWidget);
  });
}
