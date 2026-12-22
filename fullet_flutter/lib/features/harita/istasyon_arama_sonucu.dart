import 'package:flutter/material.dart';

import '../../models/station.dart';
import '../../widgets/station_bottom_sheet.dart' show priceStatusColor;

/// Arama sayfasındaki tek sonuç satırı: istasyon, marka ve yer, seçili yakıtın
/// fiyatı (durum rengiyle) ve uzaklık. Favori ve son bakılan istasyonlar
/// rozetle işaretlenir; sıralamada da öne alındıkları için kullanıcı nedenini
/// görsün.
class IstasyonAramaSonucu extends StatelessWidget {
  final Station station;
  final String selectedFuel;
  final double? distanceKm;
  final bool isFavorite;
  final bool isRecent;
  final VoidCallback onTap;

  const IstasyonAramaSonucu({
    super.key,
    required this.station,
    required this.selectedFuel,
    required this.distanceKm,
    required this.isFavorite,
    required this.isRecent,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    final price = station.priceTextFor(selectedFuel);
    final priceColor = priceStatusColor(station.priceStatusFor(selectedFuel));
    return GestureDetector(
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(16),
          border: Border.all(color: const Color(0xFFE5E7EB)),
          boxShadow: [
            BoxShadow(
              color: Colors.black.withValues(alpha: 0.04),
              offset: const Offset(0, 3),
              blurRadius: 8,
            ),
          ],
        ),
        child: Row(
          children: [
            Container(
              width: 42,
              height: 42,
              decoration: BoxDecoration(
                color: const Color(0xFF111827),
                borderRadius: BorderRadius.circular(14),
              ),
              child: const Icon(
                Icons.local_gas_station_rounded,
                color: Colors.white,
                size: 21,
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    station.displayName,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      color: Color(0xFF111827),
                      fontWeight: FontWeight.w900,
                      fontSize: 15,
                    ),
                  ),
                  const SizedBox(height: 3),
                  Text(
                    '${station.brand} • ${station.city} ${station.district}',
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      color: Color(0xFF6B7280),
                      fontWeight: FontWeight.w700,
                      fontSize: 12,
                    ),
                  ),
                  if (isFavorite || isRecent) ...[
                    const SizedBox(height: 6),
                    Wrap(
                      spacing: 6,
                      runSpacing: 4,
                      children: [
                        if (isFavorite)
                          const _AramaRozeti(
                            label: 'Favori',
                            icon: Icons.star_rounded,
                            color: Color(0xFFF59E0B),
                            backgroundColor: Color(0xFFFFF7ED),
                          ),
                        if (isRecent)
                          const _AramaRozeti(
                            label: 'Son',
                            icon: Icons.history_rounded,
                            color: Color(0xFF2563EB),
                            backgroundColor: Color(0xFFEFF6FF),
                          ),
                      ],
                    ),
                  ],
                ],
              ),
            ),
            const SizedBox(width: 10),
            Column(
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                Text(
                  price == '-' ? 'Yok' : price,
                  style: TextStyle(
                    color: priceColor,
                    fontWeight: FontWeight.w900,
                    fontSize: 15,
                  ),
                ),
                const SizedBox(height: 3),
                Text(
                  distanceKm == null
                      ? '-'
                      : '${distanceKm!.toStringAsFixed(1)} km',
                  style: const TextStyle(
                    color: Color(0xFF10B981),
                    fontWeight: FontWeight.w800,
                    fontSize: 12,
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _AramaRozeti extends StatelessWidget {
  final String label;
  final IconData icon;
  final Color color;
  final Color backgroundColor;

  const _AramaRozeti({
    required this.label,
    required this.icon,
    required this.color,
    required this.backgroundColor,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 4),
      decoration: BoxDecoration(
        color: backgroundColor,
        borderRadius: BorderRadius.circular(999),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 12, color: color),
          const SizedBox(width: 4),
          Text(
            label,
            style: TextStyle(
              color: color,
              fontSize: 10,
              fontWeight: FontWeight.w900,
            ),
          ),
        ],
      ),
    );
  }
}
