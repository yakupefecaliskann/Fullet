import 'package:flutter/material.dart';

import '../../theme/pano.dart';
import '../../utils/brand_utils.dart';

/// Haritanın üstündeki arama alanı; dokununca arama sayfası açılır.
class HaritaAramaAlani extends StatelessWidget {
  const HaritaAramaAlani({super.key, required this.ac});

  final VoidCallback ac;

  @override
  Widget build(BuildContext context) {
    final pano = context.pano;
    return Semantics(
      button: true,
      child: Material(
        color: pano.yuzey,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(PanoOlcu.kose - 4),
          side: BorderSide(color: pano.cizgi),
        ),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: ac,
          child: Container(
            constraints: const BoxConstraints(minHeight: PanoOlcu.dokunma),
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
            child: Row(
              children: [
                Icon(Icons.search, color: pano.soluk),
                const SizedBox(width: 10),
                Expanded(
                  child: Text(
                    'İstasyon, marka ya da yer ara',
                    style: Theme.of(context)
                        .textTheme
                        .bodyLarge
                        ?.copyWith(color: pano.soluk),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// Yatay kayan marka filtresi: "Tümü" ve her marka için bir çip. Birden çok
/// marka seçilebilir; verisi olmayan marka soluk görünür.
class MarkaFiltreCubugu extends StatelessWidget {
  const MarkaFiltreCubugu({
    super.key,
    required this.selectedBrands,
    required this.availableBrandKeys,
    required this.onClear,
    required this.onToggle,
  });

  final Set<String> selectedBrands;

  /// Ülke genelinde şu anda verisi olan markalar; `null` bilinmiyor demek ve
  /// o durumda hiçbir çip soluklaşmaz.
  final Set<String>? availableBrandKeys;
  final VoidCallback onClear;
  final ValueChanged<String> onToggle;

  @override
  Widget build(BuildContext context) {
    return SingleChildScrollView(
      scrollDirection: Axis.horizontal,
      padding: const EdgeInsets.symmetric(horizontal: PanoOlcu.kenar),
      child: Row(
        spacing: PanoOlcu.bosluk,
        children: [
          FilterChip(
            label: const Text('Tümü'),
            selected: selectedBrands.isEmpty,
            onSelected: (_) => onClear(),
          ),
          for (final marka in brandOptions)
            _markaCipi(context, marka,
                veriYok: isBrandDataUnavailable(marka.key, availableBrandKeys)),
        ],
      ),
    );
  }

  Widget _markaCipi(BuildContext context, BrandOption marka,
      {required bool veriYok}) {
    final secili = selectedBrands.contains(marka.key);
    return FilterChip(
      label: Text(
        marka.displayLabel,
        semanticsLabel: veriYok ? '${marka.label}, şu anda veri yok' : null,
        style: veriYok && !secili ? TextStyle(color: context.pano.soluk) : null,
      ),
      selected: secili,
      onSelected: (_) => onToggle(marka.key),
    );
  }
}
