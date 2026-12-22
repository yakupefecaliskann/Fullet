import 'dart:async';

import 'package:flutter/material.dart';
import 'package:geolocator/geolocator.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../models/station.dart';
import '../../services/analytics_service.dart';
import '../../utils/distance_calculator.dart';

/// Sürüş takibi: açıkken canlı konumu dinler, haritayı kullanıcının üstünde
/// tutar ve yol aldıkça çevredeki istasyonları yeniden çeker. Hassas konum
/// izninin tek gerekçesi bu özellik (Play konum beyanı buna dayanıyor).
///
/// Durumu ([acik], [basliyor], [hata]) değişince dinleyicilere haber verir.
/// Harita ekranına ait işleri (izin, konumun uygulanması, bölge çekme,
/// kamera) ekran geri çağırmalarla verir; denetleyici ekranın durumunu
/// doğrudan okumaz. Ekran kapanırken [dispose] çağrılmalı: konum akışı açık
/// kalırsa GPS çalışmaya devam eder.
class SurusModuDenetleyicisi extends ChangeNotifier {
  SurusModuDenetleyicisi({
    required this.konumIzniniSagla,
    required this.turkiyeKonumu,
    required this.konumDegisti,
    required this.bolgeyiCek,
    required this.haritaDenetleyicisi,
    required this.yakinlastirma,
    Future<Position> Function()? anlikKonum,
    Stream<Position> Function(LocationSettings ayar)? konumAkisi,
  })  : _anlikKonum = anlikKonum ?? _cihazinAnlikKonumu,
        _konumAkisi = konumAkisi ?? _cihazinKonumAkisi;

  static const double _drivingFetchRadiusMeters = 30000;
  static const double _drivingFetchMoveMeters = 1200;
  static const Duration _drivingFetchInterval = Duration(seconds: 45);

  /// Konum servisini ve iznini denetler, gerekirse izin ister.
  final Future<bool> Function() konumIzniniSagla;

  /// Türkiye dışındaki konum için `null` döner; o konum yok sayılır.
  final LatLng? Function(Position position) turkiyeKonumu;

  /// Geçerli her yeni konumda çağrılır: ekran konumu ve hesapları günceller.
  final ValueChanged<LatLng> konumDegisti;

  /// Sürüş yarıçapında bölge çeker.
  final Future<void> Function(
    LatLng center, {
    required double maxDistMeters,
    required int maxResults,
  }) bolgeyiCek;

  final GoogleMapController? Function() haritaDenetleyicisi;
  final double Function() yakinlastirma;

  // Testte gerçek GPS yerine sahte konum verilebilsin diye enjekte ediliyor.
  final Future<Position> Function() _anlikKonum;
  final Stream<Position> Function(LocationSettings ayar) _konumAkisi;

  static Future<Position> _cihazinAnlikKonumu() =>
      Geolocator.getCurrentPosition(desiredAccuracy: LocationAccuracy.high);

  static Stream<Position> _cihazinKonumAkisi(LocationSettings ayar) =>
      Geolocator.getPositionStream(locationSettings: ayar);

  StreamSubscription<Position>? _drivingPositionSubscription;
  bool _drivingModeEnabled = false;
  bool _isStartingDrivingMode = false;
  String? _drivingError;
  LatLng? _lastDrivingFetchLocation;
  DateTime? _lastDrivingFetchAt;

  // Ekran kapandıktan sonra dönen bir `await` artık ekrana dokunmamalı;
  // eski koddaki `mounted` denetiminin karşılığı.
  bool _kapandi = false;

  bool get acik => _drivingModeEnabled;
  bool get basliyor => _isStartingDrivingMode;

  /// Kullanıcıya gösterilecek sürüş hatası; yoksa `null`.
  String? get hata => _drivingError;

  Future<void> acKapat() async {
    if (_drivingModeEnabled) {
      durdur();
      return;
    }
    await baslat();
  }

