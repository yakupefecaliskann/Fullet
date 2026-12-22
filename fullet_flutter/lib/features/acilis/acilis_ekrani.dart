import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../providers/user_preferences_provider.dart';
import '../../services/analytics_service.dart';
import '../../theme/pano.dart';
import '../bildirimler/bildirim_denetleyicisi.dart';
import '../fiyatlar/fiyatlar_denetleyicisi.dart';
import '../fiyatlar/il_secici.dart';
import '../fiyatlar/yakit_secici.dart';
import '../kabuk/ana_kabuk.dart';
import 'ilk_acilis.dart';
import 'konumdan_il.dart';

/// Yalnızca ilk açılışta: il, yakıt ve bildirim tek ekranda. Hiçbiri zorunlu
/// değil; il seçilmezse Fiyatlar sorar (PRD v2 §3.5).
class AcilisEkrani extends StatefulWidget {
  const AcilisEkrani({super.key, this.ilBul = konumdanIl});

  final Future<String?> Function() ilBul;

  @override
  State<AcilisEkrani> createState() => _AcilisEkraniState();
}

class _AcilisEkraniState extends State<AcilisEkrani> {
  bool _bildirim = true;
  bool _ilAraniyor = false;
  bool _bitiyor = false;

  Future<void> _ilSec() async {
    final fiyatlar = context.read<FiyatlarDenetleyicisi>();
    final il = await ilSeciciyiAc(context, secili: fiyatlar.il);
    if (il != null) await fiyatlar.ilSec(il);
  }

  Future<void> _konumdanBul() async {
    final fiyatlar = context.read<FiyatlarDenetleyicisi>();
    final mesajlar = ScaffoldMessenger.of(context);
    setState(() => _ilAraniyor = true);
    final il = await widget.ilBul();
    if (!mounted) return;
    setState(() => _ilAraniyor = false);
    if (il == null) {
      mesajlar.showSnackBar(const SnackBar(
          content: Text('Konumun bulunamadı. İlini listeden seçebilirsin.')));
      return;
    }
    await fiyatlar.ilSec(il);
  }

  Future<void> _basla() async {
    setState(() => _bitiyor = true);
    final gezgin = Navigator.of(context);
    final yakit = context.read<UserPreferencesProvider>().selectedFuel;
    final bildirimler = context.read<BildirimDenetleyicisi>();
    await bildirimler.yakitlariSec({yakit});
    await bildirimler.gerceklesenSec(_bildirim);
    await bildirimler.beklenenSec(_bildirim);
    final tercihler = await SharedPreferences.getInstance();
    await tercihler.setBool(ilkAcilisAnahtari, true);
    if (_bildirim) {
      await bildirimler.izinIste();
    } else {
      // Kullanıcı az önce hayır dedi; Fiyatlar aynı soruyu yinelemesin.
      await bildirimler.davetiKapat();
    }
    await AnalyticsService.logOnboardingCompleted();
    if (!mounted) return;
    await gezgin.pushReplacement(
        MaterialPageRoute<void>(builder: (_) => const AnaKabuk()));
  }

  @override
  Widget build(BuildContext context) {
    final yazilar = Theme.of(context).textTheme;
    final il = context.watch<FiyatlarDenetleyicisi>().ilAdi;
    final yakitlar = context.watch<UserPreferencesProvider>();
    return Scaffold(
      body: SafeArea(
        child: Column(
          children: [
            Expanded(
              child: ListView(
                padding: const EdgeInsets.fromLTRB(
                    PanoOlcu.kenar, 32, PanoOlcu.kenar, PanoOlcu.kenar),
                children: [
                  Align(
                    alignment: Alignment.centerLeft,
                    child: ClipRRect(
                      borderRadius: BorderRadius.circular(PanoOlcu.kose),
                      child: Image.asset(
                          'assets/brand/fullet_play_icon_512.png',
                          width: 64,
                          height: 64,
                          excludeFromSemantics: true),
                    ),
                  ),
                  const SizedBox(height: PanoOlcu.kenar),
                  Text('İlindeki akaryakıt fiyatı, zam gelince haberi',
                      style: yazilar.headlineLarge),
                  const SizedBox(height: PanoOlcu.bosluk),
                  Text('Hesap açman gerekmez.', style: yazilar.bodyLarge),
                  const SizedBox(height: 32),
                  _Baslik('İlin'),
                  OutlinedButton(
                    onPressed: _ilSec,
                    child: Row(
                      children: [
                        Expanded(child: Text(il ?? 'Listeden seç')),
                        const Icon(Icons.expand_more),
                      ],
                    ),
                  ),
                  Align(
                    alignment: Alignment.centerLeft,
                    child: TextButton.icon(
                      onPressed: _ilAraniyor ? null : _konumdanBul,
                      icon: const Icon(Icons.my_location),
                      label: Text(
                          _ilAraniyor ? 'Konumun aranıyor' : 'Konumumdan bul'),
                    ),
                  ),
                  const SizedBox(height: PanoOlcu.kenar),
                  _Baslik('Yakıtın'),
                  YakitSecici(
                    secili: yakitlar.selectedFuel,
                    secildi: yakitlar.setSelectedFuel,
                  ),
                  const SizedBox(height: 24),
                  SwitchListTile(
                    contentPadding: EdgeInsets.zero,
                    title: const Text('Zam gelince haber ver'),
                    subtitle: const Text(
                        'İndirimleri ve beklenen zamları da bildiririz. '
                        'Telefon ayrıca izin sorar.'),
                    value: _bildirim,
                    onChanged: (acik) => setState(() => _bildirim = acik),
                  ),
                ],
              ),
            ),
            Padding(
              padding: const EdgeInsets.all(PanoOlcu.kenar),
              child: SizedBox(
                width: double.infinity,
                child: FilledButton(
                  onPressed: _bitiyor ? null : _basla,
                  child: const Text('Başla'),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _Baslik extends StatelessWidget {
  const _Baslik(this.metin);

  final String metin;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(bottom: PanoOlcu.bosluk),
        child: Semantics(
          header: true,
          child: Text(metin, style: Theme.of(context).textTheme.titleMedium),
        ),
      );
}
