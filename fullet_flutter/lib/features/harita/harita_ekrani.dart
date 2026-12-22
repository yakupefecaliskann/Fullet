import 'dart:async';
import 'package:flutter/material.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';
import 'package:provider/provider.dart';

import '../../models/station.dart';
import '../../providers/user_preferences_provider.dart';
import '../../services/analytics_service.dart';
import '../../services/supabase_service.dart';
import '../../theme/pano.dart';
import '../../utils/brand_utils.dart';
import '../../utils/distance_calculator.dart';
import '../fiyatlar/fiyatlar_denetleyicisi.dart';
import '../fiyatlar/yakit_secici.dart';
import '../kabuk/geri_tusu.dart';
import 'harita_dugmeleri.dart';
import 'harita_durumlari.dart';
import 'harita_filtreleri.dart';
import 'harita_isaretcileri.dart';
import 'harita_istasyonlari.dart';
import 'harita_konumu.dart';
import 'harita_kumeleme.dart';
import 'istasyon_arama.dart';
import 'istasyon_paneli.dart';
import 'istasyon_paneli_yeri.dart';
import 'surus_modu.dart';

/// Harita sekmesi: istasyonlar, yakıt ve marka seçimi, arama, sürüş takibi.
class HaritaEkrani extends StatefulWidget {
  const HaritaEkrani({super.key});

  @override
  State<HaritaEkrani> createState() => _HaritaEkraniState();
}

class _HaritaEkraniState extends State<HaritaEkrani> {
  GoogleMapController? _mapController;

  /// Harita hazır olmadan istenen kamera; hazır olunca uygulanır.
  CameraPosition? _bekleyenKamera;

  /// Kullanıcının konumu; bilinmiyorsa ([KonumDurumu.biliniyor] değilse)
  /// haritanın açıldığı yer: seçili ilin ortası, il de yoksa İstanbul.
  LatLng _currentLocation = const LatLng(41.0082, 28.9784);
  List<Station> _stations = [];
  bool _isLoading = true;
  bool _isFetchingStations = false;
  String? _stationLoadError;
  KonumDurumu _locationState = KonumDurumu.checking;

  Station? _visibleStation;
  final ValueNotifier<Set<Marker>> _markersNotifier = ValueNotifier({});
  double _currentZoom = 12;
  Set<String> _selectedBrands = {};

  /// Ülke genelinde şu anda verisi olan markalar. `null` = henüz bilinmiyor
  /// (sorgu dönmedi ya da başarısız) ve bu durumda hiçbir çip kısıtlanmaz.
  /// Bkz. `SupabaseService.fetchBrandAvailability` — fail-open kasıtlı.
  Set<String>? _availableBrandKeys;

  Timer? _fetchDebouncer;
  Timer? _markerDebouncer;
  int _stationFetchSerial = 0;
  int _markerBuildSerial = 0;

  /// Ekrana dokunuş sayısı. Konum aranırken artarsa kullanıcı haritayı kendisi
  /// yönetiyordur, kamera konumuna geri çekilmez.
  int _dokunus = 0;
  int? _renderedZoomBucket;
  LatLng? _lastFetchCenter;
  double? _lastFetchRadiusMeters;
  late final SurusModuDenetleyicisi _surusModu;

  /// `build()` tercihleri izlediği için her bildirim `didChangeDependencies`'i
  /// tetikler. İşaretçiler yalnızca onları etkileyen tercih değişince yeniden
  /// çizilir; istasyona dokunmak (`rememberStation`) haritayı çizdirmesin.
  String? _cizilenImza;

  /// Favoriler seyreltmede öne alınır, bu yüzden imzada.
  String _imza(UserPreferencesProvider p) =>
      '${p.selectedFuel}|${(p.favoriteStationIds.toList()..sort()).join(",")}';

  @override
  void initState() {
    super.initState();
    _surusModu = SurusModuDenetleyicisi(
      konumIzniniSagla: _ensureLocationPermission,
      konumDegisti: _surusKonumuGeldi,
      bolgeyiCek: _fetchStationsForRegion,
      haritaDenetleyicisi: () => _mapController,
      yakinlastirma: () => _currentZoom,
    )..addListener(_surusModuDegisti);
    context.read<GeriTusu>().once = _geriTusu;
    WidgetsBinding.instance.addPostFrameCallback((_) => _initData());
  }

  /// Sürüş durumu düğmede, şeritte ve durum mesajında okunuyor.
  void _surusModuDegisti() {
    if (mounted) setState(() {});
  }

