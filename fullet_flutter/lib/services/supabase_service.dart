import 'dart:async';

import 'package:google_maps_flutter/google_maps_flutter.dart';
import 'package:supabase/supabase.dart' show PostgrestException;

import '../models/station.dart';
import '../utils/app_log.dart';
import '../utils/brand_utils.dart';
import '../utils/distance_calculator.dart';
import 'supabase_istemcisi.dart';

/// İstasyonlar ve markalar, doğrudan Supabase'den.
class SupabaseService {
  static List<Station>? _allStationsCache;
  static DateTime? _allStationsCacheTime;
  static Future<List<Station>>? _allStationsInFlight;
  static const _allStationsCacheDuration = Duration(minutes: 5);

  /// Bir isteğin en uzun beklemesi; aşılırsa [TimeoutException].
  static const _zamanAsimi = Duration(seconds: 10);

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
    fiyatlar (yakit_tipi, fiyat, price_status, fiyat_kapsami, son_dogrulama)
  ''';

  /// Noktanın çevresindeki istasyonlar, yakından uzağa; [brandKeys] boş
  /// değilse yalnızca o markalar. Okunamazsa hata atar: boş liste "burada
  /// istasyon yok" demek olurdu.
  static Future<List<Station>> fetchStations({
    required double latitude,
    required double longitude,
    double maxDistMeters = 20000,
    int maxResults = 250,
    Set<String> brandKeys = const {},
  }) {
    Future<List<Station>> iste() async {
      final istemci = await SupabaseIstemcisi.al();
      return _parseStations(
          await istemci.rpc<List<dynamic>>('get_nearby_stations', params: {
        'lat': latitude,
        'lng': longitude,
        'max_dist_meters': maxDistMeters.toInt(),
        'max_results': maxResults,
        if (brandKeys.isNotEmpty) 'brand_filter': brandLabelsForKeys(brandKeys),
      }).select(_stationSelect));
    }

    // Mobil ağda kopan bağlantı için bir kez daha denenir; süre toplamdır.
    // Sunucunun yanıtladığı hata yinelenmez, zorlanan sunucuyu iki kat yorardı.
    return iste().onError<Exception>((hata, _) {
      appLog('İstasyonlar alınamadı, yeniden deneniyor: $hata');
      return iste();
    }, test: (hata) => hata is! PostgrestException).timeout(_zamanAsimi);
  }

  /// Bütün etkin istasyonlar; aramanın listesi. İndirilemezse hata atar.
  static Future<List<Station>> fetchAllActiveStations() async {
    final now = DateTime.now();
    if ((_allStationsCache, _allStationsCacheTime)
        case (final cache?, final cacheTime?)
        when now.difference(cacheTime).abs() < _allStationsCacheDuration) {
      return cache;
    }
    return _allStationsInFlight ??= _fetchAllStationsFromPages(now)
        .whenComplete(() => _allStationsInFlight = null);
  }

  static Future<List<Station>> _fetchAllStationsFromPages(DateTime now) async {
    final istemci = await SupabaseIstemcisi.al();
    final rows = <dynamic>[];
    var start = 0;
    const pageSize = 1000;

    while (true) {
      final page = await istemci
          .from('istasyonlar')
          .select(_stationSelect)
          // Sırasız sayfalarda satır atlanabilir ya da yinelenebilir.
          .order('id', ascending: true)
          .range(start, start + pageSize - 1)
          .timeout(_zamanAsimi);
      rows.addAll(page);
      if (page.length < pageSize) break;
      start += pageSize;
    }

    final stations = _parseStations(rows);
    _allStationsCache = stations;
    _allStationsCacheTime = now;
    return stations;
  }

  static List<Station> _parseStations(List<dynamic> rows) => rows
      .whereType<Map<String, dynamic>>()
      .map(Station.fromJson)
      .where((station) => station.hasLocation && station.isVisibleInApp)
      .toList(growable: false);

  /// İlin istasyonlarının ortası: konum bilinmezken harita burada açılır.
  /// İstasyonlar bunu beklediği için süresi kısadır; bulunamazsa `null`.
  static Future<LatLng?> ilMerkezi(String il) async {
    try {
      final satirlar = await (await SupabaseIstemcisi.al())
          .from('istasyonlar')
          .select('enlem, boylam')
          .eq('il', il)
          .limit(500)
          .timeout(const Duration(seconds: 4));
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
      final response = await (await SupabaseIstemcisi.al())
          .from('marka_kullanilabilirlik')
          .select('marka, istasyon_sayisi')
          .timeout(_zamanAsimi);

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
