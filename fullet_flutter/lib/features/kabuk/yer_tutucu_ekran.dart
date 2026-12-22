import 'package:flutter/material.dart';

import '../../theme/pano.dart';

/// Henüz yapılmamış bir sekmenin geçici ekranı: başlık ve buraya ne
/// geleceğini anlatan tek satır. Kullanıcıya olmayan bir şeyi varmış gibi
/// göstermemek için metin gelecek zamanla yazılır.
class YerTutucuEkran extends StatelessWidget {
  final String baslik;
  final String aciklama;

  const YerTutucuEkran({
    super.key,
    required this.baslik,
    required this.aciklama,
  });

  @override
  Widget build(BuildContext context) {
    final yazilar = Theme.of(context).textTheme;
    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.all(PanoOlcu.kenar),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Semantics(
              header: true,
              child: Text(baslik, style: yazilar.headlineMedium),
            ),
            const SizedBox(height: PanoOlcu.bosluk),
            Text(
              aciklama,
              style: yazilar.bodyLarge?.copyWith(color: context.pano.soluk),
            ),
          ],
        ),
      ),
    );
  }
}