  void _surusKonumuGeldi(LatLng location) {
    setState(() {
      _currentLocation = location;
      _locationState = KonumDurumu.precise;
    });
    _isaretcileriYenile();
  }

  /// İstasyon paneli açıksa geri tuşu onu kapatır.
  bool _geriTusu() {
    if (_visibleStation == null) return false;
    _paneliKapat();
    return true;
  }

  Future<void> _initData() async {
    unawaited(_loadBrandAvailability());
    // Kesin konum saniyeler sürebilir; istasyonlar onu beklemez. Kamera kesin
    // konuma kayınca oranın istasyonları da gelir (onCameraIdle).
    final izinli = await _bilinenYereGit();
    if (!mounted) return;
    if (izinli) unawaited(_kesinKonumaGit());
    await _fetchStationsForRegion(_currentLocation);
    if (!mounted) return;
    // Arama açılınca beklenmesin; hata olursa arama yeniden ister.
    SupabaseService.fetchAllActiveStations().ignore();
  }

  /// Marka çiplerinin "verisi yok" etiketini besler. Başarısız olursa
  /// `_availableBrandKeys` `null` kalır ve filtre çubuğu denetim öncesi gibi
  /// davranır — yani bu çağrının çökmesi hiçbir şeyi bozmaz.
  Future<void> _loadBrandAvailability() async {
    final keys = await SupabaseService.fetchBrandAvailability();
    if (!mounted || keys == null) return;
    setState(() => _availableBrandKeys = keys);
  }

  /// Beklemeden bilinen yere gider: son bilinen konum, yoksa seçili il. Konum
  /// izni varsa `true`.
  Future<bool> _bilinenYereGit() async {
    final izinli = await _ensureLocationPermission();
    final son = izinli ? await sonBilinenYer() : null;
    if (!mounted) return izinli;
    if (son != null) {
      _locationState = KonumDurumu.fallback;
      _haritayiTasi(son, 12);
      return izinli;
    }
    final il = context.read<FiyatlarDenetleyicisi>().il;
    final merkez = il == null ? null : await SupabaseService.ilMerkezi(il);
    if (merkez != null && mounted) _haritayiTasi(merkez, 11);
    return izinli;
  }

  /// Konumu arar. Arama sürerken kullanıcı haritaya dokunduysa kamera
  /// kımıldamaz.
  Future<void> _kesinKonumaGit({double? yakinlik}) async {
    final dokunus = _dokunus;
    final bulunan = await konumuBul();
    if (!mounted) return;
    if (bulunan == null) {
      if (_locationState == KonumDurumu.checking) {
        setState(() => _locationState = KonumDurumu.bulunamadi);
      }
      return;
    }
    _locationState = bulunan.state;
    if (dokunus == _dokunus) {
      _haritayiTasi(bulunan.location, yakinlik ?? bulunan.zoom);
    } else {
      setState(() => _currentLocation = bulunan.location);
    }
  }

  void _haritayiTasi(LatLng yer, double yakinlik) {
    setState(() => _currentLocation = yer);
    final kamera = CameraPosition(target: yer, zoom: yakinlik);
    final harita = _mapController;
    if (harita == null) {
      _bekleyenKamera = kamera;
    } else {
      unawaited(harita.animateCamera(CameraUpdate.newCameraPosition(kamera)));
    }
  }

  /// Bilinen konuma hemen gider, sonra tazesini arar: sekme açık kaldıkça
  /// eldeki konum saatler öncesinden olabilir. Konum bilinmiyorsa izni yeniden
  /// ister.
  Future<void> _konumumaGit() async {
    if (_locationState.biliniyor) {
      _haritayiTasi(_currentLocation, 14);
      return _kesinKonumaGit(yakinlik: 14);
    }
    setState(() => _locationState = KonumDurumu.checking);
    if (await _bilinenYereGit() && mounted) await _kesinKonumaGit();
  }

  Future<bool> _ensureLocationPermission() async {
    final engel = await konumIzniEngeli();
    if (engel != null && mounted) setState(() => _locationState = engel);
    return engel == null;
  }

