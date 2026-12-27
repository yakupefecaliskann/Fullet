import 'dart:async';

import 'package:flutter/material.dart';
import 'package:geolocator/geolocator.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';
import 'package:provider/provider.dart';

import '../../models/station.dart';
import '../../providers/user_preferences_provider.dart';
import '../../services/analytics_service.dart';
import '../../services/supabase_service.dart';
import '../../theme/pano.dart';
import '../../utils/app_log.dart';
import '../../utils/brand_utils.dart';
import '../../utils/distance_calculator.dart';
import '../fiyatlar/fiyatlar_denetleyicisi.dart';
import '../fiyatlar/yakit_secici.dart';
import '../kabuk/harita_bagi.dart';
import 'dokunarak_gezinme.dart';
import 'harita_dugmeleri.dart';
import 'harita_durumlari.dart';
import 'harita_filtreleri.dart';
import 'harita_isaretcileri.dart';
import 'harita_istasyonlari.dart';
import 'harita_konum_denetleyicisi.dart';
import 'harita_kumeleme.dart';
import 'istasyon_arama.dart';
import 'istasyon_paneli.dart';
import 'istasyon_paneli_yeri.dart';
import 'surus_modu.dart';
import 'surus_seridi.dart';
import 'yol_tarifi.dart';

/// İstasyonları istenen bölge.
typedef _Bolge = ({LatLng merkez, double yaricapMetre, int enFazla});

/// Harita sekmesi: istasyonlar, yakıt ve marka seçimi, arama, sürüş takibi.
class HaritaEkrani extends StatefulWidget {
  const HaritaEkrani({super.key, this.saat = DateTime.now});

  final DateTime Function() saat;

  @override
  State<HaritaEkrani> createState() => _HaritaEkraniState();
}

class _HaritaEkraniState extends State<HaritaEkrani> {
  GoogleMapController? _mapController;
  List<Station> _stations = [];
  bool _isLoading = true;
  bool _isFetchingStations = false;

  /// Son istek düştü; [_stations] ondan öncekidir.
  bool _istasyonHatasi = false;

  /// Yatayda arama, süzgeç ve sürüş şeridinin durum çubuğunun altında
  /// kapladığı yükseklik, olağan yazıda. En büyük yazıda paneller ekranın
  /// neredeyse tamamını kaplar, noktaya ayrılacak yer kalmaz.
  static const _yatayUstPanel = 188.0;

  /// Bundan eski fiyatlar, ekran yeniden görününce tazelenir.
  static const _tazelik = Duration(minutes: 10);
  DateTime? _sonCekim;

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

  int? _renderedZoomBucket;

  /// En son istenen bölge; henüz istenmediyse boş.
  _Bolge? _bolge;
  bool _gorunur = false;

