import 'package:flutter/material.dart';

import 'konumdan_il.dart';

/// İli telefonun konumundan bulan düğme. Bulunamazsa altında söyler. Arama
/// sürerken ekrandan kalkarsa sonuç yok sayılır.
class KonumdanBul extends StatefulWidget {
  const KonumdanBul(
      {super.key, required this.bulundu, this.ilBul = konumdanIl});

  final ValueChanged<String> bulundu;
  final Future<String?> Function() ilBul;

  @override
  State<KonumdanBul> createState() => _KonumdanBulState();
}

class _KonumdanBulState extends State<KonumdanBul> {
  bool _araniyor = false;
  bool _bulunamadi = false;

  Future<void> _bul() async {
    setState(() {
      _araniyor = true;
      _bulunamadi = false;
    });
    final il = await widget.ilBul();
    if (!mounted) return;
    setState(() {
      _araniyor = false;
      _bulunamadi = il == null;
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
          if (_bulunamadi)
            Semantics(
              liveRegion: true,
              child: Text('Konumun bulunamadı. İlini listeden seçebilirsin.',
                  style: Theme.of(context).textTheme.bodySmall),
            ),
        ],
      );
}
