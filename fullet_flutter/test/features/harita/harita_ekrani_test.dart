import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/harita/harita_ekrani.dart';
import 'package:fullet_flutter/features/harita/harita_filtreleri.dart';
import 'package:fullet_flutter/features/harita/istasyon_arama.dart';
import 'package:fullet_flutter/features/harita/istasyon_paneli.dart';
import 'package:fullet_flutter/features/kabuk/geri_tusu.dart';
import 'package:fullet_flutter/models/station.dart';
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

Position _konum(LatLng yer) => Position(
      latitude: yer.latitude,
      longitude: yer.longitude,
      timestamp: DateTime(2026, 12, 22),
      accuracy: 5,
      altitude: 0,
      altitudeAccuracy: 0,
      heading: 0,
      headingAccuracy: 0,
      speed: 0,
      speedAccuracy: 0,
    );

const _ankara = LatLng(39.93, 32.85);
const _izmir = LatLng(38.42, 27.14);

/// İzin vermiş telefon. Son bilinen konumu [son]; anlık konumu Ankara.
class _KonumServisi extends GeolocatorPlatform {
  _KonumServisi(this.son);

  final Future<Position?> son;

  @override
  Future<bool> isLocationServiceEnabled() async => true;

  @override
  Future<LocationPermission> checkPermission() async =>
      LocationPermission.whileInUse;

  @override
  Future<Position?> getLastKnownPosition({bool forceLocationManager = false}) =>
      son;

  @override
  Future<Position> getCurrentPosition(
          {LocationSettings? locationSettings, String? requestId}) async =>
      _konum(_ankara);
}

/// Ekranın verdiği kamera hareketlerini sayan harita.
class _SahteHarita implements GoogleMapController {
  var hareket = 0;

  @override
  Future<void> moveCamera(CameraUpdate cameraUpdate) async => hareket++;

  @override
  Future<void> animateCamera(CameraUpdate cameraUpdate,
          {Duration? duration}) async =>
      hareket++;

  @override
  void dispose() {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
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

/// İstasyon sorgularının merkezleri.
final _sorgular = <LatLng>[];

Future<http.Response> _sunucu(http.Request istek) async {
  final yakindakiler = istek.url.path.endsWith('get_nearby_stations');
  if (yakindakiler) {
    final {'lat': num enlem, 'lng': num boylam} = jsonDecode(istek.body) as Map;
    _sorgular.add(LatLng(enlem.toDouble(), boylam.toDouble()));
  }
  return http.Response(jsonEncode(yakindakiler ? [_istasyon] : <Object>[]), 200,
      request: istek,
      headers: {'content-type': 'application/json; charset=utf-8'});
}

/// Haritayı kurar. [gorunur] kapanınca başka sekme açılmış gibi gizlenir.
Future<void> _kur(
  WidgetTester tester, {
  required Future<Position?> sonKonum,
  required GeriTusu geri,
  required ValueNotifier<bool> gorunur,
}) async {
  _sorgular.clear();
  GeolocatorPlatform.instance = _KonumServisi(sonKonum);
  final kanallar = tester.binding.defaultBinaryMessenger;
  // Haritanın yerel görünümü testte yok: kuruluşu sürüyor görünür.
  kanallar.setMockMethodCallHandler(
      SystemChannels.platform_views, (_) => Completer<Object?>().future);
  kanallar.setMockMethodCallHandler(
      const MethodChannel('com.llfbandit.app_links/events'), (_) async => null);
  SharedPreferences.setMockInitialValues({});
  await tester.runAsync(() => Supabase.initialize(
        url: 'https://ornek.supabase.co',
        publishableKey: 'anahtar',
        httpClient: MockClient(_sunucu),
      ));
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
}

/// İşaretçi resimleri gerçek zamanda çizilir.
Future<void> _isaretcileriBekle(WidgetTester tester) async {
  for (var i = 0; i < 40 && _harita(tester).markers.isEmpty; i++) {
    await tester
        .runAsync(() => Future<void>.delayed(const Duration(milliseconds: 25)));
    await tester.pump(const Duration(milliseconds: 100));
  }
}

void main() {
  testWidgets(
      'GPS yalnızca harita görünürken açık; geri tuşu istasyon panelini kapatır',
      (tester) async {
    final geri = GeriTusu();
    final gorunur = ValueNotifier(true);
    await _kur(tester,
        sonKonum: Future.value(_konum(_ankara)), geri: geri, gorunur: gorunur);
    await _isaretcileriBekle(tester);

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

    // Harita, konum bulunduktan sonra hazır oldu: kamera yine oraya gider.
    final harita = _SahteHarita();
    _harita(tester).onMapCreated!(harita);
    expect(harita.hareket, 1);
  });

  testWidgets('konum aranırken haritayı kaydıran orada kalır', (tester) async {
    final son = Completer<Position?>();
    await _kur(tester,
        sonKonum: son.future, geri: GeriTusu(), gorunur: ValueNotifier(true));
    await tester.pump();
    final harita = _SahteHarita();
    _harita(tester).onMapCreated!(harita);
    // Yerel görünüm kurulmadığı için dokunuş ona ulaşmaz; dinleyici çağrılır.
    tester
        .widget<Listener>(find
            .ancestor(
                of: find.byType(GoogleMap), matching: find.byType(Listener))
            .first)
        .onPointerDown!(const PointerDownEvent());
    _harita(tester).onCameraMove!(const CameraPosition(target: _izmir));
    son.complete(_konum(_ankara));
    await _isaretcileriBekle(tester);

    expect(_sorgular, [_izmir]);
    expect(harita.hareket, 0);
  });

  testWidgets('konum aranırken istasyona giden orada kalır', (tester) async {
    final son = Completer<Position?>();
    await _kur(tester,
        sonKonum: son.future, geri: GeriTusu(), gorunur: ValueNotifier(true));
    await tester.pump();
    final harita = _SahteHarita();
    _harita(tester).onMapCreated!(harita);
    await tester.tap(find.byType(HaritaAramaAlani));
    await tester.pump();
    tester
        .widget<IstasyonAramaSayfasi>(find.byType(IstasyonAramaSayfasi))
        .onStationSelected(Station.fromJson(_istasyon));
    expect(harita.hareket, 1);
    son.complete(_konum(_ankara));
    await _isaretcileriBekle(tester);

    expect(harita.hareket, 1);
  });
}
