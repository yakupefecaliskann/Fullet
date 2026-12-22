import 'package:google_maps_flutter/google_maps_flutter.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

import '../models/station.dart';
import '../utils/app_log.dart';
import '../utils/brand_utils.dart';
import '../utils/distance_calculator.dart';

class SupabaseService {
  static final SupabaseClient client = Supabase.instance.client;
  static List<Station>? _allStationsCache;
  static DateTime? _allStationsCacheTime;
  static Future<List<Station>>? _allStationsInFlight;
  static String? lastStationFetchError;
  static String? lastAllStationsFetchError;
  static const _allStationsCacheDuration = Duration(minutes: 5);

  static const _stationSelect = '''
    id,
    marka,
    isim,
    il,
    ilce,
    enlem,
    boylam,
    aktif,
    visibility_status,
    veri_kaynagi,
    guncellenme_tarihi,
    fiyatlar (yakit_tipi, fiyat, price_status, fiyat_kapsami, son_guncelleme)
  ''';

  static Future<List<Station>> fetchStations({
    required double latitude,
    required double longitude,
    double maxDistMeters = 20000,
    int maxResults = 250,
    Set<String> brandKeys = const {},
  }) async {
    if (brandKeys.isNotEmpty) {
      return _fetchStationsByBrandsForRegion(
        latitude: latitude,
        longitude: longitude,
        maxDistMeters: maxDistMeters,
        maxResults: maxResults,
        brandKeys: brandKeys,
      );
    }

    try {
      final response = await client.rpc('get_nearby_stations', params: {
        'lat': latitude,
        'lng': longitude,
        'max_dist_meters': maxDistMeters.toInt(),
        'max_results': maxResults,
      }).select(_stationSelect);

      lastStationFetchError = null;
      return _parseStations(response);
    } catch (e) {
      appLog('Supabase station fetch with max_results failed: $e');
      return _fetchStationsLegacy(
        latitude: latitude,
        longitude: longitude,
        maxDistMeters: maxDistMeters,
        maxResults: maxResults,
      );
    }
  }

  static Future<List<Station>> _fetchStationsLegacy({
    required double latitude,
    required double longitude,
    required double maxDistMeters,
    required int maxResults,
  }) async {
    try {
      final response = await client.rpc('get_nearby_stations', params: {
        'lat': latitude,
        'lng': longitude,
        'max_dist_meters': maxDistMeters.toInt(),
      }).select(_stationSelect);

      final stations = _parseStations(response);
      if (stations.length >= 50 && maxResults > stations.length) {
        return _fetchStationsFromTableFallback(
          latitude: latitude,
          longitude: longitude,
          maxDistMeters: maxDistMeters,
          maxResults: maxResults,
        );
      }
      lastStationFetchError = null;
      return stations;
    } catch (e) {
      appLog('Supabase station fetch failed: $e');
      lastStationFetchError = 'İstasyon verisi alınamadı.';
      return [];
    }
  }

  static Future<List<Station>> _fetchStationsFromTableFallback({
    required double latitude,
    required double longitude,
    required double maxDistMeters,
    required int maxResults,
  }) async {
    try {
      final allStations = await _fetchAllStationsCached();
      final maxKm = maxDistMeters / 1000;
      final withDistance = allStations
          .map((station) {
            final distance = getDistanceKm(
              latitude,
              longitude,
              station.latitude,
              station.longitude,
            );
            return _StationDistance(station, distance);
          })
          .where((item) => item.distanceKm != null && item.distanceKm! <= maxKm)
          .toList()
        ..sort((a, b) => a.distanceKm!.compareTo(b.distanceKm!));

      // M3: Bu başarı yolu eskiden `lastStationFetchError`'a dokunmuyordu. Bir
      // istek hata verip sonraki istek bu fallback ile BAŞARILI olduğunda,
      // harita dolu istasyonlarla çalışırken ekranda "Veri alınamadı" +
      // "Tekrar dene" banner'ı asılı kalıyordu.
      lastStationFetchError = null;
      return withDistance
          .take(maxResults)
          .map((item) => item.station)
          .toList(growable: false);
    } catch (e) {
      appLog('Station table fallback failed: $e');
      lastStationFetchError = 'İstasyon verisi alınamadı.';
      return [];
    }
  }

