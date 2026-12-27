import 'package:flutter/material.dart';

import '../../providers/user_preferences_provider.dart';
import '../../theme/pano.dart';
import '../../utils/turkce_bicim.dart';

/// Üç yakıt yan yana; seçili olan yüzey renginde ve kalın yazılı. Seçim
/// uygulamanın genel yakıt tercihidir, haritayla ortaktır.
class YakitSecici extends StatelessWidget {
  const YakitSecici({super.key, required this.secili, required this.secildi});

  final String secili;
  final ValueChanged<String> secildi;

  @override
  Widget build(BuildContext context) {
    final pano = context.pano;
    return DecoratedBox(
      decoration: BoxDecoration(
        color: pano.bolum,
        borderRadius: BorderRadius.circular(PanoOlcu.kose - 4),
      ),
      child: Padding(
        padding: const EdgeInsets.all(4),
        child: Row(
          children: [
            for (final yakit in UserPreferencesProvider.supportedFuels)
              Expanded(child: _secenek(context, yakit)),
          ],
        ),
      ),
    );
  }

  Widget _secenek(BuildContext context, String yakit) {
    final pano = context.pano;
    final bu = yakit == secili;
    return Semantics(
      button: true,
      selected: bu,
      inMutuallyExclusiveGroup: true,
      child: Material(
        color: bu ? pano.yuzey : Colors.transparent,
        borderRadius: BorderRadius.circular(PanoOlcu.koseKucuk),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: () => secildi(yakit),
          child: Container(
            constraints: const BoxConstraints(minHeight: PanoOlcu.dokunma),
            alignment: Alignment.center,
            padding: const EdgeInsets.symmetric(horizontal: 4),
            // Büyük yazıda "Motorin" harf harf bölünmesin: sığana kadar küçülür.
            child: FittedBox(
              fit: BoxFit.scaleDown,
              child: Text(
                yakitAdi(yakit),
                style: Theme.of(context).textTheme.labelLarge?.copyWith(
                      color: bu ? pano.murekkep : pano.soluk,
                      fontWeight: bu ? FontWeight.w700 : FontWeight.w500,
                    ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
