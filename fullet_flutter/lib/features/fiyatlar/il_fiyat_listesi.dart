import 'package:flutter/material.dart';

import '../../data/yayin/yayin_modelleri.dart';
import '../../theme/pano.dart';
import '../../utils/brand_utils.dart';
import '../../utils/turkce_bicim.dart';

/// Son doğrulaması bundan eski fiyat değişmiş olabilir (PRD v2 §3.1;
/// scraper/freshness.py FRESH_MAX_HOURS ile aynı).
const tazeSuresi = Duration(hours: 18);

bool tazeMi(DateTime? dogrulama, DateTime simdi) =>
    dogrulama != null && simdi.difference(dogrulama) <= tazeSuresi;

/// Seçili ilde seçili yakıtın marka fiyatları (alfabetik) ve fiyatını
/// bulamadığımız markalar.
class IlFiyatListesi extends StatelessWidget {
  const IlFiyatListesi({
    super.key,
    required this.yakit,
    required this.fiyatlar,
    required this.simdi,
  });

  final String yakit;
  final List<MarkaFiyati> fiyatlar;
  final DateTime simdi;

  @override
  Widget build(BuildContext context) {
    final olanlar = {for (final f in fiyatlar) f.marka};
    final olmayanlar = [
      for (final marka in brandOptions)
        if (!olanlar.contains(marka.label)) marka.label,
    ]..sort(turkceKarsilastir);
    return Card(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          for (final (i, fiyat) in fiyatlar.indexed) ...[
            if (i > 0) const Divider(),
            _MarkaSatiri(fiyat: fiyat, simdi: simdi),
          ],
          if (olmayanlar.isNotEmpty) ...[
            if (fiyatlar.isNotEmpty) const Divider(),
            Padding(
              padding: const EdgeInsets.all(PanoOlcu.kenar),
              child: Text(
                fiyatlar.isEmpty
                    ? 'Bu ilde ${yakitAdiCumlede(yakit)} fiyatı bulamadık.'
                    : '${yakitAdi(yakit)} fiyatını bulamadığımız markalar: '
                        '${veIleSirala(olmayanlar)}.',
                style: Theme.of(context).textTheme.bodySmall,
              ),
            ),
          ],
        ],
      ),
    );
  }
}

class _MarkaSatiri extends StatelessWidget {
  const _MarkaSatiri({required this.fiyat, required this.simdi});

  final MarkaFiyati fiyat;
  final DateTime simdi;

  @override
  Widget build(BuildContext context) {
    final yazilar = Theme.of(context).textTheme;
    final dogrulama = fiyat.sonDogrulama;
    final degisim = fiyat.sonDegisim;
    final (enDusuk, enYuksek) = (fiyat.enDusuk, fiyat.enYuksek);
    // Fiyat satırın sonunda durur ama ekran okuyucu onu markanın hemen
    // ardından söyler.
    final ad = Text(fiyat.marka,
        semanticsLabel: '${fiyat.marka}, ${tlMetni(fiyat.fiyat)} TL',
        style: yazilar.titleMedium);
    final tutar = ExcludeSemantics(
      child: Text.rich(
        TextSpan(
          text: tlMetni(fiyat.fiyat),
          style: PanoYazi.rakam(24, renk: context.pano.murekkep),
          children: [TextSpan(text: ' TL', style: yazilar.labelSmall)],
        ),
      ),
    );
    final ayrintilar = [
      _Dogrulama(
        dogrulama == null
            ? 'Ne zaman doğrulandığı bilinmiyor'
            : '${onceMetni(dogrulama, simdi)} doğrulandı',
        taze: tazeMi(dogrulama, simdi),
      ),
      if (enDusuk != null && enYuksek != null)
        Text(
          'İl içinde ${tlMetni(enDusuk)}–${tlMetni(enYuksek)} TL',
          style: yazilar.bodySmall,
        ),
      if (degisim != null)
        FarkMetni(fark: degisim.fark, sonek: gunMetni(degisim.tarih)),
    ];
    Widget sutun(List<Widget> ogeler) => Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: ogeler,
        );
    // Büyük yazıda fiyat, adın yanına sığmaz: altına iner.
    final altAlta = context.buyukYazi;
    return MergeSemantics(
      child: Padding(
        padding: const EdgeInsets.symmetric(
            horizontal: PanoOlcu.kenar, vertical: 12),
        child: altAlta
            ? sutun([ad, tutar, ...ayrintilar])
            : Row(
                children: [
                  Expanded(
                    child:
                        sutun([ad, const SizedBox(height: 2), ...ayrintilar]),
                  ),
                  const SizedBox(width: 12),
                  tutar,
                ],
              ),
      ),
    );
  }
}

class _Dogrulama extends StatelessWidget {
  const _Dogrulama(this.metin, {required this.taze});

  final String metin;
  final bool taze;

  @override
  Widget build(BuildContext context) {
    final yazi = Theme.of(context).textTheme.bodySmall;
    if (taze) return Text(metin, style: yazi);
    final renk = context.pano.murekkep;
    return Row(
      children: [
        Icon(Icons.warning_amber_rounded,
            size: MediaQuery.textScalerOf(context).scale(14),
            color: renk,
            semanticLabel: 'Fiyat değişmiş olabilir'),
        const SizedBox(width: 3),
        Flexible(child: Text(metin, style: yazi?.copyWith(color: renk))),
      ],
    );
  }
}

/// `▲ 1,20 TL zam · 3 Ara`: yön renkle, ikonla ve sözcükle söylenir.
class FarkMetni extends StatelessWidget {
  const FarkMetni({super.key, required this.fark, required this.sonek});

  /// TL, işaretli.
  final double fark;
  final String sonek;

  @override
  Widget build(BuildContext context) {
    final renk = context.pano.farkRengi(fark);
    final zam = fark > 0;
    return Row(
      children: [
        ExcludeSemantics(
          child: Icon(
            zam ? Icons.arrow_upward_rounded : Icons.arrow_downward_rounded,
            size: MediaQuery.textScalerOf(context).scale(14),
            color: renk,
          ),
        ),
        const SizedBox(width: 3),
        Flexible(
          child: Text(
            '${tlMetni(fark.abs())} TL ${zam ? 'zam' : 'indirim'} · $sonek',
            style: Theme.of(context)
                .textTheme
                .bodySmall
                ?.copyWith(color: renk, fontWeight: FontWeight.w600),
          ),
        ),
      ],
    );
  }
}
