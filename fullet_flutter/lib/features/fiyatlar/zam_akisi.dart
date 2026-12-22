import 'package:flutter/material.dart';

import '../../data/yayin/yayin_modelleri.dart';
import '../../theme/pano.dart';
import '../../utils/turkce_bicim.dart';

/// Akıştaki bir satır: gerçekleşen ya da haberden beklenen değişim.
class ZamAkisiOgesi {
  const ZamAkisiOgesi({
    required this.an,
    required this.yon,
    required this.baslik,
    required this.durum,
    required this.ayrinti,
  });

  factory ZamAkisiOgesi.olay(PiyasaOlayi olay) => ZamAkisiOgesi(
        an: olay.zaman,
        yon: olay.yon,
        baslik: '${yakitaMetni(olay.yakit)} ${tlMetni(olay.fark.abs())} TL '
            '${_yonAdi(olay.yon)}',
        durum: 'Gerçekleşti',
        ayrinti: veIleSirala(olay.markalar.keys.toList()..sort()),
      );

  factory ZamAkisiOgesi.beklenti(Beklenti beklenti) {
    final tutar = beklenti.tutar;
    final yansimadi = beklenti.durum == BeklentiDurumu.yansimadi;
    final karsi = beklenti.karsiKaynakSayisi;
    return ZamAkisiOgesi(
      an: beklenti.sonHaber,
      yon: beklenti.yon,
      baslik: [
        yakitaMetni(beklenti.yakit),
        if (tutar != null) '${tlMetni(tutar)} TL',
        _yonAdi(beklenti.yon),
        yansimadi ? 'haberi' : 'bekleniyor',
      ].join(' '),
      durum: yansimadi ? 'Yansımadı' : 'Beklenen',
      ayrinti: [
        '${beklenti.kaynakSayisi} haber kaynağı',
        if (karsi > 0) '$karsi kaynak tersini yazıyor',
      ].join(', '),
    );
  }

  /// Değişimin ya da son haberin anı; sıralama ve gösterilen gün.
  final DateTime an;
  final Yon yon;
  final String baslik;
  final String durum;
  final String ayrinti;
}

String _yonAdi(Yon yon) => switch (yon) {
      Yon.zam => 'zam',
      Yon.indirim => 'indirim',
    };

/// Özetteki değişimler ve beklentiler, en yeni önce. Şüpheli olaylar yoktur;
/// gerçekleşen beklenti de ayrıca yazılmaz, değişimin kendisi zaten akıştadır.
List<ZamAkisiOgesi> zamAkisiOgeleri(YayinOzeti ozet) => [
      for (final olay in ozet.gosterilecekOlaylar) ZamAkisiOgesi.olay(olay),
      for (final beklenti in ozet.beklentiler)
        if (beklenti.durum != BeklentiDurumu.gerceklesti)
          ZamAkisiOgesi.beklenti(beklenti),
    ]..sort((a, b) => b.an.compareTo(a.an));

/// Fiyatlar ekranındaki özet: son üç öge ve bütün akışa geçiş.
class ZamAkisiKarti extends StatelessWidget {
  const ZamAkisiKarti({super.key, required this.ogeler});

  static const gosterilen = 3;

  final List<ZamAkisiOgesi> ogeler;

  @override
  Widget build(BuildContext context) {
    final yazilar = Theme.of(context).textTheme;
    return Card(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(
            PanoOlcu.kenar, PanoOlcu.bosluk, PanoOlcu.kenar, PanoOlcu.kenar),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            ConstrainedBox(
              constraints: const BoxConstraints(minHeight: PanoOlcu.dokunma),
              child: Row(
                children: [
                  Expanded(
                    child: Semantics(
                      header: true,
                      child: Text('Zam akışı', style: yazilar.titleLarge),
                    ),
                  ),
                  if (ogeler.length > gosterilen)
                    TextButton(
                      onPressed: () => Navigator.of(context).push(
                        MaterialPageRoute<void>(
                          builder: (_) => ZamAkisiEkrani(ogeler: ogeler),
                        ),
                      ),
                      child: const Text('Tümü'),
                    ),
                ],
              ),
            ),
            if (ogeler.isEmpty)
              Text('Son günlerde zam ya da indirim yok.',
                  style: yazilar.bodyMedium),
            for (final oge in ogeler.take(gosterilen)) ZamAkisiSatiri(oge: oge),
            const SizedBox(height: PanoOlcu.bosluk),
            Text(
              'Beklenen değişim en az iki haber kaynağı yazınca görünür; '
              'kesinleşmemiştir.',
              style: yazilar.bodySmall,
            ),
          ],
        ),
      ),
    );
  }
}

/// Akışın tamamı.
class ZamAkisiEkrani extends StatelessWidget {
  const ZamAkisiEkrani({super.key, required this.ogeler});

  final List<ZamAkisiOgesi> ogeler;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Zam akışı')),
        body: SafeArea(
          top: false,
          child: ListView.separated(
            padding: const EdgeInsets.symmetric(horizontal: PanoOlcu.kenar),
            itemCount: ogeler.length,
            separatorBuilder: (_, __) => const Divider(),
            itemBuilder: (_, i) => ZamAkisiSatiri(oge: ogeler[i]),
          ),
        ),
      );
}

class ZamAkisiSatiri extends StatelessWidget {
  const ZamAkisiSatiri({super.key, required this.oge});

  final ZamAkisiOgesi oge;

  @override
  Widget build(BuildContext context) {
    final pano = context.pano;
    final yazilar = Theme.of(context).textTheme;
    final zam = oge.yon == Yon.zam;
    return MergeSemantics(
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: PanoOlcu.bosluk),
        child: Row(
          children: [
            ExcludeSemantics(
              child: Container(
                width: 40,
                height: 40,
                decoration: BoxDecoration(
                  color: zam ? pano.bolum : pano.indirimZemin,
                  borderRadius: BorderRadius.circular(PanoOlcu.koseKucuk),
                ),
                child: Icon(
                  zam ? Icons.trending_up_rounded : Icons.trending_down_rounded,
                  color: zam ? pano.zam : pano.indirim,
                ),
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(oge.baslik, style: yazilar.titleSmall),
                  const SizedBox(height: 2),
                  Text(
                    '${oge.durum} · ${gunMetni(oge.an)} · ${oge.ayrinti}',
                    style: yazilar.bodySmall,
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
