import 'package:flutter/material.dart';
import 'package:geolocator/geolocator.dart';

import 'konumdan_il.dart';

/// İli telefonun konumundan bulan düğme. Bulunamazsa altında nedenini söyler,
/// telefonda bir ayar gerekiyorsa onu açan düğmeyi gösterir. Arama sürerken
/// ekrandan kalkarsa sonuç yok sayılır.
class KonumdanBul extends StatefulWidget {
  const KonumdanBul(
      {super.key, required this.bulundu, this.ilBul = konumdanIl});

  final ValueChanged<String> bulundu;
  final Future<KonumdanIlSonucu> Function() ilBul;

  @override
  State<KonumdanBul> createState() => _KonumdanBulState();
}

class _KonumdanBulState extends State<KonumdanBul> {
  bool _araniyor = false;
  KonumdanIlSorunu? _sorun;

  Future<void> _bul() async {
    setState(() {
      _araniyor = true;
      _sorun = null;
    });
    final (:il, :sorun) = await widget.ilBul();
    if (!mounted) return;
    setState(() {
      _araniyor = false;
      _sorun = sorun;
    });
    if (il != null) widget.bulundu(il);
  }

  @override
  Widget build(BuildContext context) => Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          TextButton.icon(
            onPressed: _araniyor ? null : _bul,
            icon: const Icon(Icons.my_location),
            label: Text(_araniyor ? 'Konumun aranıyor' : 'Konumumdan bul'),
          ),
          if (_sorun case final sorun?) ...[
            Semantics(
              liveRegion: true,
              child: Text('${sorun.metin} İlini listeden seçebilirsin.',
                  style: Theme.of(context).textTheme.bodySmall),
            ),
            if (sorun == KonumdanIlSorunu.servisKapali)
              const TextButton(
                  onPressed: Geolocator.openLocationSettings,
                  child: Text('Konumu aç')),
            if (sorun == KonumdanIlSorunu.izinKapali)
              const TextButton(
                  onPressed: Geolocator.openAppSettings,
                  child: Text('Ayarlar')),
          ],
        ],
      );
}
