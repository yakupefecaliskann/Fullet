import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:geolocator/geolocator.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

Position konumu(LatLng yer, {DateTime? an}) => Position(
      latitude: yer.latitude,
      longitude: yer.longitude,
      timestamp: an ?? DateTime.now(),
      accuracy: 5,
      altitude: 0,
      altitudeAccuracy: 0,
      heading: 0,
      headingAccuracy: 0,
      speed: 0,
      speedAccuracy: 0,
    );

/// Telefonun konum servisi: izin verilmiş, konum açık, kullanıcı Ankara'da.
class SahteKonumServisi extends GeolocatorPlatform {
  /// Kurar ve test bitince eskisini geri koyar.
  static SahteKonumServisi kur() {
    final asil = GeolocatorPlatform.instance;
    addTearDown(() => GeolocatorPlatform.instance = asil);
    return GeolocatorPlatform.instance = SahteKonumServisi();
  }

  var servisAcik = true;

  /// Eklenti hata atar (ör. uygulamanın penceresi kapanırken).
  var bozuk = false;
  var izin = LocationPermission.whileInUse;

  /// İzin penceresinin sonucu; boşsa pencere yanıtsız kapanır.
  LocationPermission? yanit = LocationPermission.whileInUse;

  /// Verilirse pencere bu tamamlanana kadar açık kalır.
  Completer<LocationPermission>? bekleyenYanit;
  var dogruluk = LocationAccuracyStatus.precise;
  LatLng? anlik = const LatLng(39.93, 32.85);

  /// GPS süresinde konum bulamaz.
  var zamanAsimi = false;
  Future<Position?> son = Future.value();
  Stream<Position> akis = const Stream.empty();

  var izinIstegi = 0;

  /// Açılan ayar sayfaları: `konum` ya da `uygulama`.
  final acilanlar = <String>[];

  @override
  Future<bool> isLocationServiceEnabled() async =>
      bozuk ? throw const ActivityMissingException('') : servisAcik;

  @override
  Future<LocationPermission> checkPermission() async => izin;

  @override
  Future<LocationPermission> requestPermission() {
    izinIstegi++;
    if (bekleyenYanit case final bekleyen?) return bekleyen.future;
    final sonuc = yanit;
    return sonuc == null ? Future.any(const []) : Future.value(sonuc);
  }

  @override
  Future<LocationAccuracyStatus> getLocationAccuracy() async => dogruluk;

  @override
  Future<Position?> getLastKnownPosition({bool forceLocationManager = false}) =>
      son;

  @override
  Future<Position> getCurrentPosition(
          {LocationSettings? locationSettings, String? requestId}) async =>
      switch (anlik) {
        _ when zamanAsimi => throw TimeoutException('GPS'),
        final yer? => konumu(yer),
        null => throw const LocationServiceDisabledException(),
      };

  @override
  Stream<Position> getPositionStream({LocationSettings? locationSettings}) =>
      akis;

  @override
  Future<bool> openAppSettings() async {
    acilanlar.add('uygulama');
    return true;
  }

  @override
  Future<bool> openLocationSettings() async {
    acilanlar.add('konum');
    return true;
  }
}
