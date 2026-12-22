import 'package:google_maps_flutter/google_maps_flutter.dart';

import '../../models/station.dart';
import '../../utils/brand_utils.dart';
import '../../utils/distance_calculator.dart';

// Haritanın iki ayrı istasyon havuzu var: HESAP havuzu ("en ucuz", "en
// mantıklı", "en yakın", sürüş hedefi) yalnızca seçili yakıtı fiyatlı
// satanlardan oluşur; ÇİZİM havuzu buna fiyatı bilinmeyen konum
// istasyonlarını ekler. İkisini karıştırmak kullanıcıyı yakıtı satıp
// satmadığını bilmediğimiz bir istasyona "en yakın" diye yollardı.

/// Seçili yakıtı gösterilebilir fiyatla satan istasyonlar.
///
/// Eskiden buradaki koşul `||` idi. Liste zaten
/// `SupabaseService._parseStations` içinde `isVisibleInApp` süzgecinden
/// geçtiği için sağ taraf HER ZAMAN true dönüyordu → yakıt filtresi hiç
/// çalışmıyor, LPG satmayan istasyonlar haritada "Yok" etiketiyle kalıyordu.
/// `&&` doğru operatör; sağ taraf savunma amaçlı bırakıldı (kaynak listesi
/// ileride süzülmezse diye).
List<Station> fiyatliIstasyonlar(List<Station> stations, String fuelType) {
  final result = stations
      .where((station) =>
          station.hasDisplayablePriceFor(fuelType) && station.isVisibleInApp)
      .toList(growable: false);
  return result;
}

/// Hesap havuzu: [fiyatliIstasyonlar], marka filtresi uygulanmış.
List<Station> hesapIstasyonlari(
  List<Station> stations, {
  required String fuelType,
  required Set<String> selectedBrands,
}) {
  final result = fiyatliIstasyonlar(stations, fuelType).where((station) {
    if (selectedBrands.isNotEmpty &&
        !selectedBrands.contains(canonicalBrandKey(station.brand))) {
      return false;
    }
    return true;
  }).toList(growable: false);
  return result;
}

/// Haritada ÇİZİLECEK istasyonlar: seçili yakıtı fiyatlı satanlar +
/// yalnızca konum olarak gösterilen istasyonlar (bkz.
/// [Station.isLocationOnly]).
///
/// Konum istasyonları yalnızca ÇİZİM içindir: "en ucuz", "en mantıklı",
/// "en yakın" ve sürüş hedefi hesapları [hesapIstasyonlari] ile fiyatlı
/// havuzdan yapılmaya devam eder. Bu istasyonun seçili yakıtı satıp
/// satmadığını bilmiyoruz; kullanıcıyı oraya "en yakın" diye yollamak yanlış
/// olurdu.
List<Station> haritaIstasyonlari(
  List<Station> stations, {
  required String fuelType,
  required Set<String> selectedBrands,
}) {
  return stations.where((station) {
    if (!station.isVisibleInApp) return false;
    if (selectedBrands.isNotEmpty &&
        !selectedBrands.contains(canonicalBrandKey(station.brand))) {
      return false;
    }
    return station.hasDisplayablePriceFor(fuelType) || station.isLocationOnly;
  }).toList(growable: false);
}

/// [currentLocation]'a en yakın istasyon; koordinatı olmayanlar atlanır,
/// liste boşsa `null`.
Station? enYakinIstasyon(List<Station> stations, LatLng currentLocation) {
  Station? nearest;
  double bestDistance = double.infinity;
  for (final station in stations) {
    final distance = getDistanceKm(
      currentLocation.latitude,
      currentLocation.longitude,
      station.latitude,
      station.longitude,
    );
    if (distance == null || distance >= bestDistance) continue;
    bestDistance = distance;
    nearest = station;
  }
  return nearest;
}