  /// Ekran okuyucuyla dokunarak geziliyor. Android'in harita görünümü, gizli
  /// sekmede dursa bile bütün ekranlarda dokunarak gezinmeyi yutar; harita
  /// hiç kurulmaz, yerine arama önerilir.
  bool _haritasiz = false;
  late final StreamSubscription<bool> _dokunarakGezinme;
  late final AppLifecycleListener _yasam;
  late final HaritaBagi _bag;
  late final HaritaKonumDenetleyicisi _konum;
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
    _konum = HaritaKonumDenetleyicisi(ilMerkezi: _seciliIlMerkezi)
      ..addListener(_konumDegisti);
    _surusModu = SurusModuDenetleyicisi(
      konumIzniniSagla: _konum.kesinIzniSagla,
      konumDegisti: _surusKonumuGeldi,
      bolgeyiCek: (merkez, {required maxDistMeters, required maxResults}) =>
          _bolgeyiCek((
        merkez: merkez,
        yaricapMetre: maxDistMeters,
        enFazla: maxResults,
      )),
      haritaDenetleyicisi: () => _mapController,
      yakinlastirma: () => _currentZoom,
    )..addListener(_surusDegisti);
    _yasam = AppLifecycleListener(
      onResume: () {
        if (_gorunur) unawaited(_konum.engeliYenidenOku());
      },
      onShow: () {
        _surusModu.surdur();
        _eskidiyseTazele();
      },
      onHide: _surusModu.duraklat,
    );
    _dokunarakGezinme = dokunarakGezinme().listen(_dokunarakGezinmeDegisti);
    _bag = context.read<HaritaBagi>()..geri = _geriTusu;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      unawaited(_loadBrandAvailability());
      unawaited(_konum.konumaGit(bilinenYerde: _ilkIstasyonlariGetir));
    });
  }

  void _dokunarakGezinmeDegisti(bool acik) {
    setState(() => _haritasiz = acik);
    // Harita ancak sonraki karede sökülür. Uygulama arka plandaysa kare
    // çizilmez, ekran okuyucu o arada kapanırsa harita da yerinde kalır.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted || !_haritasiz) return;
      _mapController = null;
      _konum.haritaKalkti();
    });
  }

  /// Konum ve sürüş durumu düğmede, şeritte ve durum mesajında okunuyor.
  void _denetleyiciDegisti() {
    if (mounted) setState(() {});
  }

  void _surusDegisti() {
    _bag.surusAcik.value = _surusModu.acik;
    _denetleyiciDegisti();
  }

  void _konumDegisti() {
    // Engel kalktı: eski "sürüş için konum gerekli" uyarısı kalmasın.
    if (!_konum.durum.engelli && !_surusModu.acik) _surusModu.hatayiSil();
    _denetleyiciDegisti();
  }

  void _surusKonumuGeldi(LatLng location) {
    _konum.surusKonumuGeldi(location);
    _isaretcileriYenile();
  }

  /// İstasyon paneli açıksa geri tuşu onu kapatır.
  bool _geriTusu() {
    if (_visibleStation == null) return false;
    _paneliKapat();
    return true;
  }

  Future<LatLng?> _seciliIlMerkezi() async {
    if (!mounted) return null;
    final il = context.read<FiyatlarDenetleyicisi>().il;
    return il == null ? null : SupabaseService.ilMerkezi(il);
  }

  /// Kamera sonra kesin konuma kayarsa oranın istasyonlarını onCameraIdle
  /// getirir.
  Future<void> _ilkIstasyonlariGetir() async {
    await _bolgeyiCek(_baslangicBolgesi(_konum.kameraMerkezi));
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

  _Bolge _baslangicBolgesi(LatLng merkez) => (
        merkez: merkez,
        yaricapMetre: 20000,
        enFazla: cekilecekEnFazlaIstasyon(_currentZoom),
      );

  /// Bölgenin istasyonlarını seçili markalarla çeker. Okunamazsa eldekiler
  /// kalır, ekran yenilenemediğini söyler.
  Future<void> _bolgeyiCek(_Bolge bolge) async {
    final istek = ++_stationFetchSerial;
    // Bekleyen kaydırma isteği bundan eskidir.
    _fetchDebouncer?.cancel();
    _bolge = bolge;
    if (mounted && !_isLoading) {
      setState(() => _isFetchingStations = true);
    }
    List<Station>? gelen;
    try {
      gelen = await SupabaseService.fetchStations(
        latitude: bolge.merkez.latitude,
        longitude: bolge.merkez.longitude,
        maxDistMeters: bolge.yaricapMetre,
        maxResults: bolge.enFazla,
        brandKeys: _selectedBrands,
      );
    } on Object catch (hata) {
      appLog('İstasyonlar alınamadı: $hata');
    }
    if (!mounted || istek != _stationFetchSerial) return;
    setState(() {
      if (gelen != null) {
        _stations = gelen;
        _sonCekim = widget.saat();
        // Açık panel de yeni fiyatı göstersin.
        _visibleStation = gelen
                .where((istasyon) => istasyon.id == _visibleStation?.id)
                .firstOrNull ??
            _visibleStation;
      }
      _istasyonHatasi = gelen == null;
      _isLoading = false;
      _isFetchingStations = false;
    });
    _isaretcileriYenile();
  }

  /// Aynı bölgeyi yeniden çeker: markalar değişti, istek düştü ya da fiyatlar
  /// eskidi.
  void _yenidenCek() =>
      unawaited(_bolgeyiCek(_bolge ?? _baslangicBolgesi(_konum.yer)));

  /// Uygulama öne gelince ve haritaya dönülünce.
  void _eskidiyseTazele() {
    if (!_gorunur) return;
    final son = _sonCekim;
    // `abs`: telefonun saati geri alınırsa yenileme durmasın.
    final eskidi =
        son != null && widget.saat().difference(son).abs() >= _tazelik;
    if (_istasyonHatasi || eskidi) _yenidenCek();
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
    final secili = _visibleStation;
    final displayStations = haritaIstasyonlari(
      _stations,
      fuelType: selectedFuel,
      selectedBrands: _selectedBrands,
    ).where((istasyon) => istasyon.id != secili?.id).toList(growable: false);
    final markerFutures = <Future<Marker>>[];
    final yogunluk = MediaQuery.devicePixelRatioOf(context);

    if (zoom < 11.0 && displayStations.length > 25) {
      final clusters = istasyonKumeleri(
        stations: displayStations,
        fuelType: selectedFuel,
        zoom: zoom,
        currentLocation: _konum.yer,
      );
      for (final cluster in clusters) {
        // zoom < 11: tüm cluster'lar (tek istasyonlu dahil) cluster marker olarak göster
        markerFutures.add(kumeIsaretcisi(
          cluster: cluster,
          yogunluk: yogunluk,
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
        currentLocation: _konum.yer,
      );
      final useCompactMarkers = zoom < 13;
      for (final station in visibleStations) {
        markerFutures.add(istasyonIsaretcisi(
          station: station,
          selectedFuel: selectedFuel,
          compact: useCompactMarkers,
          yogunluk: yogunluk,
          onTap: () {
            _selectStation(station);
          },
        ));
      }
    }
    // Paneli açık istasyon süzgece, kümeye ya da seyreltmeye takılmadan çizilir:
    // aramadan seçilen, seçili yakıtı satmayabilir.
    if (secili != null && secili.latitude != null && secili.longitude != null) {
      markerFutures.add(istasyonIsaretcisi(
        station: secili,
        selectedFuel: selectedFuel,
        compact: false,
        yogunluk: yogunluk,
        onTap: () => _selectStation(secili),
        secili: true,
      ));
    }

    final markerList = await Future.wait(markerFutures);
    if (!mounted || buildId != _markerBuildSerial) return;
    _renderedZoomBucket = isaretciKovasi(zoom);
    _markersNotifier.value = markerList.toSet();
  }

  @override
  void dispose() {
    unawaited(_dokunarakGezinme.cancel());
    _yasam.dispose();
    _fetchDebouncer?.cancel();
    _markerDebouncer?.cancel();
    _surusModu.dispose();
    _konum.dispose();
    // H2: Diğer tüm kaynaklar burada temizleniyordu, yalnızca bu atlanmıştı.
    _markersNotifier.dispose();
    _mapController?.dispose();
    super.dispose();
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final gorunur = Visibility.of(context);
    final dondu = gorunur && !_gorunur;
    _gorunur = gorunur;
    _surusModu.haritaGorunurlugu(gorunur);
    if (dondu) {
      _eskidiyseTazele();
      unawaited(_konum.engeliYenidenOku());
    }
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

  /// Sürüş hedefi fiyatlı istasyonlardan seçilir: fiyatı bilinmeyen konum
  /// istasyonu "en yakın" diye gösterilmez.
  Widget _buildDrivingBanner(UserPreferencesProvider prefs) {
    final station = enYakinIstasyon(
        fiyatliIstasyonlar(_stations, prefs.selectedFuel), _konum.yer);
    return SurusSeridi(
      targetStation: station,
      distanceKm: getDistanceKm(_konum.yer.latitude, _konum.yer.longitude,
          station?.latitude, station?.longitude),
      yaklasik: _konum.yaklasik,
      istasyonHatasi: _istasyonHatasi,
      selectedFuel: prefs.selectedFuel,
      isFetchingStations: _isFetchingStations,
      onStationTap: (station) => _selectStation(station, animate: true),
      onDirections: _yolTarifi,
      onClose: _surusModu.durdur,
    );
  }

  /// Ekranda hiç istasyon yokken veri hatasını ortadaki kart söyler.
  Widget? _durumSeridi({required bool bosHarita}) {
    final durum = haritaDurumu(
      istasyonHatasi: _istasyonHatasi && !bosHarita,
      surusHatasi: _surusModu.hata,
      konum: _konum.durum,
      kaydirOner: !_haritasiz && !context.buyukYazi,
    );
    if (durum == null) return null;
    return HaritaDurumSeridi(
      metin: durum.metin,
      eylem: durum.eylem,
      basildi: switch (durum.eylem) {
        SeritEylemi.istasyonlariYenile => _yenidenCek,
        SeritEylemi.surusuBaslat ||
        SeritEylemi.surusIzniIste =>
          _surusModu.baslat,
        SeritEylemi.konumuBul || SeritEylemi.konumIzniIste => _konumumaGit,
        // Dönüşte _yasam izni yeniden okur.
        SeritEylemi.uygulamaAyarlari => Geolocator.openAppSettings,
        SeritEylemi.konumAyarlari => Geolocator.openLocationSettings,
      },
    );
  }

  void _konumumaGit() {
    _surusModu.hatayiSil();
    unawaited(_konum.konumumaGit());
  }

  Widget _bosHaritaKarti(UserPreferencesProvider prefs) => BosHaritaKarti(
        istasyonHatasi: _istasyonHatasi,
        istasyonVar: _stations.any((istasyon) =>
            _selectedBrands.isEmpty ||
            _selectedBrands.contains(canonicalBrandKey(istasyon.brand))),
        selectedBrands: _selectedBrands,
        availableBrandKeys: _availableBrandKeys,
        selectedFuel: prefs.selectedFuel,
        yenidenDene: _yenidenCek,
        filtreyiTemizle: _clearBrandFilters,
      );

  void _markalariSec(Set<String> markalar) {
    setState(() {
      _selectedBrands = markalar;
      _visibleStation = null;
    });
    unawaited(
        AnalyticsService.logBrandFilterChanged(brandLabelsForKeys(markalar)));
    _yenidenCek();
  }

  void _clearBrandFilters() {
    if (_selectedBrands.isNotEmpty) _markalariSec({});
  }

  void _toggleBrandFilter(String brandKey) {
    final next = {..._selectedBrands};
    if (next.contains(brandKey)) {
      next.remove(brandKey);
    } else {
      // Verisi olmayan markayı seçmek boş haritaya götürürdü; seçim
      // uygulanmaz, nedeni söylenir. Seçimi kaldırmak her zaman serbest
      // (yukarıdaki dal), yoksa kullanıcı süzgecine kilitlenirdi.
      if (isBrandDataUnavailable(brandKey, _availableBrandKeys)) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              '${brandLabelForKey(brandKey)} fiyatlarını şu an alamıyoruz.',
            ),
          ),
        );
        return;
      }
      next.add(brandKey);
    }
    _markalariSec(next);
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
        location: _konum.durum.biliniyor ? _konum.yer : null,
        yaklasik: _konum.yaklasik,
        selectedFuel: prefs.selectedFuel,
        favoriteStationIds: prefs.favoriteStationIds,
        recentStationIds: prefs.recentStationIds,
        onSearchSubmitted: () =>
            unawaited(AnalyticsService.logSearchPerformed()),
        onStationSelected: (station) {
          // Arama bütün markalara bakar; seçilen, süzgeç yüzünden haritada
          // görünmez kalmasın.
          if (_selectedBrands.isNotEmpty &&
              !_selectedBrands.contains(canonicalBrandKey(station.brand))) {
            _clearBrandFilters();
          }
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
    _konum.kullaniciYonetiyor();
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
    final bosHarita = !_isLoading &&
        _visibleStation == null &&
        !_haritasiz &&
        haritaIstasyonlari(
          _stations,
          fuelType: prefs.selectedFuel,
          selectedBrands: _selectedBrands,
        ).isEmpty;
    // Alta sabitlenen kontroller altlarındaki çubuğun arkasında kalmasın diye
    // bu değer kadar yukarı kayar. AnaKabuk'un içinde değer 0: Scaffold,
    // `bottomNavigationBar` varken gövdeyi çubuğun üstünde bitirir ve gövdenin
    // MediaQuery'sinden alt dolguyu düşürür; sistem çubuğunun payını
    // NavigationBar kendi SafeArea'sıyla alır. Klavye açıkken viewPadding
    // korunur (1.0.x'teki gibi); kabuksuz değer sistem çubuğunun yüksekliği.
    final bottomInset = MediaQuery.of(context).viewPadding.bottom;
    final ortadakiKart = _haritasiz && _visibleStation == null
        ? const HaritaYerineArama()
        : bosHarita
            ? _bosHaritaKarti(prefs)
            : null;
    // Yatayda yükseklik az: arama ile yakıt yan yana durur, şeritler de
    // sağdaki düğmelerin altına girmesin diye kısalır.
    final yatay = MediaQuery.orientationOf(context) == Orientation.landscape;
    final arama = HaritaAramaAlani(ac: _showStationSearch);
    final yakit = YakitSecici(secili: prefs.selectedFuel, secildi: _selectFuel);
    Widget seritYeri(Widget serit) => Padding(
          padding: EdgeInsets.only(
              top: 8, right: yatay ? PanoOlcu.dokunma + PanoOlcu.bosluk : 0),
          child: serit,
        );

    return Scaffold(
      body: Stack(
        children: [
          // ValueListenableBuilder ile sarmalayarak sadece marker değiştiğinde
          // haritayı render etmesini, bütün arayüzü tekrar çizmemesini sağlıyoruz
          if (!_haritasiz)
            ValueListenableBuilder<Set<Marker>>(
              valueListenable: _markersNotifier,
              builder: (context, markers, child) {
                return Listener(
                  onPointerDown: (_) => _konum.kullaniciYonetiyor(),
                  child: GoogleMap(
                    key: const ValueKey('main_google_map'),
                    mapType: MapType.normal,
                    initialCameraPosition: CameraPosition(
                        target: _konum.kameraMerkezi, zoom: _currentZoom),
                    // Başka sekme açıkken GPS çalışmasın.
                    myLocationEnabled:
                        _konum.durum.biliniyor && Visibility.of(context),
                    myLocationButtonEnabled: false,
                    zoomControlsEnabled: false,
                    compassEnabled: false,
                    mapToolbarEnabled: false,
                    buildingsEnabled: false,
                    trafficEnabled: false,
                    markers: markers,
                    // Yatay sürüşte kullanıcının yeri, ekranın ortasındaki
                    // şeridin arkasında değil altında kalan alanda dursun.
                    padding: EdgeInsets.only(
                        top: yatay && _surusModu.acik
                            ? MediaQuery.paddingOf(context).top + _yatayUstPanel
                            : 0),
                    // L2: `setMapStyle` deprecate edildi. Stil artık widget
                    // parametresi; tema değişince (telefon ya da elle) ekran
                    // Theme'e bağlı olduğu için yeniden inşa edilir, stil de değişir.
                    style: PanoTema.haritaStili(context.pano),
                    onMapCreated: (controller) {
                      _mapController = controller;
                      _konum.haritaHazir(controller);
                    },
                    onCameraMove: (position) {
                      final previousBucket = isaretciKovasi(_currentZoom);
                      _currentZoom = position.zoom;
                      _konum.kameraKaydi(position.target);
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
                      // Sürüş takibi kendi geniş bölgesini çeker; görünen dar
                      // alan onun yerine geçerse yoldaki istasyon kaybolur.
                      if (_surusModu.acik) return;

                      final bounds = await _mapController!.getVisibleRegion();
                      if (!mounted || _surusModu.acik) return;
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
                      if (!_istasyonHatasi &&
                          !bolgeYenidenCekilmeli(
                            center,
                            maxDistMeters,
                            lastFetchCenter: _bolge?.merkez,
                            lastFetchRadiusMeters: _bolge?.yaricapMetre,
                          )) {
                        return;
                      }

                      _fetchDebouncer?.cancel();
                      _fetchDebouncer =
                          Timer(const Duration(milliseconds: 450), () {
                        unawaited(_bolgeyiCek((
                          merkez: center,
                          yaricapMetre: maxDistMeters,
                          enFazla: maxResults,
                        )));
                      });
                    },
                  ),
                );
              },
            ),

          Positioned(
            top: MediaQuery.of(context).padding.top + 10,
            left: 0,
            right: 0,
            bottom: ortadakiKart == null ? null : 0,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Padding(
                  padding:
                      const EdgeInsets.symmetric(horizontal: PanoOlcu.kenar),
                  child: yatay
                      ? Row(
                          spacing: PanoOlcu.bosluk,
                          children: [
                            Expanded(child: arama),
                            Expanded(child: yakit),
                          ],
                        )
                      : Column(
                          spacing: PanoOlcu.bosluk,
                          children: [arama, yakit],
                        ),
                ),
                MarkaFiltreCubugu(
                  selectedBrands: _selectedBrands,
                  availableBrandKeys: _availableBrandKeys,
                  onClear: _clearBrandFilters,
                  onToggle: _toggleBrandFilter,
                ),
                if (_durumSeridi(bosHarita: bosHarita) case final serit?)
                  seritYeri(serit),
                if (_surusModu.acik) seritYeri(_buildDrivingBanner(prefs)),
                if (_isFetchingStations) ...[
                  const SizedBox(height: 6),
                  const IstasyonYuklemeCizgisi(),
                ],
                // Kart üst panelin altında kalan yere ortalanır, sığmazsa kayar.
                if (ortadakiKart != null)
                  Expanded(
                    child: Center(
                      child: SingleChildScrollView(
                        padding: const EdgeInsets.symmetric(
                            horizontal: 26, vertical: PanoOlcu.bosluk),
                        child: ortadakiKart,
                      ),
                    ),
                  ),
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
                  ipucu: _konum.araniyor ? 'Konumun aranıyor' : 'Konumuma git',
                  basildi: _konumumaGit,
                  bekliyor: _konum.araniyor,
                ),
                const SizedBox(height: PanoOlcu.bosluk),
                HaritaDugmesi(
                  ikon: Icons.navigation_outlined,
                  ipucu: _surusModu.basliyor
                      ? 'Sürüş takibi açılıyor'
                      : _surusModu.acik
                          ? 'Sürüş takibini kapat'
                          : 'Sürüş takibini aç',
                  basildi: _surusModu.acKapat,
                  acik: _surusModu.acik,
                  bekliyor: _surusModu.basliyor,
                ),
              ],
            ),
          ),

          if (_isLoading)
            const Center(
              child: CircularProgressIndicator(
                  semanticsLabel: 'İstasyonlar yükleniyor'),
            ),

          if (_visibleStation case final station?)
            IstasyonPaneliYeri(
              // Ekran okuyucuda panelin arkası okunmaz: yoksa arama kapanınca
              // odak panele değil, arama alanına döner.
              child: BlockSemantics(
                blocking: _haritasiz,
                child: IstasyonPaneli(
                  istasyon: station,
                  secilenYakit: prefs.selectedFuel,
                  uzaklikKm: _konum.durum.biliniyor
                      ? getDistanceKm(_konum.yer.latitude, _konum.yer.longitude,
                          station.latitude, station.longitude)
                      : null,
                  yaklasik: _konum.yaklasik,
                  favori: prefs.isFavoriteStation(station.id),
                  favoriDegisti: () => _favoriDegistir(station),
                  yolTarifi: () => _yolTarifi(station),
                  kapat: _paneliKapat,
                ),
              ),
            ),
        ],
      ),
    );
  }
}
