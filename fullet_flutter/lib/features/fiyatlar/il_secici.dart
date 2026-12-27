import 'package:flutter/material.dart';

import '../../theme/pano.dart';
import '../../utils/iller.dart';
import '../../utils/text_normalize.dart';
import '../../utils/turkce_bicim.dart';
import 'konumdan_bul.dart';
import 'konumdan_il.dart';

/// İl listesini alt sayfada açar; seçilen ilin kimliğini döner, vazgeçilirse
/// boş.
Future<String?> ilSeciciyiAc(BuildContext context, {String? secili}) =>
    showModalBottomSheet<String>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      useSafeArea: true,
      builder: (_) => IlSecici(secili: secili),
    );

class IlSecici extends StatefulWidget {
  const IlSecici({super.key, this.secili, this.ilBul = konumdanIl});

  final String? secili;
  final Future<KonumdanIlSonucu> Function() ilBul;

  @override
  State<IlSecici> createState() => _IlSeciciState();
}

class _IlSeciciState extends State<IlSecici> {
  static final _sirali = iller.entries.toList()
    ..sort((a, b) => turkceKarsilastir(a.value, b.value));
  String _aranan = '';

  /// Yatayda klavye açıkken kalan yer bundan azdır.
  static const _darYukseklik = 240.0;

  void _konumdanSec(String il) {
    // Liste o sırada kapanıyorsa altındaki ekran kapanmasın.
    if (ModalRoute.of(context)?.isCurrent ?? false) {
      Navigator.of(context).pop(il);
    }
  }

  @override
  Widget build(BuildContext context) {
    final aranan = normalizeTurkish(_aranan);
    // Seçili il en üstte: 81 satırın içinde aranmasın.
    final bulunan = [
      for (final il in _sirali)
        if (il.key == widget.secili) il,
      for (final il in _sirali)
        if (il.key != widget.secili) il,
    ].where((il) => normalizeTurkish(il.value).contains(aranan)).toList();
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: LayoutBuilder(
          // Alt alta sığmazsa sonuçlar arama alanının yanına geçer. Flex aynı
          // kaldığı için alan yazılanı ve klavyeyi yitirmez.
          builder: (context, yer) {
        final dar = yer.maxHeight < _darYukseklik;
        return Flex(
          direction: dar ? Axis.horizontal : Axis.vertical,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Flexible(
              flex: dar ? 1 : 0,
              fit: FlexFit.tight,
              child: Padding(
                padding: const EdgeInsets.fromLTRB(
                    PanoOlcu.kenar, 0, PanoOlcu.kenar, PanoOlcu.bosluk),
                child: Semantics(
                  label: 'İl ara',
                  child: TextField(
                    decoration: const InputDecoration(
                      prefixIcon: Icon(Icons.search),
                      hintText: 'İl adı yaz',
                    ),
                    textInputAction: TextInputAction.search,
                    onChanged: (metin) => setState(() => _aranan = metin),
                  ),
                ),
              ),
            ),
            if (!dar)
              Padding(
                padding:
                    const EdgeInsets.symmetric(horizontal: PanoOlcu.bosluk),
                child: KonumdanBul(ilBul: widget.ilBul, bulundu: _konumdanSec),
              ),
            Expanded(
              key: const ValueKey('iller'),
              child: bulunan.isEmpty
                  ? Padding(
                      padding: const EdgeInsets.all(PanoOlcu.kenar),
                      child: Text('Bu adla il yok.',
                          style: Theme.of(context).textTheme.bodyMedium),
                    )
                  : ListView.builder(
                      itemCount: bulunan.length,
                      itemBuilder: (context, i) {
                        final MapEntry(key: il, value: ad) = bulunan[i];
                        final secili = il == widget.secili;
                        return ListTile(
                          title: Text(ad),
                          selected: secili,
                          trailing: secili ? const Icon(Icons.check) : null,
                          onTap: () => Navigator.of(context).pop(il),
                        );
                      },
                    ),
            ),
          ],
        );
      }),
    );
  }
}
