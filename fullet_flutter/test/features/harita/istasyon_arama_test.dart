import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/harita/istasyon_arama.dart';
import 'package:fullet_flutter/models/station.dart';
import 'package:fullet_flutter/theme/pano.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

Station _istasyon(String id, String marka,
        {String? fiyat, String isim = '', String durum = 'fresh'}) =>
    Station.fromJson({
      'id': id,
      'marka': marka,
      'isim': isim,
      'il': 'ISTANBUL',
      'ilce': 'KADIKOY',
      'enlem': 41.01,
      'boylam': 29.0,
      'visibility_status': 'visible',
      'fiyatlar': [
        if (fiyat != null)
          {'yakit_tipi': 'LPG', 'fiyat': fiyat, 'price_status': durum},
      ],
    });

Future<List<String>> _kur(WidgetTester tester,
    {LatLng? konum,
    double yazi = 1,
    int dusecek = 0,
    VoidCallback? arandi}) async {
  final secilen = <String>[];
  var istek = 0;
  await tester.pumpWidget(MaterialApp(
    theme: PanoTema.acik(),
    builder: (context, child) => MediaQuery.withClampedTextScaling(
        minScaleFactor: yazi, maxScaleFactor: yazi, child: child!),
    home: Builder(
      builder: (context) => Scaffold(
        body: TextButton(
          child: const Text('aç'),
          onPressed: () => istasyonAramasiniAc(
            context,
            IstasyonAramaSayfasi(
              istasyonlariGetir: () async => istek++ < dusecek
                  ? throw Exception('ağ yok')
                  : [
                      _istasyon('favori', 'Opet',
                          fiyat: '38,2', durum: 'stale'),
                      _istasyon('yeni', 'Shell'),
                      _istasyon('diger', 'Aytemiz',
                          fiyat: '38,5', isim: 'YILMAZ PETROL'),
                    ],
              location: konum,
              selectedFuel: 'LPG',
              favoriteStationIds: const {'favori'},
              recentStationIds: const ['yeni'],
              onSearchSubmitted: arandi ?? () {},
              onStationSelected: (s) => secilen.add(s.id),
            ),
          ),
        ),
      ),
    ),
  ));
  await tester.tap(find.text('aç'));
  await tester.pumpAndSettle();
  return secilen;
}

Future<void> _yaz(WidgetTester tester, String metin) async {
  await tester.enterText(find.byType(TextField), metin);
  await tester.pump(const Duration(milliseconds: 250));
}

void main() {
  testWidgets('yazmadan önce favoriler ve son bakılanlar; seçince kapanır',
      (tester) async {
    final secilen = await _kur(tester, konum: const LatLng(41, 29));
    expect(find.text('Opet'), findsOneWidget);
    expect(find.text('Shell'), findsOneWidget);
    expect(find.text('Aytemiz'), findsNothing);
    expect(find.text('Kadıköy, İstanbul · 1,1 km'), findsNWidgets(2));
    expect(find.text('38,20'), findsOneWidget);
    expect(find.text('Fiyat yok'), findsOneWidget);
    // Eskilik yalnızca renkle anlatılmaz.
    expect(find.byIcon(Icons.warning_amber_rounded), findsOneWidget);
    expect(find.bySemanticsLabel(RegExp('LPG 38,20 TL, değişmiş olabilir')),
        findsOneWidget);

    await tester.tap(find.text('Shell'));
    await tester.pumpAndSettle();
    expect(secilen, ['yeni']);
    expect(find.byType(IstasyonAramaSayfasi), findsNothing);
  });

  testWidgets('yazınca bütün istasyonlarda arar; sonuç yoksa söyler',
      (tester) async {
    await _kur(tester);
    await _yaz(tester, 'aytemiz');
    expect(find.text('Aytemiz'), findsOneWidget);
    expect(find.text('YILMAZ PETROL'), findsOneWidget);
    expect(find.text('Kadıköy, İstanbul'), findsOneWidget,
        reason: 'konum bilinmiyorken uzaklık yazılmaz');
    await _yaz(tester, 'yok böyle');
    expect(find.text('"yok böyle" için sonuç yok.'), findsOneWidget);
  });

  testWidgets('sayfanın zemini opak ve durum çubuğunun altında başlar',
      (tester) async {
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = const Size(360, 720);
    tester.view.padding = const FakeViewPadding(top: 30);
    // Klavye açıkken sayfa yukarı uzar.
    tester.view.viewInsets = const FakeViewPadding(bottom: 500);
    addTearDown(tester.view.reset);
    await _kur(tester);
    final zemin = tester.widget<Material>(find
        .ancestor(
            of: find.byType(IstasyonAramaSayfasi),
            matching: find.byType(Material))
        .first);
    expect(zemin.color?.a, 1);
    expect(tester.getTopLeft(find.byType(IstasyonAramaSayfasi)).dy,
        greaterThanOrEqualTo(30));
  });

  testWidgets('liste indirilemezse söyler ve yeniden dener', (tester) async {
    await _kur(tester, dusecek: 1);
    await _yaz(tester, 'aytemiz');
    expect(find.textContaining('İstasyonlar yüklenemedi'), findsOneWidget);
    expect(find.textContaining('sonuç yok'), findsNothing);
    await tester.tap(find.text('Yeniden dene'));
    await tester.pumpAndSettle();
    expect(find.text('Aytemiz'), findsOneWidget);
  });

  testWidgets('320 dp, 2× yazı, klavye açık: hata mesajı sığar',
      (tester) async {
    tester.view.physicalSize = const Size(320, 640);
    tester.view.devicePixelRatio = 1;
    tester.view.viewInsets = const FakeViewPadding(bottom: 290);
    addTearDown(tester.view.reset);
    await _kur(tester, yazi: 2, dusecek: 1);
    expect(tester.takeException(), isNull);
    await tester.ensureVisible(find.text('Yeniden dene'));
    await tester.pumpAndSettle();
    expect(find.text('Yeniden dene').hitTestable(), findsOneWidget);
  });

  testWidgets('arama iki harften sonra ölçülür', (tester) async {
    var arama = 0;
    await _kur(tester, arandi: () => arama++);
    await _yaz(tester, 'a ');
    expect(arama, 0);
    await _yaz(tester, 'ay');
    expect(arama, 1);
  });

  testWidgets('320 dp, 2× yazı: taşma yok', (tester) async {
    tester.view.physicalSize = const Size(320, 640);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    await _kur(tester, yazi: 2);
    expect(tester.takeException(), isNull);
  });
}
