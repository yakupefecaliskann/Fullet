import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/harita/istasyon_paneli.dart';
import 'package:fullet_flutter/features/harita/istasyon_paneli_yeri.dart';
import 'package:fullet_flutter/features/kabuk/ana_kabuk.dart';
import 'package:fullet_flutter/models/station.dart';
import 'package:fullet_flutter/theme/pano.dart';

import '../../data/yayin/sahte_sunucu.dart';
import '../../destek/saglayicilar.dart';

const _durumCubugu = 24.0;
const _sistemCubugu = 48.0; // 3 düğmeli gezinme: en dar gövde

Station _istasyon() {
  return Station.fromJson({
    'id': 'opet-1',
    'marka': 'Opet',
    'isim': 'Opet Kızılay Akaryakıt İstasyonu',
    'il': 'Ankara',
    'ilce': 'Çankaya',
    'enlem': 39.92,
    'boylam': 32.85,
    'aktif': true,
    'visibility_status': 'visible',
    'fiyatlar': [
      for (final yakit in ['Kursunsuz 95', 'Motorin', 'LPG'])
        {
          'yakit_tipi': yakit,
          'fiyat': '71.20',
          'price_status': 'fresh',
        },
    ],
  });
}

/// Paneli kabukta, harita ekranındaki gibi yerleştirir.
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

  await tester.pumpWidget(await saglayicilarla(
      MaterialApp(
        theme: PanoTema.acik(),
        home: AnaKabuk(
          harita: Scaffold(
            body: Stack(
              children: [
                GestureDetector(
                  behavior: HitTestBehavior.opaque,
                  onTap: haritaDokunuldu,
                  child: const SizedBox.expand(),
                ),
                IstasyonPaneliYeri(
                  child: IstasyonPaneli(
                    istasyon: _istasyon(),
                    secilenYakit: 'Kursunsuz 95',
                    uzaklikKm: 1.24,
                    favori: false,
                    favoriDegisti: () {},
                    yolTarifi: () {},
                    kapat: kapat,
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
      istemci: SahteSunucu(const {}).istemci));
  await tester.tap(find.text('Harita'));
  await tester.pumpAndSettle();
}

void _hicbirSey() {}

Finder get _panel => find.byType(IstasyonPaneli);
Finder get _kayan =>
    find.descendant(of: _panel, matching: find.byType(Scrollable));
double _tasan(WidgetTester tester) =>
    tester.state<ScrollableState>(_kayan).position.maxScrollExtent;

void main() {
  testWidgets(
      'küçük ekran, 2× yazı: başlık ve yol tarifi ekranda, fiyatlar kayar',
      (tester) async {
    var kapandi = 0;
    await _kur(tester,
        ekran: const Size(320, 568), yazi: 2, kapat: () => kapandi++);
    expect(tester.takeException(), isNull);
    final panel = tester.getRect(_panel);
    final cubuk = tester.getRect(find.byType(NavigationBar));
    expect(panel.top, greaterThanOrEqualTo(_durumCubugu));
    expect(tester.getRect(find.text('Yol tarifi')).bottom,
        lessThanOrEqualTo(cubuk.top));
    expect(_tasan(tester), greaterThan(0));

    await tester.drag(_kayan, const Offset(0, -2000));
    await tester.pumpAndSettle();
    expect(tester.getRect(find.textContaining('Markanın bu il için')).bottom,
        lessThanOrEqualTo(tester.getRect(_kayan).bottom),
        reason: 'son satır da okunabilir');

    await tester.tap(find.byTooltip('Kapat'));
    expect(kapandi, 1);
  });

  testWidgets('sığdığı ekranda kaydırmasız, boyu içeriği kadar',
      (tester) async {
    await _kur(tester, ekran: const Size(412, 915), yazi: 1);
    expect(tester.takeException(), isNull);
    expect(_tasan(tester), 0);
    expect(tester.getRect(_panel).top, greaterThan(_durumCubugu + 100));
    expect(tester.getRect(_panel).bottom,
        tester.getRect(find.byType(NavigationBar)).top);
  });

  testWidgets('panelin üstündeki boş alana dokunuş haritaya geçer',
      (tester) async {
    var dokunus = 0;
    await _kur(tester,
        ekran: const Size(412, 915), yazi: 1, haritaDokunuldu: () => dokunus++);
    await tester.tapAt(Offset(200, tester.getRect(_panel).top - 50));
    expect(dokunus, 1);
  });
}
