import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../providers/tema_tercihi.dart';
import '../../services/app_heartbeat_service.dart';
import '../../theme/pano.dart';
import '../../utils/app_version.dart';

const _site = 'https://yakupefecaliskann.github.io/Fullet';

/// Görünüm, gizlilik ve iletişim. Bildirim ayarları bildirim merkezindedir.
class AyarlarEkrani extends StatelessWidget {
  const AyarlarEkrani({super.key});

  @override
  Widget build(BuildContext context) {
    final yazilar = Theme.of(context).textTheme;
    final tema = context.watch<TemaTercihi>();
    return Scaffold(
      appBar: AppBar(title: const Text('Ayarlar')),
      body: SafeArea(
          top: false,
          child: ListView(
            padding: const EdgeInsets.all(PanoOlcu.kenar),
            children: [
              Card(
                clipBehavior: Clip.antiAlias,
                child: RadioGroup<ThemeMode>(
                  groupValue: tema.mod,
                  onChanged: (mod) => tema.ayarla(mod!),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Padding(
                        padding: const EdgeInsets.fromLTRB(
                            PanoOlcu.kenar, 14, PanoOlcu.kenar, 4),
                        child: Semantics(
                          header: true,
                          child: Text('Görünüm', style: yazilar.titleSmall),
                        ),
                      ),
                      for (final (mod, ad) in const [
                        (ThemeMode.system, 'Telefonun teması'),
                        (ThemeMode.light, 'Açık'),
                        (ThemeMode.dark, 'Koyu'),
                      ])
                        RadioListTile(value: mod, title: Text(ad)),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 14),
              Card(
                clipBehavior: Clip.antiAlias,
                child: Column(
                  children: [
                    const _Baglanti(
                        'Gizlilik politikası', '$_site/privacy.html'),
                    const Divider(height: 1),
                    const _Baglanti('Kullanım koşulları', '$_site/terms.html'),
                    const Divider(height: 1),
                    const _Baglanti('Bize yaz', 'mailto:fulletapp@gmail.com'),
                    const Divider(height: 1),
                    ListTile(
                      title: const Text('Açık kaynak lisansları'),
                      onTap: () => showLicensePage(
                        context: context,
                        applicationName: 'Fullet',
                        applicationVersion: AppVersion.current,
                      ),
                    ),
                    const Divider(height: 1),
                    const _KurulumKimligi(),
                  ],
                ),
              ),
              const SizedBox(height: PanoOlcu.kenar),
              Text(
                'Fiyatlar markaların iller için bildirdiği fiyatlardan derlenir. '
                'Fullet hiçbir akaryakıt şirketine bağlı değildir.',
                style: yazilar.bodySmall,
              ),
              const SizedBox(height: PanoOlcu.bosluk),
              if (AppVersion.current case final surum?)
                Text('Sürüm $surum', style: yazilar.bodySmall),
            ],
          )),
    );
  }
}

/// Hesap olmadığı için veri silme talebi bu kimlikle eşlenir.
class _KurulumKimligi extends StatelessWidget {
  const _KurulumKimligi();

  @override
  Widget build(BuildContext context) => ListTile(
        title: const Text('Kurulum kimliği'),
        subtitle: const Text('Veri silme talebi için kopyala'),
        trailing: const Icon(Icons.copy, size: 18),
        onTap: () async {
          final mesajlar = ScaffoldMessenger.of(context);
          final kimlik = await AppHeartbeatService.installId();
          await Clipboard.setData(ClipboardData(text: kimlik));
          mesajlar.showSnackBar(
              const SnackBar(content: Text('Kurulum kimliği kopyalandı.')));
        },
      );
}

class _Baglanti extends StatelessWidget {
  const _Baglanti(this.ad, this.adres);

  final String ad;
  final String adres;

  @override
  Widget build(BuildContext context) => ListTile(
        title: Text(ad),
        trailing: const Icon(Icons.open_in_new, size: 18),
        onTap: () async {
          final mesajlar = ScaffoldMessenger.of(context);
          var acildi = false;
          try {
            acildi = await launchUrl(Uri.parse(adres),
                mode: LaunchMode.externalApplication);
          } on Exception {
            // Aşağıdaki mesaj iki durumu da karşılar.
          }
          if (!acildi) {
            mesajlar.showSnackBar(SnackBar(
                content:
                    Text('Açılamadı: ${adres.replaceFirst('mailto:', '')}')));
          }
        },
      );
}
