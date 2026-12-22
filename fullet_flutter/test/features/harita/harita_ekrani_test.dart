import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/harita/harita_ekrani.dart';
import 'package:fullet_flutter/features/harita/istasyon_paneli.dart';
import 'package:fullet_flutter/features/kabuk/geri_tusu.dart';
import 'package:fullet_flutter/theme/pano.dart';
import 'package:geolocator/geolocator.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

import '../../data/yayin/sahte_sunucu.dart';
import '../../destek/saglayicilar.dart';

/// Konumu Ankara olan, izin vermiş telefon.
class _KonumServisi extends GeolocatorPlatform {
  final _ankara = Position(
    latitude: 39.93,
    longitude: 32.85,
    timestamp: DateTime(2026, 12, 22),
    accuracy: 5,
    altitude: 0,
    altitudeAccuracy: 0,
    heading: 0,
    headingAccuracy: 0,
    speed: 0,
    speedAccuracy: 0,
  );

  @override
  Future<bool> isLocationServiceEnabled() async => true;

  @override
  Future<LocationPermission> checkPermission() async =>
      LocationPermission.whileInUse;

  @override
  Future<Position?> getLastKnownPosition(
          {bool forceLocationManager = false}) async =>
      _ankara;

  @override
  Future<Position> getCurrentPosition(
          {LocationSettings? locationSettings, String? requestId}) async =>
      _ankara;
}

final _istasyon = {
  'id': 1,
  'marka': 'Opet',
  'isim': 'Opet Çankaya',
  'il': 'ANKARA',
  'ilce': 'CANKAYA',
  'enlem': 39.931,
  'boylam': 32.851,
  'aktif': true,
  'visibility_status': 'visible',
  'fiyatlar': <Object>[],
};

GoogleMap _harita(WidgetTester tester) =>
    tester.widget<GoogleMap>(find.byType(GoogleMap, skipOffstage: false));

void main() {
  testWidgets(
      'GPS yalnızca harita görünürken açık; geri tuşu istasyon panelini kapatır',
      (tester) async {
    GeolocatorPlatform.instance = _KonumServisi();
    final kanallar = tester.binding.defaultBinaryMessenger;
    // Haritanın yerel görünümü testte yok: kuruluşu sürüyor görünür.
    kanallar.setMockMethodCallHandler(
        SystemChannels.platform_views, (_) => Completer<Object?>().future);
    kanallar.setMockMethodCallHandler(
        const MethodChannel('com.llfbandit.app_links/events'),
        (_) async => null);
    SharedPreferences.setMockInitialValues({});
    await tester.runAsync(() => Supabase.initialize(
          url: 'https://ornek.supabase.co',
          publishableKey: 'anahtar',
          httpClient: MockClient((istek) async => http.Response(
              jsonEncode(istek.url.path.endsWith('get_nearby_stations')
                  ? [_istasyon]
                  : <Object>[]),
              200,
              request: istek,
              headers: {'content-type': 'application/json; charset=utf-8'})),
        ));
    final geri = GeriTusu();
    final gorunur = ValueNotifier(true);
    await tester.pumpWidget(await saglayicilarla(
      Provider.value(
        value: geri,
        child: MaterialApp(
          theme: PanoTema.acik(),
          home: ValueListenableBuilder(
            valueListenable: gorunur,
            builder: (_, acik, harita) => IndexedStack(
                index: acik ? 0 : 1, children: [harita!, const SizedBox()]),
            child: const HaritaEkrani(),
          ),
        ),
      ),
      istemci: SahteSunucu({}).istemci,
    ));
    // İşaretçi resimleri gerçek zamanda çizilir.
    for (var i = 0; i < 40 && _harita(tester).markers.isEmpty; i++) {
      await tester.runAsync(
          () => Future<void>.delayed(const Duration(milliseconds: 25)));
      await tester.pump(const Duration(milliseconds: 100));
    }

    expect(_harita(tester).myLocationEnabled, isTrue);
    gorunur.value = false;
    await tester.pump();
    expect(_harita(tester).myLocationEnabled, isFalse);
    gorunur.value = true;
    await tester.pump();
    expect(_harita(tester).myLocationEnabled, isTrue);

    expect(geri.once!(), isFalse);
    _harita(tester).markers.single.onTap!();
    await tester.pump();
    expect(find.byType(IstasyonPaneli), findsOneWidget);
    expect(geri.once!(), isTrue);
    await tester.pump();
    expect(find.byType(IstasyonPaneli), findsNothing);
  });
}
