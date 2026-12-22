import 'package:flutter/material.dart';

import '../../theme/pano.dart';
import '../../utils/text_normalize.dart';
import '../../utils/turkce_bicim.dart';

/// İl listesini alt sayfada açar; seçilen ilin kimliğini döner, vazgeçilirse
/// boş. [iller]: il kimliği → Türkçe yazılışı.
Future<String?> ilSeciciyiAc(
  BuildContext context, {
  required Map<String, String> iller,
  String? secili,
}) =>
    showModalBottomSheet<String>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      useSafeArea: true,
      builder: (_) => IlSecici(iller: iller, secili: secili),
    );

class IlSecici extends StatefulWidget {
  const IlSecici({super.key, required this.iller, this.secili});

  final Map<String, String> iller;
  final String? secili;

  @override
  State<IlSecici> createState() => _IlSeciciState();
}

class _IlSeciciState extends State<IlSecici> {
  late final _sirali = widget.iller.entries.toList()
    ..sort((a, b) => turkceKarsilastir(a.value, b.value));
  String _aranan = '';

  @override
  Widget build(BuildContext context) {
    final aranan = normalizeTurkish(_aranan);
    final bulunan = [
      for (final il in _sirali)
        if (normalizeTurkish(il.value).contains(aranan)) il,
    ];
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(
                PanoOlcu.kenar, 0, PanoOlcu.kenar, PanoOlcu.bosluk),
            child: TextField(
              decoration: const InputDecoration(
                prefixIcon: Icon(Icons.search),
                hintText: 'İl ara',
              ),
              textInputAction: TextInputAction.search,
              onChanged: (metin) => setState(() => _aranan = metin),
            ),
          ),
          Expanded(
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
      ),
    );
  }
}
