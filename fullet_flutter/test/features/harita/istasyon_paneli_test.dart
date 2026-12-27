import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/harita/istasyon_paneli.dart';
import 'package:fullet_flutter/models/station.dart';
import 'package:fullet_flutter/theme/pano.dart';

Station _istasyon(Map<String, String> durumlar,
        {String marka = 'Opet',
        String kapsam = 'regional',
        String isim = '',
        String? dogrulama = '2026-12-22T03:00:00Z',
        Map<String, String> zamanlar = const {}}) =>
    Station.fromJson({
      'id': '1',
      'marka': marka,
      'isim': isim,
      'il': 'ISTANBUL',
      'ilce': 'KADIKOY',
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
            'son_dogrulama': zamanlar[key] ?? dogrulama,
          },
      ],
    });

Future<List<String>> _kur(WidgetTester tester, Station istasyon,
    {bool favori = false,
    double? km = 1.24,
    String yakit = 'Kursunsuz 95'}) async {
  final olaylar = <String>[];
  await tester.pumpWidget(MaterialApp(
    theme: PanoTema.koyu(),
    home: Scaffold(
      body: IstasyonPaneli(
        istasyon: istasyon,
        secilenYakit: yakit,
        uzaklikKm: km,
        favori: favori,
        favoriDegisti: () => olaylar.add('favori'),
        yolTarifi: () => olaylar.add('yol'),
        kapat: () => olaylar.add('kapat'),
        saat: () => DateTime.utc(2026, 12, 22, 15),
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
    expect(find.text('Kadıköy, İstanbul · 1,2 km'), findsOneWidget);
    expect(find.text('75,04 TL'), findsOneWidget);
    expect(find.text('Fiyat yok'), findsNWidgets(2),
        reason: 'doğrulanmamış motorin ve hiç olmayan LPG');
    expect(find.text('12 sa önce doğrulandı.'), findsOneWidget);
    expect(find.textContaining('Markanın bu il için bildirdiği fiyat'),
        findsOneWidget);
    expect(find.textContaining('değişmiş olabilir'), findsNothing);
    await tester.tap(find.byTooltip('Favorilere ekle'));
    await tester.tap(find.text('Yol tarifi'));
    await tester.tap(find.byTooltip('Kapat'));
    expect(olaylar, ['favori', 'yol', 'kapat']);
    await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
    await expectLater(tester, meetsGuideline(textContrastGuideline));
  });

  testWidgets('bayat fiyat söylenir; favori ve konumsuz hâl', (tester) async {
    await _kur(tester,
        _istasyon({'Kursunsuz 95': 'stale'}, dogrulama: '2026-12-19T15:00:00Z'),
        favori: true, km: null);
    expect(
        find.text('3 gün önce doğrulandı, değişmiş olabilir.'), findsOneWidget);
    expect(find.text('Kadıköy, İstanbul'), findsOneWidget);
    expect(find.byTooltip('Favorilerden çıkar'), findsOneWidget);
  });

  testWidgets('seçili olmayan yakıtın bayatlığı kendi satırında yazar',
      (tester) async {
    await _kur(tester, _istasyon({'Kursunsuz 95': 'fresh', 'LPG': 'stale'}));
    expect(find.text('Değişmiş olabilir'), findsOneWidget);
    await _kur(tester, _istasyon({'Kursunsuz 95': 'stale', 'LPG': 'fresh'}));
    expect(find.text('Değişmiş olabilir'), findsNothing);
    expect(find.textContaining(', değişmiş olabilir.'), findsOneWidget);
  });

  testWidgets('doğrulama zamanı yoksa söylenir; işletmenin adı görünür',
      (tester) async {
    await _kur(
        tester,
        _istasyon({'Kursunsuz 95': 'fresh'},
            dogrulama: null, isim: 'AYBABA PETROL'));
    expect(find.text('Ne zaman doğrulandığı bilinmiyor.'), findsOneWidget);
    expect(find.text('AYBABA PETROL'), findsOneWidget);
  });

  testWidgets('istasyonun kendi fiyatı ile il fiyatı ayrı anlatılır',
      (tester) async {
    await _kur(tester, _istasyon({'Kursunsuz 95': 'fresh'}, kapsam: 'station'));
    expect(find.textContaining('Bu istasyonun kendi fiyatı'), findsOneWidget);
  });

  testWidgets('il geneli LPG fiyatı istasyonda LPG var demek değildir',
      (tester) async {
    final bilinmiyor =
        find.text('Bu istasyonda LPG satılıp satılmadığını bilmiyoruz.');
    // Panel LPG satırını her zaman gösterir: uyarı da hangi yakıt seçili olursa olsun görünür.
    for (final secili in ['LPG', 'Kursunsuz 95', 'Motorin']) {
      await _kur(tester, _istasyon({'Kursunsuz 95': 'fresh', 'LPG': 'fresh'}),
          yakit: secili);
      expect(bilinmiyor, findsOneWidget, reason: secili);
    }
    await _kur(tester, _istasyon({'Kursunsuz 95': 'fresh'}));
    expect(bilinmiyor, findsNothing, reason: 'LPG fiyatı yok');
    await _kur(tester, _istasyon({'LPG': 'fresh'}, kapsam: 'station'),
        yakit: 'LPG');
    expect(bilinmiyor, findsNothing);
  });

  testWidgets('seçili yakıtı olmayan istasyon', (tester) async {
    await _kur(tester, _istasyon({'Motorin': 'fresh'}));
    expect(
        find.text('Bu istasyonun benzin fiyatını bilmiyoruz.'), findsOneWidget);
    // Görünen motorin fiyatının zamanı ve kaynağı yine yazar.
    expect(find.text('Öbür fiyatlar 12 sa önce doğrulandı.'), findsOneWidget);
    expect(find.textContaining('Markanın bu il için'), findsOneWidget);
  });

  testWidgets('seçili yakıtın fiyatı yoksa öbürlerinin en eski zamanı yazar',
      (tester) async {
    await _kur(
        tester,
        _istasyon({'Kursunsuz 95': 'fresh', 'Motorin': 'fresh'},
            zamanlar: {'Kursunsuz 95': '2026-12-22T14:00:00Z'}),
        yakit: 'LPG');
    expect(find.text('Öbür fiyatlar 12 sa önce doğrulandı.'), findsOneWidget);
  });

  testWidgets('fiyat yayımlamayan marka yalnızca konum', (tester) async {
    await _kur(tester, _istasyon({}, marka: 'Shell'));
    expect(find.textContaining('fiyatını şu an bilmiyoruz'), findsOneWidget);
    expect(find.text('Fiyat yok'), findsNothing);
    expect(find.text('Yol tarifi'), findsOneWidget);
  });

  testWidgets('dar ekranda ve ×2 yazıda uzaklık kesilmez', (tester) async {
    tester.view
      ..physicalSize = const Size(308, 660)
      ..devicePixelRatio = 1;
    tester.platformDispatcher.textScaleFactorTestValue = 2;
    addTearDown(tester.view.reset);
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    await _kur(tester, _istasyon({'Kursunsuz 95': 'fresh'}));
    final yer = tester
        .renderObject<RenderParagraph>(find.text('Kadıköy, İstanbul · 1,2 km'));
    expect(yer.didExceedMaxLines, isFalse);
    expect(tester.takeException(), isNull);
  });
}
