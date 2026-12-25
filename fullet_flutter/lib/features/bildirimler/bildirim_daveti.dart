import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../services/notification_service.dart';
import '../../theme/pano.dart';
import 'bildirim_denetleyicisi.dart';

/// Fiyatlar'daki kart: bildirimi bir kez önerir, kapatılabilir.
class BildirimDaveti extends StatelessWidget {
  const BildirimDaveti({super.key});

  @override
  Widget build(BuildContext context) => Card(
        child: Padding(
          padding: const EdgeInsets.all(PanoOlcu.kenar),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('Zam gelince haber verelim mi?',
                  style: Theme.of(context).textTheme.titleMedium),
              const SizedBox(height: 4),
              Text(
                'İlinde yakıtına zam ya da indirim gelince bildirim göndeririz.',
                style: Theme.of(context).textTheme.bodyMedium,
              ),
              const SizedBox(height: 12),
              Wrap(
                spacing: PanoOlcu.bosluk,
                children: [
                  FilledButton(
                    onPressed: () => bildirimleriAc(context),
                    child: const Text('Bildirimleri aç'),
                  ),
                  TextButton(
                    onPressed:
                        context.read<BildirimDenetleyicisi>().davetiKapat,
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
  mesajlar.showSnackBar(const SnackBar(
    content: Text('Bildirim izni kapalı. Telefon ayarlarından açabilirsin.'),
    action: SnackBarAction(
        label: 'Ayarlar', onPressed: NotificationService.ayarlariAc),
  ));
}