  Future<void> baslat() async {
    if (_isStartingDrivingMode) return;
    _isStartingDrivingMode = true;
    _drivingError = null;
    notifyListeners();

    final permissionGranted = await konumIzniniSagla();
    if (_kapandi) return;
    if (!permissionGranted) {
      _isStartingDrivingMode = false;
      _drivingError = 'Konum izni olmadan sürüş takibi açılamaz.';
      notifyListeners();
      return;
    }

    try {
      final position = await _anlikKonum().timeout(const Duration(seconds: 6));
      final location = turkiyeKonumu(position);
      if (_kapandi) return;
      if (location == null) {
        _isStartingDrivingMode = false;
        _drivingError = 'Geçerli Türkiye konumu alınamadı.';
        notifyListeners();
        return;
      }

      _drivingModeEnabled = true;
      _isStartingDrivingMode = false;
      _lastDrivingFetchLocation = location;
      _lastDrivingFetchAt = DateTime.now();
      notifyListeners();
      konumDegisti(location);
      unawaited(bolgeyiCek(
        location,
        maxDistMeters: _drivingFetchRadiusMeters,
        maxResults: 300,
      ));
      _followDrivingCamera(location);
      _listenToDrivingPosition();
    } catch (e) {
      if (_kapandi) return;
      _isStartingDrivingMode = false;
      _drivingError = 'Canlı konum başlatılamadı.';
      notifyListeners();
    }
  }

  void _listenToDrivingPosition() {
    _drivingPositionSubscription?.cancel();
    const locationSettings = LocationSettings(
      accuracy: LocationAccuracy.high,
      distanceFilter: 100,
    );
    _drivingPositionSubscription = _konumAkisi(locationSettings).listen(
      _handleDrivingPosition,
      onError: (_) {
        if (_kapandi) return;
        _drivingError = 'Canlı konum geçici olarak alınamıyor.';
        notifyListeners();
      },
    );
  }

  void _handleDrivingPosition(Position position) {
    final location = turkiyeKonumu(position);
    if (location == null || _kapandi) return;
    _drivingError = null;
    notifyListeners();
    konumDegisti(location);
    _followDrivingCamera(location);
    _refreshDrivingRegionIfNeeded(location);
  }

  void _followDrivingCamera(LatLng location) {
    final currentZoom = yakinlastirma();
    final zoom = currentZoom < 14 ? 14.0 : currentZoom;
    haritaDenetleyicisi()?.animateCamera(
      CameraUpdate.newCameraPosition(
        CameraPosition(target: location, zoom: zoom),
      ),
    );
  }

  /// Her konumda değil, en az 1,2 km yol alınıp 45 saniye geçince çeker;
  /// yoksa sürüş sırasında sunucuya her 100 metrede bir gidilirdi.
  void _refreshDrivingRegionIfNeeded(LatLng location) {
    final lastLocation = _lastDrivingFetchLocation;
    final lastFetchAt = _lastDrivingFetchAt;
    final now = DateTime.now();
    if (lastLocation != null && lastFetchAt != null) {
      final movedKm = getDistanceKm(
        lastLocation.latitude,
        lastLocation.longitude,
        location.latitude,
        location.longitude,
      );
      final movedMeters = (movedKm ?? 0) * 1000;
      final tooSoon = now.difference(lastFetchAt) < _drivingFetchInterval;
      if (movedMeters < _drivingFetchMoveMeters || tooSoon) return;
    }

    _lastDrivingFetchLocation = location;
    _lastDrivingFetchAt = now;
    unawaited(bolgeyiCek(
      location,
      maxDistMeters: _drivingFetchRadiusMeters,
      maxResults: 300,
    ));
  }

  void durdur() {
    _drivingPositionSubscription?.cancel();
    _drivingPositionSubscription = null;
    if (_kapandi) return;
    _drivingModeEnabled = false;
    _isStartingDrivingMode = false;
    _drivingError = null;
    _lastDrivingFetchLocation = null;
    _lastDrivingFetchAt = null;
    notifyListeners();
  }

  @override
  void dispose() {
    _kapandi = true;
    _drivingPositionSubscription?.cancel();
    _drivingPositionSubscription = null;
    super.dispose();
  }
}

