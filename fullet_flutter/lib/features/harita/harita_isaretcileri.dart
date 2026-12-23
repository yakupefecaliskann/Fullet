import 'package:flutter/foundation.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

import '../../models/station.dart';
import '../../utils/marker_icon_factory.dart';
import '../../utils/turkce_bicim.dart';
import 'harita_kumeleme.dart';

/// Tek istasyonun işaretçisi: seçili yakıtın fiyatı; seçiliyse büyük ve üstte.
/// Fiyatı olmayan (konum) istasyon yarı saydam çizilir.
Future<Marker> istasyonIsaretcisi({
  required Station station,
  required String selectedFuel,
  required bool compact,
  required double yogunluk,
  required String? selectedStationId,
  required VoidCallback onTap,
}) async {
  final latitude = station.latitude;
  final longitude = station.longitude;
  final priceNum = station.priceValueFor(selectedFuel);
  final priceStatus = station.priceStatusFor(selectedFuel);
  final hasPrice = priceNum != null;
  final stationId = station.id.isNotEmpty
      ? station.id
      : '${station.brand}-$latitude-$longitude';
  final isSelected = station.id.isNotEmpty && station.id == selectedStationId;
  final icon = await MarkerIconFactory.stationPrice(
    brand: station.brand,
    priceText: priceNum == null ? '' : tlMetni(priceNum),
    hasPrice: hasPrice,
    priceStatus: priceStatus,
    compact: compact,
    yogunluk: yogunluk,
    isSelected: isSelected,
    isLowPriority: station.isLowPriority,
  );

  return Marker(
    markerId: MarkerId(stationId),
    position: LatLng(latitude!, longitude!),
    icon: icon,
    alpha: hasPrice ? 1.0 : 0.5,
    zIndexInt: isSelected ? 1 : 0,
    onTap: onTap,
  );
}

/// Kümenin işaretçisi: içindeki istasyon sayısı.
Future<Marker> kumeIsaretcisi({
  required IstasyonKumesi cluster,
  required double yogunluk,
  required VoidCallback onTap,
}) async {
  final icon = await MarkerIconFactory.cluster(
    count: cluster.stations.length,
    yogunluk: yogunluk,
  );

  return Marker(
    markerId: MarkerId('cluster:${cluster.id}'),
    position: cluster.center,
    icon: icon,
    onTap: onTap,
  );
}
