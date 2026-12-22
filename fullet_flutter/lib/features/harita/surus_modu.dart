import 'dart:async';

import 'package:flutter/material.dart';
import 'package:geolocator/geolocator.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../models/station.dart';
import '../../services/analytics_service.dart';
import '../../utils/distance_calculator.dart';
import 'harita_konumu.dart';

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
    required this.konumDegisti,
    required this.bolgeyiCek,
    required this.haritaDenetleyicisi,
    required this.yakinlastirma,
    Future<Position> Function()? anlikKonum,
    Stream<Position> Function(LocationSettings ayar)? konumAkisi,
    DateTime Function()? saat,
  })  : _anlikKonum = anlikKonum ?? _cihazinAnlikKonumu,
        _konumAkisi = konumAkisi ?? _cihazinKonumAkisi,
        _saat = saat ?? DateTime.now;

  static const double _cekimYaricapiMetre = 30000;
  static const int _cekimEnFazlaIstasyon = 300;
  static const double _yenilemeMesafesiMetre = 1200;
  static const Duration _yenilemeAraligi = Duration(seconds: 45);

  /// Konum servisini ve iznini denetler, gerekirse izin ister.
  final Future<bool> Function() konumIzniniSagla;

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

  // Testte gerçek GPS ve saat yerine sahteleri verilebilsin diye enjekte
  // ediliyor.
  final Future<Position> Function() _anlikKonum;
  final Stream<Position> Function(LocationSettings ayar) _konumAkisi;
  final DateTime Function() _saat;

  static Future<Position> _cihazinAnlikKonumu() =>
      Geolocator.getCurrentPosition(desiredAccuracy: LocationAccuracy.high);

  static Stream<Position> _cihazinKonumAkisi(LocationSettings ayar) =>
      Geolocator.getPositionStream(locationSettings: ayar);

  StreamSubscription<Position>? _konumAboneligi;
  bool _acik = false;
  bool _basliyor = false;
  String? _hata;
  LatLng? _sonCekimKonumu;
  DateTime? _sonCekimZamani;

  // Ekran kapandıktan sonra dönen bir `await` artık ekrana dokunmamalı;
  // eski koddaki `mounted` denetiminin karşılığı.
  bool _kapandi = false;

  bool get acik => _acik;
  bool get basliyor => _basliyor;

  /// Kullanıcıya gösterilecek sürüş hatası; yoksa `null`.
  String? get hata => _hata;

  Future<void> acKapat() async {
    if (_acik) {
      durdur();
      return;
    }
    await baslat();
  }

  Future<void> baslat() async {
    if (_basliyor) return;
    _basliyor = true;
    _hata = null;
    notifyListeners();

    final izinVar = await konumIzniniSagla();
    if (_kapandi) return;
    if (!izinVar) {
      _basliyor = false;
      _hata = 'Konum izni olmadan sürüş takibi açılamaz.';
      notifyListeners();
      return;
    }

    try {
      final gelen = await _anlikKonum().timeout(const Duration(seconds: 6));
      final konum = turkiyeKonumu(gelen);
      if (_kapandi) return;
      if (konum == null) {
        _basliyor = false;
        _hata = 'Geçerli Türkiye konumu alınamadı.';
        notifyListeners();
        return;
      }

      _acik = true;
      _basliyor = false;
      _sonCekimKonumu = konum;
      _sonCekimZamani = _saat();
      notifyListeners();
      konumDegisti(konum);
      unawaited(bolgeyiCek(
        konum,
        maxDistMeters: _cekimYaricapiMetre,
        maxResults: _cekimEnFazlaIstasyon,
      ));
      _kamerayiTasi(konum);
      _konumuDinle();
    } catch (e) {
      if (_kapandi) return;
      _basliyor = false;
      _hata = 'Canlı konum başlatılamadı.';
      notifyListeners();
    }
  }

  void _konumuDinle() {
    _konumAboneligi?.cancel();
    const ayar = LocationSettings(
      accuracy: LocationAccuracy.high,
      distanceFilter: 100,
    );
    _konumAboneligi = _konumAkisi(ayar).listen(
      _konumGeldi,
      onError: (_) {
        if (_kapandi) return;
        _hata = 'Canlı konum geçici olarak alınamıyor.';
        notifyListeners();
      },
    );
  }

  void _konumGeldi(Position gelen) {
    final konum = turkiyeKonumu(gelen);
    if (konum == null || _kapandi) return;
    _hata = null;
    notifyListeners();
    konumDegisti(konum);
    _kamerayiTasi(konum);
    _bolgeyiGerekirseYenile(konum);
  }

  void _kamerayiTasi(LatLng konum) {
    final simdikiYakinlik = yakinlastirma();
    final yakinlik = simdikiYakinlik < 14 ? 14.0 : simdikiYakinlik;
    haritaDenetleyicisi()?.animateCamera(
      CameraUpdate.newCameraPosition(
        CameraPosition(target: konum, zoom: yakinlik),
      ),
    );
  }

  /// Her konumda değil, en az 1,2 km yol alınıp 45 saniye geçince çeker;
  /// yoksa sürüş sırasında sunucuya her 100 metrede bir gidilirdi.
  void _bolgeyiGerekirseYenile(LatLng konum) {
    final sonKonum = _sonCekimKonumu;
    final sonZaman = _sonCekimZamani;
    final simdi = _saat();
    if (sonKonum != null && sonZaman != null) {
      final yolKm = getDistanceKm(
        sonKonum.latitude,
        sonKonum.longitude,
        konum.latitude,
        konum.longitude,
      );
      final yolMetre = (yolKm ?? 0) * 1000;
      final erken = simdi.difference(sonZaman) < _yenilemeAraligi;
      if (yolMetre < _yenilemeMesafesiMetre || erken) return;
    }

    _sonCekimKonumu = konum;
    _sonCekimZamani = simdi;
    unawaited(bolgeyiCek(
      konum,
      maxDistMeters: _cekimYaricapiMetre,
      maxResults: _cekimEnFazlaIstasyon,
    ));
  }

  void durdur() {
    _konumAboneligi?.cancel();
    _konumAboneligi = null;
    if (_kapandi) return;
    _acik = false;
    _basliyor = false;
    _hata = null;
    _sonCekimKonumu = null;
    _sonCekimZamani = null;
    notifyListeners();
  }

  @override
  void dispose() {
    _kapandi = true;
    _konumAboneligi?.cancel();
    _konumAboneligi = null;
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
