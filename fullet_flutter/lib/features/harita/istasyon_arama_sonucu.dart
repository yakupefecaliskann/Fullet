import 'package:flutter/material.dart';

import '../../models/station.dart';
import '../../theme/pano.dart';
import '../../utils/iller.dart';
import '../../utils/turkce_bicim.dart';

/// Arama sayfasındaki tek sonuç: istasyon, yeri, seçili yakıtın fiyatı ve
/// uzaklığı. Favori ve son bakılan istasyonlar öne alındıkları için ikonla
/// işaretlenir.
class IstasyonAramaSonucu extends StatelessWidget {
  const IstasyonAramaSonucu({
    super.key,
    required this.station,
    required this.selectedFuel,
    required this.distanceKm,
    required this.isFavorite,
    required this.isRecent,
    required this.onTap,
  });

  final Station station;
  final String selectedFuel;
  final double? distanceKm;
  final bool isFavorite;
  final bool isRecent;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final pano = context.pano;
    final fiyat = station.displayPriceFor(selectedFuel);
    final yer = [station.district, iller[station.city] ?? station.city]
        .where((parca) => parca.isNotEmpty)
        .join(', ');
    return ListTile(
      contentPadding: EdgeInsets.zero,
      onTap: onTap,
      leading: Icon(
        isFavorite
            ? Icons.favorite
            : isRecent
                ? Icons.history
                : Icons.local_gas_station_outlined,
        semanticLabel: isFavorite
            ? 'Favori'
            : isRecent
                ? 'Son bakılan'
                : null,
      ),
      title: Text(station.displayName,
          maxLines: 2, overflow: TextOverflow.ellipsis),
      subtitle: Text([
        // Ad markayı söylemiyorsa marka da yazılır.
        if (!station.displayName.contains(station.brand)) station.brand,
        if (yer.isNotEmpty) yer,
        if (distanceKm case final km?) uzaklikMetni(km),
      ].join(' · ')),
      trailing: fiyat == null
          ? Text('Fiyat yok', style: Theme.of(context).textTheme.bodySmall)
          : Text(tlMetni(fiyat.price),
              style: PanoYazi.rakam(18,
                  renk: fiyat.isStale ? pano.soluk : pano.murekkep)),
    );
  }
}
