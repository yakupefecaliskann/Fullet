import 'dart:async';

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../data/yayin/yayin_deposu.dart';
import '../../data/yayin/yayin_modelleri.dart';
import '../../providers/user_preferences_provider.dart';
import '../../services/notification_service.dart';
import '../../theme/pano.dart';
import '../../utils/app_log.dart';
import '../../utils/turkce_bicim.dart';
import '../fiyatlar/fiyatlar_denetleyicisi.dart';
import 'bildirim_daveti.dart';
import 'bildirim_denetleyicisi.dart';

/// Bildirim merkezi: hangi zamların bildirileceği ve son bildirimler.
class BildirimlerEkrani extends StatefulWidget {
  const BildirimlerEkrani({super.key, this.saat = DateTime.now});

  final DateTime Function() saat;

  static const _rotaAdi = 'bildirimler';

  /// Ekran zaten en üstteyse üst üste ikincisi açılmaz, tazesi yerine geçer.
  /// Ekran kapanınca biter.
  static Future<void> ac(NavigatorState gezgin) {
    var acik = false;
    gezgin.popUntil((rota) {
      acik = rota.settings.name == _rotaAdi;
      return true;
    });
    final rota = MaterialPageRoute<void>(
      settings: const RouteSettings(name: _rotaAdi),
      builder: (_) => const BildirimlerEkrani(),
    );
    return acik ? gezgin.pushReplacement(rota) : gezgin.push(rota);
  }

  @override
  State<BildirimlerEkrani> createState() => _BildirimlerEkraniState();
}

class _BildirimlerEkraniState extends State<BildirimlerEkrani> {
  late BildirimAkisi? _akis = context.read<YayinDeposu>().onbellektekiAkis();
  bool _okunamadi = false;

  @override
  void initState() {
    super.initState();
    unawaited(_oku());
  }

  Future<void> _oku() async {
    final depo = context.read<YayinDeposu>();
    BildirimAkisi? gelen;
    try {
      gelen = await depo.akisiGetir();
    } on YayinOkumaHatasi catch (hata) {
      appLog('Bildirimler okunamadı: $hata');
    } on YayinBicimHatasi catch (hata) {
      appLog('Bildirimlerin biçimi beklenmedik: $hata');
    }
    if (!mounted) return;
    setState(() {
      _akis = gelen ?? _akis;
      _okunamadi = gelen == null;
    });
  }

  @override
  Widget build(BuildContext context) {
    final tercih = context.watch<BildirimDenetleyicisi>();
    final yazilar = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(title: const Text('Bildirimler')),
      body: SafeArea(
        top: false,
        child: RefreshIndicator(
          onRefresh: _oku,
          child: ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(
                PanoOlcu.kenar, 0, PanoOlcu.kenar, PanoOlcu.kenar),
            children: [
              if (tercih.izinli == false || tercih.kanalKapali) ...[
                _IzinKapali(yalnizcaKanal: tercih.kanalKapali),
                const SizedBox(height: 14),
              ],
              _Tercihler(tercih: tercih),
              if (tercih.esitlenemedi) ...[
                const SizedBox(height: PanoOlcu.bosluk),
                Semantics(
                  liveRegion: true,
                  child: Text(
                    'Seçimin henüz uygulanamadı. İnternetin açıkken uygulamaya '
                    'dönünce yeniden deneriz.',
                    style:
                        yazilar.bodySmall?.copyWith(color: context.pano.hata),
                  ),
                ),
              ],
              const SizedBox(height: 24),
              Semantics(
                header: true,
                child: Text('Son bildirimler', style: yazilar.titleLarge),
              ),
              const SizedBox(height: PanoOlcu.bosluk),
              ..._sonBildirimler(tercih.yakitlar),
            ],
          ),
        ),
      ),
    );
  }

  List<Widget> _sonBildirimler(Set<String> yakitlar) {
    final akis = _akis;
    final yazilar = Theme.of(context).textTheme;
    if (akis == null && !_okunamadi) {
      return const [
        Padding(
          padding: EdgeInsets.symmetric(vertical: 32),
          child: Center(
            child: CircularProgressIndicator(
                semanticsLabel: 'Bildirimler yükleniyor'),
          ),
        ),
      ];
    }
    final kayitlar = [
      for (final kayit in akis?.bildirimler ?? const <AkisKaydi>[])
        if (kayit.planlandi && yakitlar.contains(kayit.yakit)) kayit,
    ];
    return [
      if (_okunamadi)
        Padding(
          padding: const EdgeInsets.only(bottom: PanoOlcu.bosluk),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Semantics(
                liveRegion: true,
                child: Text(
                  akis == null
                      ? 'Bildirimler okunamadı.'
                      : 'Yenilenemedi, son okunan bildirimler gösteriliyor.',
                  style: yazilar.bodyMedium,
                ),
              ),
              TextButton(onPressed: _oku, child: const Text('Yeniden dene')),
            ],
          ),
        ),
      if (akis != null && kayitlar.isEmpty && yakitlar.isNotEmpty)
        Text('Seçtiğin yakıtlarda henüz bildirim yok.',
            style: yazilar.bodyMedium),
      if (kayitlar.isNotEmpty)
        Card(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              for (final (i, kayit) in kayitlar.indexed) ...[
                if (i > 0) const Divider(),
                _Bildirim(kayit: kayit, simdi: widget.saat()),
              ],
            ],
          ),
        ),
    ];
  }
}