  /// Coğrafi (ST_DWithin) ve marka filtresini tek RPC çağrısında birleştirir
  /// (get_nearby_stations'a Aşama 3'te eklenen brand_filter parametresi).
  /// Eskiden burada her zaman tüm ülkeyi 1000'lik sayfalarla tarayıp
  /// istemci tarafında mesafeye göre kırpıyorduk — artık bu yalnızca RPC
  /// hata verirse devreye giren bir fallback (_fetchStationsByBrandsWholeCountry).
  static Future<List<Station>> _fetchStationsByBrandsForRegion({
    required double latitude,
    required double longitude,
    required double maxDistMeters,
    required int maxResults,
    required Set<String> brandKeys,
  }) async {
    final brandLabels = brandLabelsForKeys(brandKeys);
    if (brandLabels.isEmpty) return const [];

    try {
      final response = await client.rpc('get_nearby_stations', params: {
        'lat': latitude,
        'lng': longitude,
        'max_dist_meters': maxDistMeters.toInt(),
        'max_results': maxResults,
        'brand_filter': brandLabels,
      }).select(_stationSelect);

      final rows = List<dynamic>.from(response);

      // Bug B fix (korunuyor): brand_filter 0 satır dönerse (marka DB'de
      // farklı yazılmış olabilir) canonicalBrandKey ile normalize eden
      // cache fallback'ine düş.
      if (rows.isEmpty) {
        appLog(
          '[Brand] RPC brand_filter returned 0 rows for brands=$brandKeys — '
          'falling back to cache with canonicalBrandKey matching',
        );
        return _fetchStationsByBrandsFromCache(
          latitude: latitude,
          longitude: longitude,
          maxDistMeters: maxDistMeters,
          maxResults: maxResults,
          brandKeys: brandKeys,
        );
      }

      lastStationFetchError = null;
      return _parseStations(rows);
    } catch (e) {
      appLog(
        '[Brand] Combined geo+brand RPC failed: $e — falling back to '
        'whole-country scan',
      );
      return _fetchStationsByBrandsWholeCountry(
        latitude: latitude,
        longitude: longitude,
        maxDistMeters: maxDistMeters,
        maxResults: maxResults,
        brandKeys: brandKeys,
        brandLabels: brandLabels,
      );
    }
  }

  /// Yalnızca RPC hata verirse kullanılan hata fallback'i — eski davranış
  /// (tüm ülkeyi 1000'lik sayfalarla tarar, istemci tarafında kırpar).
  static Future<List<Station>> _fetchStationsByBrandsWholeCountry({
    required double latitude,
    required double longitude,
    required double maxDistMeters,
    required int maxResults,
    required Set<String> brandKeys,
    required List<String> brandLabels,
  }) async {
    try {
      final rows = <dynamic>[];
      var start = 0;
      const pageSize = 1000;

      while (true) {
        final page = await client
            .from('istasyonlar')
            .select(_stationSelect)
            .inFilter('marka', brandLabels)
            .range(start, start + pageSize - 1);
        final pageRows = List<dynamic>.from(page);
        rows.addAll(pageRows);
        if (pageRows.length < pageSize) break;
        start += pageSize;
      }

      if (rows.isEmpty) {
        return _fetchStationsByBrandsFromCache(
          latitude: latitude,
          longitude: longitude,
          maxDistMeters: maxDistMeters,
          maxResults: maxResults,
          brandKeys: brandKeys,
        );
      }

      lastStationFetchError = null;
      return _stationsNear(
        _parseStations(rows),
        latitude: latitude,
        longitude: longitude,
        maxDistMeters: maxDistMeters,
        maxResults: maxResults,
      );
    } catch (e) {
      appLog('Whole-country brand station fetch failed: $e');
      return _fetchStationsByBrandsFromCache(
        latitude: latitude,
        longitude: longitude,
        maxDistMeters: maxDistMeters,
        maxResults: maxResults,
        brandKeys: brandKeys,
      );
    }
  }

  static Future<List<Station>> _fetchStationsByBrandsFromCache({
    required double latitude,
    required double longitude,
    required double maxDistMeters,
    required int maxResults,
    required Set<String> brandKeys,
  }) async {
    try {
      final allStations = await _fetchAllStationsCached();
      final selectedKeys = brandKeys.toSet();
      final matching = allStations
          .where((station) => selectedKeys.contains(
                canonicalBrandKey(station.brand),
              ))
          .toList(growable: false);
      lastStationFetchError = null;
      return _stationsNear(
        matching,
        latitude: latitude,
        longitude: longitude,
        maxDistMeters: maxDistMeters,
        maxResults: maxResults,
      );
    } catch (e) {
      appLog('Brand station cache fallback failed: $e');
      lastStationFetchError = 'İstasyon verisi alınamadı.';
      return const [];
    }
  }

  static List<Station> _stationsNear(
    List<Station> stations, {
    required double latitude,
    required double longitude,
    required double maxDistMeters,
    required int maxResults,
  }) {
    final maxKm = maxDistMeters / 1000;
    final withDistance = stations
        .map((station) {
          final distance = getDistanceKm(
            latitude,
            longitude,
            station.latitude,
            station.longitude,
          );
          return _StationDistance(station, distance);
        })
        .where((item) => item.distanceKm != null && item.distanceKm! <= maxKm)
        .toList()
      ..sort((a, b) => a.distanceKm!.compareTo(b.distanceKm!));

    final result = withDistance
        .take(maxResults)
        .map((item) => item.station)
        .toList(growable: false);
    return result;
  }

