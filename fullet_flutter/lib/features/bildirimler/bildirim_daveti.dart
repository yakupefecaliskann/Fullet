import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../services/notification_service.dart';
import '../../theme/pano.dart';
import 'bildirim_denetleyicisi.dart';

/// Fiyatlar'daki kart: bildirimi bir kez önerir ya da iznin kaybolduğunu
/// ([BildirimDaveti.izinKayboldu]) söyler; kapatılabilir.
class BildirimDaveti extends StatelessWidget {
  const BildirimDaveti({super.key})
      : _baslik = 'Zam gelince haber verelim mi?',
        _metin = 'İlinde yakıtına zam ya da indirim gelince, bir de haberlerde '
            'beklenince bildirim göndeririz.',
        _kapat = _davetiKapat;

  const BildirimDaveti.izinKayboldu({super.key})
      : _baslik = 'Zam bildirimlerin gelmiyor',
        _metin = 'Telefonun Fullet için bildirim izni kapalı.',
        _kapat = _uyariyiKapat;

  final String _baslik;
  final String _metin;
  final Future<void> Function(BildirimDenetleyicisi) _kapat;

  static Future<void> _davetiKapat(BildirimDenetleyicisi d) => d.davetiKapat();
  static Future<void> _uyariyiKapat(BildirimDenetleyicisi d) =>
      d.izinUyarisiniKapat();

  @override
  Widget build(BuildContext context) => Card(
        child: Padding(
          padding: const EdgeInsets.all(PanoOlcu.kenar),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(_baslik, style: Theme.of(context).textTheme.titleMedium),
              const SizedBox(height: 4),
              Text(_metin, style: Theme.of(context).textTheme.bodyMedium),
              const SizedBox(height: 12),
              Wrap(
                spacing: PanoOlcu.bosluk,
                children: [
                  FilledButton(
                    onPressed: () => bildirimleriAc(context),
                    child: const Text('Bildirimleri aç'),
                  ),
                  TextButton(
                    onPressed: () =>
                        _kapat(context.read<BildirimDenetleyicisi>()),
                    child: const Text('Şimdi değil'),
                  ),
                ],
              ),
            ],
          ),
        ),
      );
}

/// Bildirimleri açar, gerekiyorsa izni ister. Android pencereyi artık
/// göstermiyorsa (iki kez reddedilmiş) telefon ayarlarına yönlendirir.
Future<void> bildirimleriAc(BuildContext context) async {
  final mesajlar = ScaffoldMessenger.of(context);
  if (await context.read<BildirimDenetleyicisi>().bildirimleriAc()) return;
  // Çift dokunuşta aynı uyarı arka arkaya iki kez çıkmasın.
  mesajlar
    ..removeCurrentSnackBar()
    ..showSnackBar(const SnackBar(
      content: Text('Bildirim izni kapalı. Telefon ayarlarından açabilirsin.'),
      action: SnackBarAction(
          label: 'Ayarlar', onPressed: NotificationService.ayarlariAc),
    ));
}
