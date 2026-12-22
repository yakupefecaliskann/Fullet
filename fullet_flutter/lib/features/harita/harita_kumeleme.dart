import 'package:google_maps_flutter/google_maps_flutter.dart';

import '../../models/map_focus_mode.dart';
import '../../models/station.dart';
import '../../utils/distance_calculator.dart';

// Haritada aynı anda yüzlerce istasyon olabiliyor; hepsini çizmek hem
// okunmaz hem de işaretçi ikonu üretmek pahalı. Bu dosyadaki saf hesaplar
// yakınlaştırma düzeyine göre haritayı ızgara hücrelerine bölüp her hücreden
// en önemli istasyonu seçer (seyreltme) ya da hücreyi tek bir küme olarak
// gösterir (kümeleme). Ekranın durumuna bağlı değiller; ihtiyaç duydukları
// konum ve odak kipi parametreyle gelir.

/// Bir yakınlaştırma düzeyinde ızgara hücresinin boyu (derece) ve haritada en
/// fazla kaç işaretçi gösterileceği.
class SeyreltmeAyari {
  final double cellDegrees;
  final int maxMarkers;

  const SeyreltmeAyari({
    required this.cellDegrees,
    required this.maxMarkers,
  });
}

class _IstasyonAdayi {
  final Station station;
  final double score;

  const _IstasyonAdayi({
    required this.station,
    required this.score,
  });
}

/// Aynı ızgara hücresine düşen istasyonlar; haritada sayılı tek bir işaretçi
/// olarak çizilir ve dokununca o bölgeye yakınlaşılır.
class IstasyonKumesi {
  final String id;
  final LatLng center;
  final List<Station> stations;

  const IstasyonKumesi({
    required this.id,
    required this.center,
    required this.stations,
  });

  factory IstasyonKumesi.fromStations(String id, List<Station> stations) {
    var latTotal = 0.0;
    var lngTotal = 0.0;
    var count = 0;
    for (final station in stations) {
      final latitude = station.latitude;
      final longitude = station.longitude;
      if (latitude == null || longitude == null) continue;
      latTotal += latitude;
      lngTotal += longitude;
      count += 1;
    }

    return IstasyonKumesi(
      id: id,
      center: LatLng(latTotal / count, lngTotal / count),
      stations: stations,
    );
  }

  double? minPriceFor(String fuelType) {
    double? best;
    for (final station in stations) {
      // S2-2: işaretçinin gösterdiği fiyatın aynısı (`priceValueFor`). Küme
      // rozeti yalnızca sayı gösterir; en düşük fiyat yalnızca kümelerin
      // sıralamasında (_kumeOnceligi) kullanılır.
      final price = station.priceValueFor(fuelType);
      if (price == null) continue;
      if (best == null || price < best) best = price;
    }
    return best;
  }
}

/// Bu yakınlaştırmada gösterilecek istasyonlar: her ızgara hücresinden en
/// düşük öncelik puanlı olanı, puana göre sıralı ve [SeyreltmeAyari.maxMarkers]
/// ile sınırlı. Yakından bakınca (13,2 ve üstü) ya da az istasyon varken
/// seyreltme yapılmaz.
List<Station> seyreltilmisIstasyonlar({
  required List<Station> stations,
  required String fuelType,
  required double zoom,
  required Set<String> favoriteStationIds,
  required Set<String> selectedBrands,
  required LatLng currentLocation,
  required MapFocusMode focusMode,
}) {
  if (zoom >= 13.2 || stations.length <= 8) {
    return stations;
  }

  // Marka filtresi aktifken ve az istasyon varsa declutter bypass et.
  // Kullanıcı belirli bir markayı seçtiyse o markanın tüm istasyonlarını görmek ister.
  if (selectedBrands.isNotEmpty && stations.length <= 50) {
    return stations;
  }

  final config = seyreltmeAyari(zoom);
  final byCell = <String, _IstasyonAdayi>{};

  for (final station in stations) {
    final latitude = station.latitude;
    final longitude = station.longitude;
    if (latitude == null || longitude == null) continue;

    final latCell = (latitude / config.cellDegrees).floor();
    final lngCell = (longitude / config.cellDegrees).floor();
    final key = '$latCell:$lngCell';
    // S2-2: declutter önceliği de haritanın gösterdiği havuzu kullanır.
    final price = station.priceValueFor(fuelType);
    final distanceKm = getDistanceKm(
          currentLocation.latitude,
          currentLocation.longitude,
          latitude,
          longitude,
        ) ??
        999;
    var score = isaretciOnceligi(price, distanceKm, focusMode: focusMode);
    if (favoriteStationIds.contains(station.id)) {
      score -= 12;
    }
    final candidate = _IstasyonAdayi(station: station, score: score);
    final existing = byCell[key];
    if (existing == null || candidate.score < existing.score) {
      byCell[key] = candidate;
    }
  }

  final candidates = byCell.values.toList()
    ..sort((a, b) => a.score.compareTo(b.score));
  return candidates
      .take(config.maxMarkers)
      .map((candidate) => candidate.station)
      .toList();
}