  static Future<List<Station>> _fetchAllStationsCached() async {
    final now = DateTime.now();
    final cacheTime = _allStationsCacheTime;
    final cache = _allStationsCache;
    if (cache != null &&
        cacheTime != null &&
        now.difference(cacheTime) < _allStationsCacheDuration) {
      return cache;
    }

    final inFlight = _allStationsInFlight;
    if (inFlight != null) return inFlight;

    final fetchFuture = _fetchAllStationsFromPages(now);
    _allStationsInFlight = fetchFuture;
    try {
      return await fetchFuture;
    } finally {
      _allStationsInFlight = null;
    }
  }

  static Future<List<Station>> _fetchAllStationsFromPages(DateTime now) async {
    final rows = <dynamic>[];
    var start = 0;
    const pageSize = 1000;

    while (true) {
      final page = await client
          .from('istasyonlar')
          .select(_stationSelect)
          .range(start, start + pageSize - 1);
      final pageRows = List<dynamic>.from(page);
      rows.addAll(pageRows);
      if (pageRows.length < pageSize) break;
      start += pageSize;
    }

    final stations = _parseStations(rows);
    _allStationsCache = stations;
    _allStationsCacheTime = now;
    lastAllStationsFetchError = null;
    return stations;
  }

  static Future<List<Station>> fetchAllActiveStations() {
    return _fetchAllStationsCached();
  }

  static Future<List<Station>> fetchAllActiveStationsSafe() async {
    try {
      return await _fetchAllStationsCached();
    } catch (e) {
      appLog('All active stations fetch failed: $e');
      lastAllStationsFetchError = 'İstasyon araması şu an yüklenemedi.';
      return const [];
    }
  }

  static List<Station> _parseStations(dynamic response) {
    final rows = List<dynamic>.from(response);
    final parsed = rows
        .whereType<Map<String, dynamic>>()
        .map(Station.fromJson)
        .where((station) => station.hasLocation && station.isVisibleInApp)
        .toList(growable: false);
    return parsed;
  }

  /// İlin istasyonlarının ortası: konum bilinmezken harita burada açılır.
  static Future<LatLng?> ilMerkezi(String il) async {
    try {
      final satirlar = await client
          .from('istasyonlar')
          .select('enlem, boylam')
          .eq('il', il)
          .limit(500);
      return ortaNokta([
        for (final satir in satirlar)
          if ((satir['enlem'], satir['boylam'])
              case (final num enlem, final num boylam))
            LatLng(enlem.toDouble(), boylam.toDouble()),
      ]);
    } catch (e) {
      appLog('İl merkezi alınamadı: $e');
      return null;
    }
  }

  /// Hangi markaların ŞU AN ülke genelinde haritada gösterilecek verisi var.
  ///
  /// Neden sunucudan: istasyonlar yalnızca harita görüş alanı için çekiliyor
  /// (`get_nearby_stations`, yarıçap sorgusu), dolayısıyla istemci "bu BÖLGEDE
  /// marka yok" ile "bu markanın HİÇBİR YERDE verisi yok" ayrımını kendi
  /// verisinden yapamaz. `marka_kullanilabilirlik` view'i bu ayrımı tek
  /// istekte veriyor (6-7 satır) ve RLS'i `security_invoker` ile aynen
  /// uyguluyor — yani burada sayılanlar tam olarak kullanıcının görebildikleri.
  ///
  /// `null` = **BİLİNMİYOR**, "hiçbir marka kullanılabilir değil" DEĞİL.
  /// Çağıran bunu hiçbir çipi kısıtlamayarak okumalı (bkz.
  /// `isBrandDataUnavailable`). Oturum başına bir kez çağrılması yeterli.
  static Future<Set<String>?> fetchBrandAvailability() async {
    try {
      final response = await client
          .from('marka_kullanilabilirlik')
          .select('marka, istasyon_sayisi');

      final keys = <String>{};
      for (final row
          in List<dynamic>.from(response).whereType<Map<String, dynamic>>()) {
        final brand = row['marka']?.toString();
        if (brand == null || brand.trim().isEmpty) continue;
        final raw = row['istasyon_sayisi'];
        final count =
            raw is int ? raw : int.tryParse(raw?.toString() ?? '') ?? 0;
        if (count > 0) keys.add(canonicalBrandKey(brand));
      }

      // Hiç satır dönmemesi "tüm markalar karanlık" demek olabileceği gibi
      // view'in kendisinin bozulduğu (şema değişikliği, grant kaybı) anlamına
      // da gelir. İkisini ayırt edemediğimiz için BİLİNMİYOR'a düşüyoruz:
      // tek bir bozuk sorgu yüzünden her çipi "veri yok" diye etiketlemek,
      // uygulamayı tamamen kullanılamaz gösterirdi.
      if (keys.isEmpty) return null;
      return keys;
    } catch (e) {
      appLog('Brand availability fetch failed: $e');
      return null;
    }
  }
}

class _StationDistance {
  final Station station;
  final double? distanceKm;

  const _StationDistance(this.station, this.distanceKm);
}
