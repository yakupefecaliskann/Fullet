import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/harita/istasyon_paneli_yeri.dart';
import 'package:fullet_flutter/features/kabuk/ana_kabuk.dart';
import 'package:fullet_flutter/models/station.dart';
import 'package:fullet_flutter/theme/pano.dart';
import 'package:fullet_flutter/widgets/station_bottom_sheet.dart';

const _durumCubugu = 24.0;
const _sistemCubugu = 48.0; // 3 düğmeli gezinme: en dar gövde

Station _istasyon() {
  final saat = DateTime.now().subtract(const Duration(hours: 2));
  return Station.fromJson({
    'id': 'opet-1',
    'marka': 'Opet',
    'isim': 'Opet Kızılay Akaryakıt İstasyonu',
    'il': 'Ankara',
    'ilce': 'Çankaya',
    'enlem': 39.92,
    'boylam': 32.85,
    'veri_kaynagi': 'opet',
    'aktif': true,
    'visibility_status': 'visible',
    'fiyatlar': [
      for (final yakit in ['Kursunsuz 95', 'Motorin', 'LPG'])
        {
          'yakit_tipi': yakit,
          'fiyat': '71.20',
          'price_status': 'fresh',
          'son_guncelleme': saat.toIso8601String(),
        },
    ],
    'fiyat_gecmisi': [
      for (final (gun, fiyat) in [(1, 71.2), (6, 69.9), (14, 70.4)])
        {
          'yakit_tipi': 'Kursunsuz 95',
          'fiyat': fiyat,
          'eski_fiyat': fiyat - 1,
          'yeni_fiyat': fiyat,
          'tarih': saat.subtract(Duration(days: gun)).toIso8601String(),
          'degisim_tarihi':
              saat.subtract(Duration(days: gun)).toIso8601String(),
        },
    ],
  });
}

/// Paneli kabukta, harita ekranındaki gibi yerleştirir. Araçsız kurulur:
/// açılınca garaj kartı da çıkar, panel en uzun hâlini alır.
Future<void> _kur(
  WidgetTester tester, {
  required Size ekran,
  required double yazi,
  VoidCallback kapat = _hicbirSey,
  VoidCallback haritaDokunuldu = _hicbirSey,
}) async {
  tester.view.devicePixelRatio = 1;
  tester.view.physicalSize = ekran;
  tester.view.padding =
      const FakeViewPadding(top: _durumCubugu, bottom: _sistemCubugu);
  tester.view.viewPadding =
      const FakeViewPadding(top: _durumCubugu, bottom: _sistemCubugu);
  tester.platformDispatcher.textScaleFactorTestValue = yazi;
  addTearDown(tester.view.reset);
  addTearDown(tester.platformDispatcher.clearAllTestValues);

  final istasyon = _istasyon();
  await tester.pumpWidget(MaterialApp(
    theme: PanoTema.acik(),
    home: AnaKabuk.haritayla(
      harita: Scaffold(
        body: Stack(
          children: [
            GestureDetector(
              behavior: HitTestBehavior.opaque,
              onTap: haritaDokunuldu,
              child: const SizedBox.expand(),
            ),
            IstasyonPaneliYeri(
              child: StationBottomSheet(
                visibleStation: istasyon,
                location: null,
                closeSheet: kapat,
                // Akıllı puan kartı yok: test yazı tipinde her harf bir em
                // genişliğinde, kartın satırı 360 dp'de yana taşıyor. Gerçek
                // yazı tipinde taşmıyor (kapı ölçümü); dikey sınama için
                // garaj, dolum ve fiyat geçmişi kartları yetiyor.
                smartScore: null,
                tankCapacity: 50,
                fuelConsumption: 6.5,
                selectedFuel: 'Kursunsuz 95',
                isFavorite: false,
                onFavoriteToggle: () {},
                hasVehicle: false,
                onGaragePromptTap: () {},
                onGaragePromptClose: () {},
                onDirectionsRequested: (_) async {},
                onPriceAlertTap: null,
                onPurchaseConfirmed: null,
              ),
            ),
          ],
        ),
      ),
    ),
  ));
  await tester.pumpAndSettle();
}

void _hicbirSey() {}

Finder get _panel => find.byType(StationBottomSheet);

ScrollPosition _kaydirma(WidgetTester tester) => tester
    .state<ScrollableState>(
        find.descendant(of: _panel, matching: find.byType(Scrollable)))
    .position;

/// Tutamaca dokunup "Detaylar"ı açar.
Future<void> _detaylariAc(WidgetTester tester) async {
  final ust = tester.getRect(_panel);
  await tester.tapAt(Offset(ust.center.dx, ust.top + 12));
  await tester.pumpAndSettle();
}

void main() {
  for (final ekran in const [Size(360, 640), Size(360, 740)]) {
    testWidgets(
        '${ekran.width.toInt()}×${ekran.height.toInt()}, 1,3× yazı: açılan '
        'panelin üstü ve kapat düğmesi ekranda kalır, içerik kayar',
        (tester) async {
      var kapandi = 0;
      await _kur(tester, ekran: ekran, yazi: 1.3, kapat: () => kapandi++);
      await _detaylariAc(tester);

      expect(tester.takeException(), isNull);
      expect(find.text('Opet resmi fiyat listesi'), findsOneWidget);
      expect(tester.getRect(_panel).top, greaterThanOrEqualTo(_durumCubugu));
      expect(_kaydirma(tester).maxScrollExtent, greaterThan(0));

      // Panelin en altındaki kaynak satırı kaydırınca çubuğun üstüne gelir.
      await tester.drag(
          find.descendant(of: _panel, matching: find.byType(Scrollable)),
          const Offset(0, -2000));
      await tester.pumpAndSettle();
      expect(tester.getRect(find.text('Opet resmi fiyat listesi')).bottom,
          lessThanOrEqualTo(tester.getRect(find.byType(NavigationBar)).top));

      await tester.tap(find.byIcon(Icons.close_rounded));
      expect(kapandi, 1);
    });
  }

  testWidgets('sığdığı ekranda panel kaydırmasız, boyu içeriği kadar',
      (tester) async {
    await _kur(tester, ekran: const Size(412, 915), yazi: 1.0);
    await _detaylariAc(tester);

    expect(tester.takeException(), isNull);
    expect(_kaydirma(tester).maxScrollExtent, 0);
    expect(tester.getRect(_panel).top, greaterThan(_durumCubugu + 100));
    // Panel tam gezinme çubuğunun üstünde biter.
    expect(tester.getRect(_panel).bottom,
        tester.getRect(find.byType(NavigationBar)).top);
  });

  testWidgets('panelin üstündeki boş alana dokunuş arkadaki haritaya geçer',
      (tester) async {
    var dokunus = 0;
    await _kur(tester,
        ekran: const Size(412, 915),
        yazi: 1.0,
        haritaDokunuldu: () => dokunus++);

    await tester.tapAt(Offset(200, tester.getRect(_panel).top - 50));
    expect(dokunus, 1);
  });
}