  Future<void> _fetchStationsForRegion(
    LatLng center, {
    double maxDistMeters = 20000,
    int? maxResults,
    Set<String>? brandKeys,
  }) async {
    final requestId = ++_stationFetchSerial;
    final selectedBrandKeys = brandKeys ?? _selectedBrands;
    if (mounted && !_isLoading) {
      setState(() => _isFetchingStations = true);
    }
    final data = await SupabaseService.fetchStations(
      latitude: center.latitude,
      longitude: center.longitude,
      maxDistMeters: maxDistMeters,
      maxResults: maxResults ?? cekilecekEnFazlaIstasyon(_currentZoom),
      brandKeys: selectedBrandKeys,
    );
    if (!mounted || requestId != _stationFetchSerial) return;
    setState(() {
      _stations = data;
      _lastFetchCenter = center;
      _lastFetchRadiusMeters = maxDistMeters;
      _stationLoadError = SupabaseService.lastStationFetchError;
      _isLoading = false;
      _isFetchingStations = false;
    });
    _isaretcileriYenile();
  }

  void _isaretcileriYenile() {
    if (!mounted) return;
    _cizilenImza = _imza(context.read<UserPreferencesProvider>());
    _scheduleMarkerRefresh(force: true);
  }

  void _scheduleMarkerRefresh({
    bool force = false,
    Duration delay = Duration.zero,
  }) {
    if (!mounted) return;
    final nextBucket = isaretciKovasi(_currentZoom);
    if (!force && nextBucket == _renderedZoomBucket) return;

    _markerDebouncer?.cancel();
    _markerDebouncer = Timer(delay, () {
      if (!mounted) return;
      unawaited(_buildMarkers());
    });
  }

  Future<void> _buildMarkers() async {
    final buildId = ++_markerBuildSerial;
    final prefs = context.read<UserPreferencesProvider>();
    final selectedFuel = prefs.selectedFuel;
    final zoom = _currentZoom;
    final displayStations = haritaIstasyonlari(
      _stations,
      fuelType: selectedFuel,
      selectedBrands: _selectedBrands,
    );
    final markerFutures = <Future<Marker>>[];

    if (zoom < 11.0 && displayStations.length > 25) {
      final clusters = istasyonKumeleri(
        stations: displayStations,
        fuelType: selectedFuel,
        zoom: zoom,
        currentLocation: _currentLocation,
      );
      for (final cluster in clusters) {
        // zoom < 11: tüm cluster'lar (tek istasyonlu dahil) cluster marker olarak göster
        markerFutures.add(kumeIsaretcisi(
          cluster: cluster,
          onTap: () {
            _mapController?.animateCamera(
              CameraUpdate.newCameraPosition(
                CameraPosition(
                  target: cluster.center,
                  zoom: (zoom + 1.4).clamp(8.5, 15.5).toDouble(),
                ),
              ),
            );
          },
        ));
      }
    } else {
      final visibleStations = seyreltilmisIstasyonlar(
        stations: displayStations,
        fuelType: selectedFuel,
        zoom: zoom,
        favoriteStationIds: prefs.favoriteStationIds,
        selectedBrands: _selectedBrands,
        currentLocation: _currentLocation,
      );
      final useCompactMarkers = zoom < 13;
      for (final station in visibleStations) {
        markerFutures.add(istasyonIsaretcisi(
          station: station,
          selectedFuel: selectedFuel,
          compact: useCompactMarkers,
          selectedStationId: _visibleStation?.id,
          onTap: () {
            _selectStation(station);
          },
        ));
      }
    }

    final markerList = await Future.wait(markerFutures);
    if (!mounted || buildId != _markerBuildSerial) return;
    _renderedZoomBucket = isaretciKovasi(zoom);
    _markersNotifier.value = markerList.toSet();
  }

