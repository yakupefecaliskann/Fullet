import 'package:flutter/material.dart';

import '../../models/fuel_price.dart';
import '../../models/station.dart';
import '../../providers/user_preferences_provider.dart';
import '../../theme/pano.dart';
import '../../utils/ilceler.dart';
import '../../utils/turkce_bicim.dart';

/// Haritada seçilen istasyon: üç yakıtın fiyatı, kaynağı ve tazeliği, yol
/// tarifi, favori. Yüksekliği sınırlı bir yere konur (bkz. IstasyonPaneliYeri);
/// başlık ve yol tarifi yerinde kalır, sığmayan fiyatlar kayar.
class IstasyonPaneli extends StatelessWidget {
  const IstasyonPaneli({
    super.key,
    required this.istasyon,
    required this.secilenYakit,
    required this.uzaklikKm,
    this.yaklasik = false,
    required this.favori,
    required this.favoriDegisti,
    required this.yolTarifi,
    required this.kapat,
    this.saat = DateTime.now,
  });

  final Station istasyon;
  final String secilenYakit;
  final double? uzaklikKm;

  /// Yalnızca yaklaşık konum izni var.
  final bool yaklasik;
  final bool favori;
  final VoidCallback favoriDegisti;
  final VoidCallback yolTarifi;
  final VoidCallback kapat;
  final DateTime Function() saat;

  @override
  Widget build(BuildContext context) {
    final yazilar = Theme.of(context).textTheme;
    final pano = context.pano;
    final yer = [
      yerMetni(il: istasyon.city, ilce: istasyon.district),
      if (uzaklikKm case final km?) uzaklikMetni(km, yaklasik: yaklasik),
    ].where((parca) => parca.isNotEmpty).join(' · ');
    final panel = Material(
      color: pano.yuzey,
      shape: RoundedRectangleBorder(
        borderRadius:
            const BorderRadius.vertical(top: Radius.circular(PanoOlcu.kose)),
        side: BorderSide(color: pano.cizgi),
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(PanoOlcu.kenar, 8, 4, 0),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(
                  child: Padding(
                    padding: const EdgeInsets.only(top: 10),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Semantics(
                          header: true,
                          child:
                              Text(istasyon.brand, style: yazilar.titleLarge),
                        ),
                        if (yer.isNotEmpty) Text(yer, style: yazilar.bodySmall),
                        if (istasyon.ownName case final ad?)
                          Text(ad,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: yazilar.bodySmall),
                      ],
                    ),
                  ),
                ),
                IconButton(
                  tooltip: favori ? 'Favorilerden çıkar' : 'Favorilere ekle',
                  isSelected: favori,
                  icon: const Icon(Icons.favorite_border),
                  selectedIcon: const Icon(Icons.favorite),
                  onPressed: favoriDegisti,
                ),
                IconButton(
                  tooltip: 'Kapat',
                  icon: const Icon(Icons.close),
                  onPressed: kapat,
                ),
              ],
            ),
          ),
          Flexible(
            child: SingleChildScrollView(
              padding: const EdgeInsets.fromLTRB(
                  PanoOlcu.kenar, PanoOlcu.bosluk, PanoOlcu.kenar, 0),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  if (!istasyon.isLocationOnly)
                    for (final yakit in UserPreferencesProvider.supportedFuels)
                      _YakitSatiri(
                        yakit: yakit,
                        fiyat: istasyon.displayPriceFor(yakit),
                        secili: yakit == secilenYakit,
                      ),
                  const SizedBox(height: PanoOlcu.bosluk),
                  for (final cumle in _aciklama())
                    Text(cumle, style: yazilar.bodySmall),
                ],
              ),
            ),
          ),
          Padding(
            padding: const EdgeInsets.all(PanoOlcu.kenar),
            child: FilledButton.icon(
              onPressed: yolTarifi,
              icon: const Icon(Icons.navigation_outlined),
              label: const Text('Yol tarifi'),
            ),
          ),
        ],
      ),
    );
    // Ekran okuyucu paneli açılınca adıyla duyurur.
    return Semantics(
      key: ValueKey(istasyon.id),
      scopesRoute: true,
      namesRoute: true,
      explicitChildNodes: true,
      label: '${istasyon.brand} istasyonu',
      child: panel,
    );
  }

  /// Gösterilen fiyatların en önce doğrulananı.
  FuelPrice? _enEskiFiyat() {
    final fiyatlar = [
      for (final yakit in UserPreferencesProvider.supportedFuels)
        if (istasyon.displayPriceFor(yakit) case final fiyat?) fiyat,
    ];
    if (fiyatlar.isEmpty) return null;
    return fiyatlar.reduce((a, b) {
      final (an, oburu) = (a.verifiedAt, b.verifiedAt);
      if (an == null || oburu == null) return an == null ? a : b;
      return oburu.isBefore(an) ? b : a;
    });
  }

  /// Fiyatın nereden geldiği ve ne kadar güvenilir olduğu.
  List<String> _aciklama() {
    if (istasyon.isLocationOnly) {
      return [
        'Bu istasyonun fiyatını şu an bilmiyoruz; yalnızca yeri gösteriliyor.',
      ];
    }
    // İl fiyatı markanın bütün istasyonlarına yazılır; LPG'yi her istasyon satmaz.
    // Panel üç yakıtı da listelediği için uyarı seçili yakıta bağlı değildir.
    final lpgBelirsiz = [
      if (istasyon.displayPriceFor('LPG')?.isRegionalScope ?? false)
        'Bu istasyonda LPG satılıp satılmadığını bilmiyoruz.',
    ];
    final secilen = istasyon.displayPriceFor(secilenYakit);
    final bilinmiyor =
        'Bu istasyonun ${yakitAdiCumlede(secilenYakit)} fiyatını bilmiyoruz.';
    final fiyat = secilen ?? _enEskiFiyat();
    if (fiyat == null) return [bilinmiyor];
    final an = fiyat.verifiedAt;
    final dogrulama = switch (an == null ? null : onceMetni(an, saat())) {
      null => 'Ne zaman doğrulandığı bilinmiyor',
      final once when secilen == null => 'Öbür fiyatlar $once doğrulandı',
      final once => '${_buyukBasla(once)} doğrulandı',
    };
    return [
      if (secilen == null) bilinmiyor,
      // Seçili olmayan yakıtın bayatlığı kendi satırında yazar.
      '$dogrulama${secilen?.isStale ?? false ? ', değişmiş olabilir' : ''}.',
      fiyat.isRegionalScope
          ? 'Markanın bu il için bildirdiği fiyat. Pompadaki fiyat farklı '
              'olabilir.'
          : 'Bu istasyonun kendi fiyatı.',
      ...lpgBelirsiz,
    ];
  }
}

