import 'fuel_price.dart';
import '../utils/price_formatter.dart';
import '../utils/text_normalize.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

/// L1: Bu sınıf eskiden `google_maps_cluster_manager_2` paketinin `ClusterItem`
/// mixin'ini kullanıyordu. Paketin `ClusterManager` sınıfı kod tabanında hiç
/// kullanılmıyor — kümeleme elle yazılmış (`istasyonKumeleri`). Mixin yalnızca
/// aşağıdaki `location` getter'ı için duruyordu; getter zaten burada tanımlı
/// olduğu için mixin ve paket kaldırıldı.
class Station {
  final String id;
  final String brand;
  final String name;
  final String city;
  final String district;
  final double? latitude;
  final double? longitude;
  final String dataSource;
  final bool isActive;
  final String visibilityStatus;
  final DateTime? dataUpdatedAt;
  final List<FuelPrice> prices;

  Station({
    required this.id,
    required this.brand,
    required this.name,
    required this.city,
    required this.district,
    required this.latitude,
    required this.longitude,
    required this.dataSource,
    required this.isActive,
    required this.visibilityStatus,
    required this.dataUpdatedAt,
    required this.prices,
  });

  factory Station.fromJson(Map<String, dynamic> json) {
    final rawPrices = json['fiyatlar'];

    final isActive = json['aktif'] == null || json['aktif'] == true;
    final visibilityStatus =
        json['visibility_status']?.toString().toLowerCase().trim() ??
            (isActive ? 'visible' : 'hidden');

    return Station(
      id: json['id']?.toString() ?? '',
      brand: json['marka']?.toString() ?? '',
      name: json['isim']?.toString() ?? '',
      city: json['il']?.toString() ?? '',
      district: json['ilce']?.toString() ?? '',
      latitude: double.tryParse(json['enlem']?.toString() ?? ''),
      longitude: double.tryParse(json['boylam']?.toString() ?? ''),
      dataSource: json['veri_kaynagi']?.toString() ?? '',
      isActive: isActive,
      visibilityStatus: visibilityStatus,
      dataUpdatedAt:
          DateTime.tryParse(json['guncellenme_tarihi']?.toString() ?? ''),
      prices: rawPrices is List
          ? rawPrices
              .whereType<Map<String, dynamic>>()
              .map((item) {
                try {
                  return FuelPrice.fromJson(item);
                } catch (_) {
                  return null;
                }
              })
              .whereType<FuelPrice>()
              .toList()
          : const [],
    );
  }

  bool get hasLocation => latitude != null && longitude != null;

  LatLng get location => LatLng(latitude ?? 0, longitude ?? 0);

  /// M2: Arama her tuş vuruşunda ~6.000 istasyonun 4 alanını birleştirip
  /// `normalizeTurkish()` çağırıyordu; o fonksiyon 7 ardışık `replaceAll`
  /// yapıyor → tuş başına kabaca 42.000 string işlemi, UI thread'inde. Üstelik
  /// sıralama karşılaştırıcısı aynı stringleri O(n log n) kez yeniden normalize
  /// ediyordu. Değerler istasyon başına bir kez hesaplanıp saklanıyor
  /// (`Station` nesneleri değişmez, alanlar `final`).
  String? _searchHaystack;
  String get searchHaystack => _searchHaystack ??=
      normalizeTurkish('$brand $displayName $city $district');

  String? _normalizedDisplayName;
  String get normalizedDisplayName =>
      _normalizedDisplayName ??= normalizeTurkish(displayName);

  String? _normalizedBrand;
  String get normalizedBrand => _normalizedBrand ??= normalizeTurkish(brand);

  bool get isLowPriority => visibilityStatus == 'low_priority';

  /// Hiçbir yakıtta gösterilebilir fiyatı olmayan ama sunucunun GÖRÜNÜR
  /// bıraktığı istasyon: "yalnızca konum" (10 Kasım 2026 kararı, §G-K4).
  ///
  /// Sunucu (`fullet-resolve-station-visibility`) fiyatı olmayan istasyonu
  /// gizler; tek bilinçli istisna resmi fiyat kaynağı olmayan markalardır
  /// (bugün Shell). Yani istemciye fiyatsız ama görünür gelen bir istasyon
  /// tanım gereği konum amaçlıdır. Marka adı burada KASTEN sabit kodlanmıyor:
  /// kaynak geri gelince istasyon kendiliğinden fiyatlı istasyona döner.
  ///
  /// 24 Kasım 2026 denetimi: 1.0.5 bu istasyonları haritadan tamamen
  /// süzüyordu — 1317 Shell istasyonu yalnızca aramada görünüyordu.
  bool get isLocationOnly =>
      isVisibleInApp && !prices.any((price) => price.isDisplayable);

  bool get isVisibleInApp =>
      visibilityStatus == 'visible' || visibilityStatus == 'low_priority';

  String get displayName {
    if (name.isEmpty || name == brand) {
      return district.isEmpty ? brand : '$brand - $district';
    }
    return name;
  }

  FuelPrice? priceFor(String selectedFuel) {
    for (final price in prices) {
      if (fuelMatches(price.fuelType, selectedFuel)) {
        return price;
      }
    }
    return null;
  }

  FuelPrice? displayPriceFor(String selectedFuel) {
    final price = priceFor(selectedFuel);
    if (price == null || !price.isDisplayable) return null;
    return price;
  }

  /// Haritanın gösterdiği fiyat: taze ve bayat, `unknown` hariç. Bayatlık
  /// fiyatı gizleyerek değil işaretçi rengi ve panel metniyle anlatılır.
  double? priceValueFor(String selectedFuel) =>
      displayPriceFor(selectedFuel)?.price;

  String priceStatusFor(String selectedFuel) =>
      priceFor(selectedFuel)?.priceStatus ?? 'unknown';

  bool hasDisplayablePriceFor(String selectedFuel) =>
      displayPriceFor(selectedFuel) != null;

}