  @override
  void dispose() {
    _fetchDebouncer?.cancel();
    _markerDebouncer?.cancel();
    _surusModu.dispose();
    // H2: Diğer tüm kaynaklar burada temizleniyordu, yalnızca bu atlanmıştı.
    _markersNotifier.dispose();
    _mapController?.dispose();
    super.dispose();
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_isLoading) return;
    if (_imza(context.read<UserPreferencesProvider>()) != _cizilenImza) {
      _isaretcileriYenile();
    }
  }

  void _selectFuel(String fuelKey) {
    context.read<UserPreferencesProvider>().setSelectedFuel(fuelKey);
    setState(() => _visibleStation = null);
    _isaretcileriYenile();
  }

  String? get _statusMessage => haritaDurumMesaji(
        stationLoadError: _stationLoadError,
        drivingError: _surusModu.hata,
        locationState: _locationState,
      );

  /// Sürüş hedefi fiyatlı istasyonlardan seçilir: fiyatı bilinmeyen konum
  /// istasyonu "en yakın" diye gösterilmez.
  Widget _buildDrivingBanner(UserPreferencesProvider prefs) {
    final station = enYakinIstasyon(
        fiyatliIstasyonlar(_stations, prefs.selectedFuel), _currentLocation);
    return SurusSeridi(
      targetStation: station,
      distanceKm: getDistanceKm(_currentLocation.latitude,
          _currentLocation.longitude, station?.latitude, station?.longitude),
      selectedFuel: prefs.selectedFuel,
      isFetchingStations: _isFetchingStations,
      onStationTap: (station) => _selectStation(station, animate: true),
      onDirections: _yolTarifi,
      onClose: _surusModu.durdur,
    );
  }

  Widget _buildStatusBanner() {
    final message = _statusMessage;
    if (message == null) return const SizedBox.shrink();
    return HaritaDurumSeridi(
      message: message,
      isError: _stationLoadError != null || _surusModu.hata != null,
      onRetry:
          _stationLoadError != null ? _retryStationFetch : _surusModu.baslat,
    );
  }

  Widget _buildEmptyState(UserPreferencesProvider prefs) {
    return Positioned(
      top: MediaQuery.of(context).size.height * 0.34,
      left: 26,
      right: 26,
      child: BosHaritaKarti(
        hasError: _stationLoadError != null,
        selectedBrands: _selectedBrands,
        availableBrandKeys: _availableBrandKeys,
        selectedFuel: prefs.selectedFuel,
        onRetry: _retryStationFetch,
        onClearFilters: _clearBrandFilters,
      ),
    );
  }

  void _retryStationFetch() {
    _fetchStationsForRegion(
      _lastFetchCenter ?? _currentLocation,
      maxDistMeters: _lastFetchRadiusMeters ?? 20000,
      maxResults: cekilecekEnFazlaIstasyon(_currentZoom),
      brandKeys: _selectedBrands,
    );
  }

  void _clearBrandFilters() {
    if (_selectedBrands.isEmpty) return;
    final center = _lastFetchCenter ?? _currentLocation;
    final radius = _lastFetchRadiusMeters ?? 20000;
    setState(() {
      _selectedBrands = {};
      _visibleStation = null;
    });
    unawaited(AnalyticsService.logBrandFilterChanged(const []));
    unawaited(_fetchStationsForRegion(
      center,
      maxDistMeters: radius,
      maxResults: cekilecekEnFazlaIstasyon(_currentZoom),
      brandKeys: const {},
    ));
  }

  void _toggleBrandFilter(String brandKey) {
    final next = {..._selectedBrands};
    if (next.contains(brandKey)) {
      next.remove(brandKey);
    } else {
      // Verisi olmayan bir markayı SEÇMEK, kullanıcıyı garanti boş bir
      // haritaya götürürdü. Eskiden tam bu oluyordu: Shell çipi (listedeki
      // İLK çip) 9 Eylül'den beri boş harita döndürüyor ve boş-durum metni
      // "haritayı kaydırarak farklı bölgede ara" diyerek hiç var olmayan
      // istasyonları aratıyordu. Artık seçim hiç uygulanmıyor ve sebep
      // söyleniyor. Seçimi KALDIRMAK her zaman serbest (yukarıdaki dal),
      // yoksa kullanıcı filtresine kilitlenebilirdi.
      if (isBrandDataUnavailable(brandKey, _availableBrandKeys)) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              '${brandLabelForKey(brandKey)} fiyatları şu anda alınamıyor. '
              'Kaynak yeniden yayına girdiğinde bu marka kendiliğinden döner.',
            ),
          ),
        );
        return;
      }
      next.add(brandKey);
    }
    final center = _lastFetchCenter ?? _currentLocation;
    final radius = _lastFetchRadiusMeters ?? 20000;
    setState(() {
      _selectedBrands = next;
      _visibleStation = null;
    });
    unawaited(AnalyticsService.logBrandFilterChanged(
      brandLabelsForKeys(next),
    ));
    unawaited(_fetchStationsForRegion(
      center,
      maxDistMeters: radius,
      maxResults: cekilecekEnFazlaIstasyon(_currentZoom),
      brandKeys: next,
    ));
  }

  void _yolTarifi(Station station) {
    unawaited(yolTarifiniAc(station, acilamadi: () {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Yol tarifi açılamadı.')),
      );
    }));
  }

  void _paneliKapat() {
    setState(() => _visibleStation = null);
    unawaited(_buildMarkers());
  }

  void _favoriDegistir(Station station) {
    final prefs = context.read<UserPreferencesProvider>();
    unawaited(AnalyticsService.logFavoriteToggled(
      stationId: station.id,
      isFavorited: !prefs.isFavoriteStation(station.id),
    ));
    unawaited(prefs.toggleFavoriteStation(station.id));
  }

  void _showStationSearch() {
    final prefs = context.read<UserPreferencesProvider>();
    istasyonAramasiniAc(
      context,
      IstasyonAramaSayfasi(
        istasyonlariGetir: SupabaseService.fetchAllActiveStations,
        location: _locationState.biliniyor ? _currentLocation : null,
        selectedFuel: prefs.selectedFuel,
        selectedBrands: _selectedBrands,
        favoriteStationIds: prefs.favoriteStationIds,
        recentStationIds: prefs.recentStationIds,
        onSearchSubmitted: () =>
            unawaited(AnalyticsService.logSearchPerformed()),
        onStationSelected: (station) {
          _selectStation(station, animate: true);
        },
      ),
    );
  }

  void _selectStation(Station station, {bool animate = false}) {
    final prefs = context.read<UserPreferencesProvider>();
    if (station.id.isNotEmpty) {
      unawaited(prefs.rememberStation(station.id));
    }
    unawaited(AnalyticsService.logStationTapped(
      stationId: station.id,
      brand: station.brand,
      selectedFuel: prefs.selectedFuel,
      price: station.priceValueFor(prefs.selectedFuel),
    ));
    setState(() => _visibleStation = station);
    unawaited(_buildMarkers()); // Refresh selected marker state
    if (!animate) return;

    final latitude = station.latitude;
    final longitude = station.longitude;
    if (latitude == null || longitude == null) return;
    // Shift camera slightly south so the pin appears above the bottom sheet peek
    _mapController?.animateCamera(
      CameraUpdate.newCameraPosition(
        CameraPosition(
          target: LatLng(latitude - 0.004, longitude),
          zoom: 14.2,
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final prefs = context.watch<UserPreferencesProvider>();
    // Alta sabitlenen kontroller altlarındaki çubuğun arkasında kalmasın diye
    // bu değer kadar yukarı kayar. AnaKabuk'un içinde değer 0: Scaffold,
    // `bottomNavigationBar` varken gövdeyi çubuğun üstünde bitirir ve gövdenin
    // MediaQuery'sinden alt dolguyu düşürür; sistem çubuğunun payını
    // NavigationBar kendi SafeArea'sıyla alır. Klavye açıkken viewPadding
    // korunur (1.0.x'teki gibi); kabuksuz değer sistem çubuğunun yüksekliği.
    final bottomInset = MediaQuery.of(context).viewPadding.bottom;

    return Scaffold(
      body: Listener(
        onPointerDown: (_) => _dokunus++,
        child: Stack(
          children: [
            // ValueListenableBuilder ile sarmalayarak sadece marker değiştiğinde
            // haritayı render etmesini, bütün arayüzü tekrar çizmemesini sağlıyoruz
            ValueListenableBuilder<Set<Marker>>(
              valueListenable: _markersNotifier,
              builder: (context, markers, child) {
                return GoogleMap(
                  key: const ValueKey('main_google_map'),
                  mapType: MapType.normal,
                  initialCameraPosition:
                      CameraPosition(target: _currentLocation, zoom: 12),
                  // Başka sekme açıkken GPS çalışmasın.
                  myLocationEnabled:
                      _locationState.biliniyor && Visibility.of(context),
                  myLocationButtonEnabled: false,
                  zoomControlsEnabled: false,
                  compassEnabled: false,
                  mapToolbarEnabled: false,
                  buildingsEnabled: false,
                  trafficEnabled: false,
                  markers: markers,
                  // L2: `setMapStyle` deprecate edildi. Stil artık widget
                  // parametresi; tema değişince (telefon ya da elle) ekran
                  // Theme'e bağlı olduğu için yeniden inşa edilir, stil de değişir.
                  style: PanoTema.haritaStili(context.pano),
                  onMapCreated: (controller) {
                    _mapController = controller;
                    if (_bekleyenKamera case final kamera?) {
                      _bekleyenKamera = null;
                      unawaited(controller
                          .moveCamera(CameraUpdate.newCameraPosition(kamera)));
                    }
                  },
                  onCameraMove: (position) {
                    final previousBucket = isaretciKovasi(_currentZoom);
                    _currentZoom = position.zoom;
                    if (isaretciKovasi(position.zoom) != previousBucket) {
                      _scheduleMarkerRefresh(
                        force: true,
                        delay: const Duration(milliseconds: 80),
                      );
                    }
                  },
                  onTap: (_) {
                    if (_visibleStation != null) _paneliKapat();
                  },
                  onCameraIdle: () async {
                    if (_mapController == null) return;
                    _scheduleMarkerRefresh(force: true);

                    final bounds = await _mapController!.getVisibleRegion();
                    final center = LatLng(
                        (bounds.northeast.latitude +
                                bounds.southwest.latitude) /
                            2,
                        (bounds.northeast.longitude +
                                bounds.southwest.longitude) /
                            2);
                    final radiusKm = getDistanceKm(
                          center.latitude,
                          center.longitude,
                          bounds.northeast.latitude,
                          bounds.northeast.longitude,
                        ) ??
                        20;
                    final maxDistMeters =
                        (radiusKm * 1400).clamp(3000, 100000).toDouble();
                    final maxResults = cekilecekEnFazlaIstasyon(_currentZoom);
                    if (!bolgeYenidenCekilmeli(
                      center,
                      maxDistMeters,
                      lastFetchCenter: _lastFetchCenter,
                      lastFetchRadiusMeters: _lastFetchRadiusMeters,
                    )) {
                      return;
                    }

                    _fetchDebouncer?.cancel();
                    _fetchDebouncer =
                        Timer(const Duration(milliseconds: 450), () {
                      _fetchStationsForRegion(
                        center,
                        maxDistMeters: maxDistMeters,
                        maxResults: maxResults,
                        brandKeys: _selectedBrands,
                      );
                    });
                  },
                );
              },
            ),

            Positioned(
              top: MediaQuery.of(context).padding.top + 10,
              left: 0,
              right: 0,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Padding(
                    padding:
                        const EdgeInsets.symmetric(horizontal: PanoOlcu.kenar),
                    child: Column(
                      children: [
                        HaritaAramaAlani(ac: _showStationSearch),
                        const SizedBox(height: PanoOlcu.bosluk),
                        YakitSecici(
                          secili: prefs.selectedFuel,
                          secildi: _selectFuel,
                        ),
                      ],
                    ),
                  ),
                  MarkaFiltreCubugu(
                    selectedBrands: _selectedBrands,
                    availableBrandKeys: _availableBrandKeys,
                    onClear: _clearBrandFilters,
                    onToggle: _toggleBrandFilter,
                  ),
                  if (_statusMessage != null) ...[
                    const SizedBox(height: 8),
                    _buildStatusBanner(),
                  ],
                  if (_surusModu.acik) ...[
                    const SizedBox(height: 8),
                    _buildDrivingBanner(prefs),
                  ],
                  if (_isFetchingStations) ...[
                    const SizedBox(height: 6),
                    const IstasyonYuklemeCizgisi(),
                  ],
                ],
              ),
            ),

            Positioned(
              right: PanoOlcu.kenar,
              bottom: PanoOlcu.kenar + bottomInset,
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  HaritaDugmesi(
                    ikon: Icons.my_location,
                    ipucu: 'Konumuma git',
                    basildi: _konumumaGit,
                  ),
                  const SizedBox(height: PanoOlcu.bosluk),
                  HaritaDugmesi(
                    ikon: Icons.navigation_outlined,
                    ipucu: _surusModu.acik
                        ? 'Sürüş takibini kapat'
                        : 'Sürüş takibini aç',
                    basildi: _surusModu.acKapat,
                    acik: _surusModu.acik,
                    bekliyor: _surusModu.basliyor,
                  ),
                ],
              ),
            ),

            if (haritaIstasyonlari(
                  _stations,
                  fuelType: prefs.selectedFuel,
                  selectedBrands: _selectedBrands,
                ).isEmpty &&
                !_isLoading)
              _buildEmptyState(prefs),

            if (_isLoading) const Center(child: CircularProgressIndicator()),

            if (_visibleStation case final station?)
              IstasyonPaneliYeri(
                child: IstasyonPaneli(
                  istasyon: station,
                  secilenYakit: prefs.selectedFuel,
                  uzaklikKm: _locationState.biliniyor
                      ? getDistanceKm(
                          _currentLocation.latitude,
                          _currentLocation.longitude,
                          station.latitude,
                          station.longitude)
                      : null,
                  favori: prefs.isFavoriteStation(station.id),
                  favoriDegisti: () => _favoriDegistir(station),
                  yolTarifi: () => _yolTarifi(station),
                  kapat: _paneliKapat,
                ),
              ),
          ],
        ),
      ),
    );
  }
}