/// Yalnızca `az önce` harfle başlar.
String _buyukBasla(String metin) => metin.replaceFirst(RegExp('^az'), 'Az');

class _YakitSatiri extends StatelessWidget {
  const _YakitSatiri(
      {required this.yakit, required this.fiyat, required this.secili});

  final String yakit;
  final FuelPrice? fiyat;
  final bool secili;

  @override
  Widget build(BuildContext context) {
    final yazilar = Theme.of(context).textTheme;
    final pano = context.pano;
    final renk = secili ? pano.murekkep : pano.soluk;
    return MergeSemantics(
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 6),
        // Büyük yazıda yan yana sığmazsa fiyat alt satıra geçer.
        child: Wrap(
          alignment: WrapAlignment.spaceBetween,
          crossAxisAlignment: WrapCrossAlignment.center,
          spacing: PanoOlcu.kenar,
          children: [
            Text(
              yakitAdi(yakit),
              style: (secili ? yazilar.titleMedium : yazilar.bodyLarge)
                  ?.copyWith(color: renk),
            ),
            if (fiyat case final fiyat?)
              Column(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Text('${tlMetni(fiyat.price)} TL',
                      style: PanoYazi.rakam(secili ? 26 : 18, renk: renk)),
                  // Seçili yakıtınki aşağıdaki açıklamada yazar.
                  if (fiyat.isStale && !secili)
                    Text('Değişmiş olabilir', style: yazilar.bodySmall),
                ],
              )
            else
              Text('Fiyat yok', style: yazilar.bodyMedium),
          ],
        ),
      ),
    );
  }
}
