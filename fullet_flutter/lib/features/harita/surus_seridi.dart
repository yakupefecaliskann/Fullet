import 'package:flutter/material.dart';

import '../../models/station.dart';
import '../../theme/pano.dart';
import '../../utils/turkce_bicim.dart';

/// Sürüş takibi açıkken haritanın üstündeki şerit: en yakın istasyon,
/// uzaklığı ve seçili yakıtın fiyatı (eskiyse uyarısıyla). "Git" yol tarifini
/// açar, çarpı takibi kapatır.
class SurusSeridi extends StatelessWidget {
  final Station? targetStation;
  final double? distanceKm;

  /// Yalnızca yaklaşık konum izni var: en yakın istasyon başkası olabilir.
  final bool yaklasik;

  /// Son istasyon isteği düştü.
  final bool istasyonHatasi;
  final String selectedFuel;
  final bool isFetchingStations;
  final ValueChanged<Station> onStationTap;
  final ValueChanged<Station> onDirections;
  final VoidCallback onClose;

  const SurusSeridi({
    super.key,
    required this.targetStation,
    required this.distanceKm,
    required this.yaklasik,
    required this.istasyonHatasi,
    required this.selectedFuel,
    required this.isFetchingStations,
    required this.onStationTap,
    required this.onDirections,
    required this.onClose,
  });

  @override
  Widget build(BuildContext context) {
    final pano = context.pano;
    final yazilar = Theme.of(context).textTheme;
    final station = targetStation;
    final fiyat = station?.displayPriceFor(selectedFuel);
    final satir = station == null
        ? (isFetchingStations
            ? 'Yakındaki istasyonlar aranıyor'
            : istasyonHatasi
                ? 'İstasyonlar okunamadı'
                : 'Çevrende ${yakitAdiCumlede(selectedFuel)} fiyatını '
                    'bildiğimiz istasyon yok')
        : [
            'En yakın: ${station.brand}',
            if (distanceKm case final km?) uzaklikMetni(km, yaklasik: yaklasik),
            if (fiyat != null)
              '${tlMetni(fiyat.price)} TL'
                  '${fiyat.isStale ? ', değişmiş olabilir' : ''}',
          ].join(' · ');
    return Card(
      margin: const EdgeInsets.symmetric(horizontal: PanoOlcu.kenar),
      color: pano.kehribar,
      clipBehavior: Clip.antiAlias,
      child: IconTheme.merge(
        data: IconThemeData(color: pano.kehribarUstu),
        child: Row(
          children: [
            Expanded(
              child: InkWell(
                onTap: station == null ? null : () => onStationTap(station),
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(14, 10, 0, 10),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                          yaklasik
                              ? 'Sürüş takibi açık · konumun yaklaşık'
                              : 'Sürüş takibi açık',
                          style: yazilar.bodySmall
                              ?.copyWith(color: pano.kehribarUstu)),
                      Text(satir,
                          style: yazilar.titleMedium
                              ?.copyWith(color: pano.kehribarUstu)),
                    ],
                  ),
                ),
              ),
            ),
            if (station != null)
              IconButton(
                tooltip: 'Yol tarifi',
                color: pano.kehribarUstu,
                icon: const Icon(Icons.directions_outlined),
                onPressed: () => onDirections(station),
              ),
            IconButton(
              tooltip: 'Sürüş takibini kapat',
              color: pano.kehribarUstu,
              icon: const Icon(Icons.close),
              onPressed: onClose,
            ),
          ],
        ),
      ),
    );
  }
}
