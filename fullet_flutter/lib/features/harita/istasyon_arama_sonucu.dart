import 'package:flutter/material.dart';

import '../../models/station.dart';
import '../../theme/pano.dart';
import '../../utils/ilceler.dart';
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
    this.yaklasik = false,
    required this.isFavorite,
    required this.isRecent,
    required this.onTap,
  });

  final Station station;
  final String selectedFuel;
  final double? distanceKm;

  /// Yalnızca yaklaşık konum izni var.
  final bool yaklasik;
  final bool isFavorite;
  final bool isRecent;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final pano = context.pano;
    final fiyat = station.displayPriceFor(selectedFuel);
    final yer = yerMetni(il: station.city, ilce: station.district);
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
      title: Text(station.brand),
      subtitle: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text([
            if (yer.isNotEmpty) yer,
            if (distanceKm case final km?) uzaklikMetni(km, yaklasik: yaklasik),
          ].join(' · ')),
          // Çoğu kayıtta işletmenin ticaret unvanı: aranabilir ama uzun.
          if (station.ownName case final ad?)
            Text(ad, maxLines: 1, overflow: TextOverflow.ellipsis),
        ],
      ),
      trailing: fiyat == null
          ? Text('Fiyat yok', style: Theme.of(context).textTheme.bodySmall)
          : Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                if (fiyat.isStale)
                  ExcludeSemantics(
                    child: Icon(Icons.warning_amber_rounded,
                        size: 18, color: pano.soluk),
                  ),
                const SizedBox(width: 4),
                Text(
                  tlMetni(fiyat.price),
                  semanticsLabel: [
                    '${yakitAdi(selectedFuel)} ${tlMetni(fiyat.price)} TL',
                    if (fiyat.isStale) 'değişmiş olabilir',
                  ].join(', '),
                  style: PanoYazi.rakam(18,
                      renk: fiyat.isStale ? pano.soluk : pano.murekkep),
                ),
              ],
            ),
    );
  }
}