/// İstasyona yol tarifini Google Haritalar uygulamasında, uygulama yoksa
/// tarayıcıda açar. Açarken hata olursa [acilamadi] çağrılır.
Future<void> yolTarifiniAc(
  Station station, {
  required VoidCallback acilamadi,
}) async {
  unawaited(AnalyticsService.logDirectionsRequested(
    stationId: station.id,
    brand: station.brand,
  ));
  final latitude = station.latitude;
  final longitude = station.longitude;
  if (latitude == null || longitude == null) return;

  final uri = Uri.parse('google.navigation:q=$latitude,$longitude&mode=d');
  try {
    if (await canLaunchUrl(uri)) {
      await launchUrl(uri, mode: LaunchMode.externalApplication);
      return;
    }
    final webUri = Uri.parse(
      'https://www.google.com/maps/dir/?api=1&destination=$latitude,$longitude',
    );
    await launchUrl(webUri, mode: LaunchMode.externalApplication);
  } catch (e) {
    acilamadi();
  }
}

/// Sürüş takibi açıkken haritanın üstündeki şerit: en yakın istasyon,
/// uzaklığı ve seçili yakıtın fiyatı; "Git" yol tarifini açar, çarpı takibi
/// kapatır.
class SurusSeridi extends StatelessWidget {
  final Station? targetStation;
  final double? distanceKm;
  final String selectedFuel;
  final bool isFetchingStations;
  final ValueChanged<Station> onStationTap;
  final ValueChanged<Station> onDirections;
  final VoidCallback onClose;

  const SurusSeridi({
    super.key,
    required this.targetStation,
    required this.distanceKm,
    required this.selectedFuel,
    required this.isFetchingStations,
    required this.onStationTap,
    required this.onDirections,
    required this.onClose,
  });

  @override
  Widget build(BuildContext context) {
    final station = targetStation;
    final distance = distanceKm;
    final priceText = station?.priceTextFor(selectedFuel);
    final stationLine = station == null
        ? (isFetchingStations
            ? 'Yakındaki istasyonlar güncelleniyor'
            : 'Seçili yakıt için yakın istasyon aranıyor')
        : '${station.brand} • ${distance?.toStringAsFixed(1) ?? '-'} km • ${priceText ?? '-'} TL';

    return GestureDetector(
      onTap: station == null ? null : () => onStationTap(station),
      child: Container(
        margin: const EdgeInsets.symmetric(horizontal: 18),
        padding: const EdgeInsets.fromLTRB(14, 11, 10, 11),
        decoration: BoxDecoration(
          color: const Color(0xFF111827).withValues(alpha: 0.96),
          borderRadius: BorderRadius.circular(22),
          border: Border.all(color: const Color(0xFF10B981), width: 1.2),
          boxShadow: [
            BoxShadow(
              color: Colors.black.withValues(alpha: 0.20),
              offset: const Offset(0, 8),
              blurRadius: 18,
            ),
          ],
        ),
        child: Row(
          children: [
            Container(
              width: 34,
              height: 34,
              decoration: const BoxDecoration(
                color: Color(0xFF10B981),
                shape: BoxShape.circle,
              ),
              child: const Icon(
                Icons.navigation_rounded,
                color: Colors.white,
                size: 19,
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisSize: MainAxisSize.min,
                children: [
                  const Text(
                    'Sürüş takibi açık',
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                      color: Colors.white,
                      fontWeight: FontWeight.w900,
                      fontSize: 13,
                    ),
                  ),
                  const SizedBox(height: 2),
                  Text(
                    stationLine,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      color: Color(0xFFD1FAE5),
                      fontWeight: FontWeight.w800,
                      fontSize: 11,
                    ),
                  ),
                ],
              ),
            ),
            if (station != null) ...[
              const SizedBox(width: 8),
              GestureDetector(
                onTap: () => onDirections(station),
                child: Container(
                  height: 34,
                  padding: const EdgeInsets.symmetric(horizontal: 12),
                  alignment: Alignment.center,
                  decoration: BoxDecoration(
                    color: const Color(0xFF10B981),
                    borderRadius: BorderRadius.circular(999),
                  ),
                  child: const Text(
                    'Git',
                    style: TextStyle(
                      color: Colors.white,
                      fontWeight: FontWeight.w900,
                      fontSize: 12,
                    ),
                  ),
                ),
              ),
            ],
            const SizedBox(width: 6),
            GestureDetector(
              onTap: onClose,
              child: const SizedBox(
                width: 30,
                height: 34,
                child: Icon(
                  Icons.close_rounded,
                  color: Color(0xFFD1D5DB),
                  size: 20,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
