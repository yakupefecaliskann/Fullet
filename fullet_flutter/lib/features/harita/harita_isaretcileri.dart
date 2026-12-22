import 'package:flutter/foundation.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

import '../../models/map_focus_mode.dart';
import '../../models/station.dart';
import '../../services/smart_station_service.dart';
import '../../utils/marker_icon_factory.dart';
import '../../utils/price_formatter.dart';
import 'harita_kumeleme.dart';

/// Tek istasyonun işaretçisi: seçili yakıtın fiyatı, odak kipine göre "en
/// ucuz" ya da "en mantıklı" rozeti, seçiliyse vurgu. Fiyatı olmayan (konum)
/// istasyon yarı saydam çizilir.
Future<Marker> istasyonIsaretcisi({
  required Station station,
  required String selectedFuel,
  required SmartStationResult? smartResult,
  required String? nearestStationId,
  required bool compact,
  required MapFocusMode focusMode,
  required String? selectedStationId,
  required VoidCallback onTap,
}) async {
  final latitude = station.latitude;
  final longitude = station.longitude;
  final priceNum = station.priceValueFor(selectedFuel);
  final priceStr = station.priceTextFor(selectedFuel);
  final priceStatus = station.priceStatusFor(selectedFuel);
  final hasPrice = priceNum != null;
  final stationId = station.id.isNotEmpty
      ? station.id
      : '${station.brand}-$latitude-$longitude';
  // S2-2: taç, marker'ın gösterdiği fiyatın ta kendisiyle tutarlı olmalı —
  // eskiden burada `trustedPriceValueFor` vardı ve marker bayat fiyatı
  // gösterirken taç başka istasyona gidiyordu.
  final (:isCheapest, :isMostLogical) = isaretciRozetleri(
    stationId: stationId,
    hasPrice: hasPrice,
    focusMode: focusMode,
    smartResult: smartResult,
    nearestStationId: nearestStationId,
  );
  final isSelected = station.id.isNotEmpty && station.id == selectedStationId;
  final icon = await MarkerIconFactory.stationPrice(
    brand: station.brand,
    priceText: formatMarkerPrice(priceStr),
    hasPrice: hasPrice,
    priceStatus: priceStatus,
    isCheapest: isCheapest,
    isMostLogical: isMostLogical,
    compact: compact,
    isSelected: isSelected,
    isLowPriority: station.isLowPriority,
  );

  return Marker(
    markerId: MarkerId(stationId),
    position: LatLng(latitude!, longitude!),
    icon: icon,
    alpha: hasPrice ? 1.0 : 0.5,
    onTap: onTap,
  );
}

/// İşaretçinin rozetleri. Taç ([isCheapest]) "akıllı" ve "en ucuz" kipte en
/// ucuz istasyona; [isMostLogical] rozeti "akıllı" kipte en mantıklı, "en
/// yakın" kipte en yakın istasyona gider. Fiyatı olmayan istasyon rozet almaz.
@visibleForTesting
({bool isCheapest, bool isMostLogical}) isaretciRozetleri({
  required String stationId,
  required bool hasPrice,
  required MapFocusMode focusMode,
  required SmartStationResult? smartResult,
  required String? nearestStationId,
}) {
  final isCheapest = hasPrice &&
      (focusMode == MapFocusMode.cheapest || focusMode == MapFocusMode.smart) &&
      stationId == smartResult?.cheapestStationId;
  final isMostLogical = hasPrice &&
      ((focusMode == MapFocusMode.smart &&
              stationId == smartResult?.mostLogicalStationId) ||
          (focusMode == MapFocusMode.nearest && stationId == nearestStationId));
  return (isCheapest: isCheapest, isMostLogical: isMostLogical);
}

/// Kümenin işaretçisi: içindeki istasyon sayısı.
Future<Marker> kumeIsaretcisi({
  required IstasyonKumesi cluster,
  required VoidCallback onTap,
}) async {
  final icon = await MarkerIconFactory.cluster(
    count: cluster.stations.length,
  );

  return Marker(
    markerId: MarkerId('cluster:${cluster.id}'),
    position: cluster.center,
    icon: icon,
    onTap: onTap,
  );
}
