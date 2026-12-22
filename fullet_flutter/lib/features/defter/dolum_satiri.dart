import 'package:flutter/material.dart';

import '../../data/defter/dolum.dart';
import '../../theme/pano.dart';
import '../../utils/turkce_bicim.dart';

/// Dolum listesinde ay başlığı: `Aralık 2026` ve ayın toplamı.
class AyBasligi extends StatelessWidget {
  const AyBasligi({super.key, required this.ay, required this.toplam});

  final DateTime ay;

  /// TL.
  final double toplam;

  @override
  Widget build(BuildContext context) {
    final yazilar = Theme.of(context).textTheme;
    return Semantics(
      header: true,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(4, 20, 4, PanoOlcu.bosluk),
        child: Wrap(
          alignment: WrapAlignment.spaceBetween,
          crossAxisAlignment: WrapCrossAlignment.center,
          spacing: 12,
          children: [
            Text(ayMetni(ay), style: yazilar.titleMedium),
            Text('${tutarMetni(toplam)} TL', style: yazilar.bodySmall),
          ],
        ),
      ),
    );
  }
}

/// Listedeki tek dolum; dokununca düzenlenir.
class DolumSatiri extends StatelessWidget {
  const DolumSatiri({super.key, required this.dolum, required this.ac});

  final Dolum dolum;
  final VoidCallback ac;

  @override
  Widget build(BuildContext context) {
    final yazilar = Theme.of(context).textTheme;
    final (km, marka) = (dolum.km, dolum.marka);
    final sol = Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          [yakitAdi(dolum.yakit), if (marka != null) marka].join(' · '),
          style: yazilar.titleMedium,
        ),
        const SizedBox(height: 2),
        Text(
          [
            gunMetni(dolum.tarih),
            '${tlMetni(dolum.litre)} L',
            if (km != null) '${tamsayiMetni(km)} km',
          ].join(' · '),
          style: yazilar.bodySmall,
        ),
      ],
    );
    final tutar = Text.rich(TextSpan(
      text: tutarMetni(dolum.tutar),
      style: PanoYazi.rakam(20, renk: context.pano.murekkep),
      children: [TextSpan(text: ' TL', style: yazilar.labelSmall)],
    ));
    // Büyük yazıda tutar, yakıtın yanına sığmaz: altına iner.
    final altAlta = MediaQuery.textScalerOf(context).scale(1) > 1.3;
    return Padding(
      padding: const EdgeInsets.only(bottom: PanoOlcu.bosluk),
      child: Card(
        clipBehavior: Clip.antiAlias,
        child: MergeSemantics(
          child: Semantics(
            button: true,
            hint: 'Düzenle',
            child: InkWell(
              onTap: ac,
              child: Padding(
                padding: const EdgeInsets.symmetric(
                    horizontal: PanoOlcu.kenar, vertical: 12),
                child: altAlta
                    ? Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          sol,
                          const SizedBox(height: 4),
                          FittedBox(
                            fit: BoxFit.scaleDown,
                            alignment: Alignment.centerLeft,
                            child: tutar,
                          ),
                        ],
                      )
                    : Row(
                        children: [
                          Expanded(child: sol),
                          const SizedBox(width: 12),
                          tutar,
                        ],
                      ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