class _IzinKapali extends StatelessWidget {
  const _IzinKapali({required this.yalnizcaKanal});

  /// Bildirim izni açık, yalnızca zam bildirimlerinin kanalı kapalı: onu izin
  /// penceresi değil, telefonun ayarları açar.
  final bool yalnizcaKanal;

  @override
  Widget build(BuildContext context) => Card(
        child: Padding(
          padding: const EdgeInsets.all(PanoOlcu.kenar),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Semantics(
                liveRegion: true,
                child: Text(
                  yalnizcaKanal
                      ? 'Telefonunda Fullet\'in "Zam ve indirim" bildirimleri '
                          'kapalı. Ayarlardan açmazsan bildirim gelmez.'
                      : 'Telefonun Fullet için bildirim izni kapalı. Açmazsan '
                          'ne seçersen seç bildirim gelmez.',
                  style: Theme.of(context).textTheme.bodyMedium,
                ),
              ),
              const SizedBox(height: 12),
              FilledButton(
                onPressed: yalnizcaKanal
                    ? NotificationService.ayarlariAc
                    : () => bildirimleriAc(context),
                child: Text(yalnizcaKanal ? 'Ayarları aç' : 'Bildirimleri aç'),
              ),
            ],
          ),
        ),
      );
}

class _Tercihler extends StatelessWidget {
  const _Tercihler({required this.tercih});

  final BildirimDenetleyicisi tercih;

  @override
  Widget build(BuildContext context) {
    final yazilar = Theme.of(context).textTheme;
    final il = context.watch<FiyatlarDenetleyicisi>().ilAdi;
    return Card(
      clipBehavior: Clip.antiAlias,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          SwitchListTile(
            title: const Text('Zam ya da indirim gelince'),
            subtitle: Text(il == null
                ? 'Fiyatlar ekranında ilini seçince başlar.'
                : "İlin: $il. Fiyatlar ekranından değiştirebilirsin."),
            value: tercih.gerceklesen,
            onChanged: tercih.gerceklesenSec,
          ),
          const Divider(),
          SwitchListTile(
            title: const Text('Zam ya da indirim beklenince'),
            subtitle: const Text(
                'En az üç haber kaynağı yazınca. Kesinleşmemiş haberdir.'),
            value: tercih.beklenen,
            onChanged: tercih.beklenenSec,
          ),
          const Divider(),
          Padding(
            padding: const EdgeInsets.all(PanoOlcu.kenar),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Semantics(
                  header: true,
                  child: Text('Yakıtlar', style: yazilar.titleSmall),
                ),
                const SizedBox(height: 4),
                Wrap(
                  spacing: PanoOlcu.bosluk,
                  children: [
                    for (final yakit in UserPreferencesProvider.supportedFuels)
                      FilterChip(
                        label: Text(yakitAdi(yakit)),
                        selected: tercih.yakitlar.contains(yakit),
                        onSelected: (secildi) => tercih.yakitlariSec({
                          ...tercih.yakitlar.where((y) => y != yakit),
                          if (secildi) yakit,
                        }),
                      ),
                  ],
                ),
                if (tercih.yakitlar.isEmpty)
                  Text('Yakıt seçmezsen bildirim gelmez.',
                      style: yazilar.bodySmall),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _Bildirim extends StatelessWidget {
  const _Bildirim({required this.kayit, required this.simdi});

  final AkisKaydi kayit;
  final DateTime simdi;

  @override
  Widget build(BuildContext context) {
    final yazilar = Theme.of(context).textTheme;
    return MergeSemantics(
      child: Padding(
        padding: const EdgeInsets.all(PanoOlcu.kenar),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(kayit.baslik, style: yazilar.titleSmall),
            const SizedBox(height: 2),
            Text(kayit.metin, style: yazilar.bodyMedium),
            const SizedBox(height: 2),
            Text('${gunMetni(kayit.karar)} · ${onceMetni(kayit.karar, simdi)}',
                style: yazilar.bodySmall),
          ],
        ),
      ),
    );
  }
}
