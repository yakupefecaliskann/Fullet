import 'package:flutter/material.dart';

import '../../data/defter/dolum.dart';
import '../../providers/user_preferences_provider.dart';
import '../../theme/pano.dart';
import '../../utils/turkce_bicim.dart';
import 'defter_ozeti.dart';

/// Bu ayın harcaması ve ortalama litre fiyatı; km girildiyse 100 km tüketim.
class OzetKarti extends StatelessWidget {
  const OzetKarti({super.key, required this.dolumlar, required this.bugun});

  final List<Dolum> dolumlar;
  final DateTime bugun;

  @override
  Widget build(BuildContext context) {
    final yazilar = Theme.of(context).textTheme;
    final ozet = AyOzeti(dolumlar, bugun);
    final yakitlar = [
      for (final yakit in UserPreferencesProvider.supportedFuels)
        if (dolumlar.any((d) => d.yakit == yakit)) yakit,
    ];
    // Tek yakıt kullanana her satırda yakıtın adı yazılmaz.
    String ad(String yakit) => yakitlar.length > 1 ? '${yakitAdi(yakit)} ' : '';
    final tuketimler = [
      for (final yakit in yakitlar)
        if (yaklasikTuketim(dolumlar, yakit) case final t?)
          '${ad(yakit)}${t.litre.toStringAsFixed(1).replaceAll('.', ',')} L',
    ];
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(PanoOlcu.kenar),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            MergeSemantics(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('${ayMetni(bugun)} harcaması', style: yazilar.bodySmall),
                  const SizedBox(height: 4),
                  // Büyük yazıda tutar ortasından bölünmesin.
                  FittedBox(
                    fit: BoxFit.scaleDown,
                    child: Text.rich(TextSpan(
                      text: tutarMetni(ozet.harcama),
                      style: PanoYazi.rakam(36, renk: context.pano.murekkep),
                      children: [
                        TextSpan(text: ' TL', style: yazilar.bodySmall),
                      ],
                    )),
                  ),
                ],
              ),
            ),
            if (ozet.litreFiyatlari.isNotEmpty)
              _Satir('Ortalama litre fiyatı', [
                for (final yakit in yakitlar)
                  if (ozet.litreFiyatlari[yakit] case final fiyat?)
                    '${ad(yakit)}${tlMetni(fiyat)} TL',
              ]),
            if (tuketimler.isNotEmpty)
              _Satir('100 km tüketim (yaklaşık)', tuketimler),
          ],
        ),
      ),
    );
  }
}

class _Satir extends StatelessWidget {
  const _Satir(this.ad, this.degerler);

  final String ad;
  final List<String> degerler;

  @override
  Widget build(BuildContext context) {
    final yazilar = Theme.of(context).textTheme;
    return Padding(
      padding: const EdgeInsets.only(top: 12),
      child: MergeSemantics(
        // Sığmazsa değer adın altına iner.
        child: Wrap(
          alignment: WrapAlignment.spaceBetween,
          crossAxisAlignment: WrapCrossAlignment.center,
          spacing: 12,
          runSpacing: 2,
          children: [
            Text(ad, style: yazilar.bodySmall),
            Text(degerler.join(' · '), style: yazilar.titleSmall),
          ],
        ),
      ),
    );
  }
}
