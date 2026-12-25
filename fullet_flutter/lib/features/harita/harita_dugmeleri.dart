import 'package:flutter/material.dart';

import '../../theme/pano.dart';

/// Haritanın sağındaki yuvarlak düğme (konumum, sürüş). [acik] iken kehribar;
/// [bekliyor] iken ikon yerine gösterge döner.
class HaritaDugmesi extends StatelessWidget {
  const HaritaDugmesi({
    super.key,
    required this.ikon,
    required this.ipucu,
    required this.basildi,
    this.acik = false,
    this.bekliyor = false,
  });

  final IconData ikon;
  final String ipucu;
  final VoidCallback basildi;
  final bool acik;
  final bool bekliyor;

  @override
  Widget build(BuildContext context) {
    final pano = context.pano;
    return IconButton(
      tooltip: ipucu,
      isSelected: acik,
      onPressed: basildi,
      style: IconButton.styleFrom(
        fixedSize: const Size.square(PanoOlcu.dokunma),
        backgroundColor: acik ? pano.kehribar : pano.yuzey,
        foregroundColor: acik ? pano.kehribarUstu : pano.murekkep,
        side: BorderSide(color: pano.cizgi),
        elevation: 2,
        shadowColor: Colors.black,
      ),
      icon: bekliyor
          ? const SizedBox.square(
              dimension: 20, child: CircularProgressIndicator(strokeWidth: 2.5))
          : Icon(ikon),
    );
  }
}