/// Uzaktan bakarken istasyonları ızgara hücrelerine göre kümeler; kümeler
/// öncelik puanına göre sıralı ve [SeyreltmeAyari.maxMarkers] ile sınırlı.
List<IstasyonKumesi> istasyonKumeleri({
  required List<Station> stations,
  required String fuelType,
  required double zoom,
  required LatLng currentLocation,
  required MapFocusMode focusMode,
}) {
  final config = seyreltmeAyari(zoom);
  final byCell = <String, List<Station>>{};

  for (final station in stations) {
    final latitude = station.latitude;
    final longitude = station.longitude;
    if (latitude == null || longitude == null) continue;

    final latCell = (latitude / config.cellDegrees).floor();
    final lngCell = (longitude / config.cellDegrees).floor();
    byCell.putIfAbsent('$latCell:$lngCell', () => []).add(station);
  }

  final clusters = byCell.entries
      .map((entry) => IstasyonKumesi.fromStations(entry.key, entry.value))
      .toList()
    ..sort((a, b) => _kumeOnceligi(a, fuelType,
            currentLocation: currentLocation, focusMode: focusMode)
        .compareTo(_kumeOnceligi(b, fuelType,
            currentLocation: currentLocation, focusMode: focusMode)));

  return clusters.take(config.maxMarkers).toList(growable: false);
}

/// Yakınlaştıkça hücre küçülür ve daha çok işaretçiye yer açılır.
SeyreltmeAyari seyreltmeAyari(double zoom) {
  if (zoom < 7.8) {
    return const SeyreltmeAyari(cellDegrees: 0.55, maxMarkers: 8);
  }
  if (zoom < 8.5) {
    return const SeyreltmeAyari(cellDegrees: 0.38, maxMarkers: 12);
  }
  if (zoom < 9.5) {
    return const SeyreltmeAyari(cellDegrees: 0.24, maxMarkers: 20);
  }
  if (zoom < 10.5) {
    return const SeyreltmeAyari(cellDegrees: 0.14, maxMarkers: 35);
  }
  if (zoom < 11.5) {
    return const SeyreltmeAyari(cellDegrees: 0.075, maxMarkers: 65);
  }
  return const SeyreltmeAyari(cellDegrees: 0.04, maxMarkers: 110);
}

/// Yakınlaştırmanın işaretçi kovası. Kamera hareket ederken işaretçiler her
/// karede değil, yalnızca kova değişince yeniden çizilir.
int isaretciKovasi(double zoom) {
  if (zoom >= 13.2) return 7;
  if (zoom >= 12.2) return 6;
  if (zoom >= 11.5) return 5;
  if (zoom >= 10.5) return 4;
  if (zoom >= 9.5) return 3;
  if (zoom >= 8.5) return 2;
  if (zoom >= 7.8) return 1;
  return 0;
}

/// Bir bölge isteğinde sunucudan en fazla kaç istasyon çekileceği.
int cekilecekEnFazlaIstasyon(double zoom) {
  if (zoom < 8.5) return 120;
  if (zoom < 10.5) return 180;
  if (zoom < 12.2) return 240;
  if (zoom < 13.5) return 260;
  return 180;
}

/// Kamera durunca bölge yeniden çekilmeli mi: hiç çekilmediyse, merkez yeni
/// yarıçapın %35'inden fazla kaydıysa ya da yarıçap %35'ten fazla değiştiyse.
/// Küçük kaydırmalarda sunucuya gidilmez.
bool bolgeYenidenCekilmeli(
  LatLng center,
  double radiusMeters, {
  required LatLng? lastFetchCenter,
  required double? lastFetchRadiusMeters,
}) {
  final previousCenter = lastFetchCenter;
  final previousRadius = lastFetchRadiusMeters;
  if (previousCenter == null || previousRadius == null) return true;

  final movedKm = getDistanceKm(
    previousCenter.latitude,
    previousCenter.longitude,
    center.latitude,
    center.longitude,
  );
  if (movedKm == null) return true;

  final movedMeters = movedKm * 1000;
  final radiusBase = previousRadius <= 1 ? 1.0 : previousRadius;
  final radiusDelta = (radiusMeters - previousRadius).abs() / radiusBase;
  return movedMeters > radiusMeters * 0.35 || radiusDelta > 0.35;
}

/// İşaretçinin öncelik puanı; DÜŞÜK puan önce gelir. "En yakın" kipinde
/// yalnızca uzaklık, "en ucuz" kipinde yalnızca fiyat sayılır; akıllı kipte
/// fiyata km başına 0,03 eklenir. Fiyatı olmayan istasyon (konum istasyonu)
/// fiyat sayılan kiplerde fiyatlıların hep arkasında kalır.
double isaretciOnceligi(
  double? price,
  double distanceKm, {
  required MapFocusMode focusMode,
}) {
  if (focusMode == MapFocusMode.nearest) return distanceKm;
  if (price == null) return 10000 + distanceKm;
  if (focusMode == MapFocusMode.cheapest) return price;
  return price + (distanceKm * 0.03);
}

double _kumeOnceligi(
  IstasyonKumesi cluster,
  String fuelType, {
  required LatLng currentLocation,
  required MapFocusMode focusMode,
}) {
  final minPrice = cluster.minPriceFor(fuelType);
  final distanceKm = getDistanceKm(
        currentLocation.latitude,
        currentLocation.longitude,
        cluster.center.latitude,
        cluster.center.longitude,
      ) ??
      999;
  return isaretciOnceligi(minPrice, distanceKm, focusMode: focusMode) -
      (cluster.stations.length * 0.01);
}
