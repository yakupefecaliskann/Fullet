import 'package:google_maps_flutter/google_maps_flutter.dart';

import '../../models/station.dart';
import '../../utils/brand_utils.dart';
import '../../utils/distance_calculator.dart';

/// Seçili yakıtı gösterilebilir fiyatla satan istasyonlar. "En yakın" ve sürüş
/// hedefi bunlardan seçilir: konum istasyonunun o yakıtı satıp satmadığını
/// bilmiyoruz, kullanıcıyı oraya yollamak yanlış olurdu.
List<Station> fiyatliIstasyonlar(List<Station> stations, String fuelType) {
  final result = stations
      .where((station) =>
          station.hasDisplayablePriceFor(fuelType) && station.isVisibleInApp)
      .toList(growable: false);
  return result;
}

/// Haritada ÇİZİLECEK istasyonlar: seçili yakıtı fiyatlı satanlar +
/// yalnızca konum olarak gösterilen istasyonlar (bkz.
/// [Station.isLocationOnly]). Paneli açık [secili] istasyon süzgece takılsa ya
/// da henüz indirilmemiş olsa da çizilir: aramadan seçilen, seçili yakıtı
/// satmayabilir.
List<Station> haritaIstasyonlari(
  List<Station> stations, {
  required String fuelType,
  required Set<String> selectedBrands,
  Station? secili,
}) {
  return [
    ...stations.where((station) {
      if (station.id == secili?.id) return false;
      if (!station.isVisibleInApp) return false;
      if (selectedBrands.isNotEmpty &&
          !selectedBrands.contains(canonicalBrandKey(station.brand))) {
        return false;
      }
      return station.hasDisplayablePriceFor(fuelType) || station.isLocationOnly;
    }),
    if (secili != null && secili.latitude != null && secili.longitude != null)
      secili,
  ];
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
