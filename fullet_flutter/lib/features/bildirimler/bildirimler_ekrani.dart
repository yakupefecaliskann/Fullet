import 'dart:async';

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../data/yayin/yayin_deposu.dart';
import '../../data/yayin/yayin_modelleri.dart';
import '../../providers/user_preferences_provider.dart';
import '../../theme/pano.dart';
import '../../utils/app_log.dart';
import '../../utils/turkce_bicim.dart';
import '../fiyatlar/fiyatlar_denetleyicisi.dart';
import 'bildirim_daveti.dart';
import 'bildirim_denetleyicisi.dart';

/// Bildirim merkezi: hangi zamların bildirileceği ve son 30 günün duyuruları.
class BildirimlerEkrani extends StatefulWidget {
  const BildirimlerEkrani({super.key, this.saat = DateTime.now});

  final DateTime Function() saat;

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
      appLog('Duyurular okunamadı: $hata');
    } on YayinBicimHatasi catch (hata) {
      appLog('Duyuruların biçimi beklenmedik: $hata');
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
              if (tercih.izinli == false) ...[
                const _IzinKapali(),
                const SizedBox(height: 14),
              ],
              _Tercihler(tercih: tercih),
              if (tercih.esitlenemedi) ...[
                const SizedBox(height: PanoOlcu.bosluk),
                Text(
                  'Seçimin henüz uygulanamadı; internet gelince yeniden '
                  'deneyeceğiz.',
                  style: yazilar.bodySmall?.copyWith(color: context.pano.hata),
                ),
              ],
              const SizedBox(height: 24),
              Semantics(
                header: true,
                child:
                    Text('Son 30 günün duyuruları', style: yazilar.titleLarge),
              ),
              const SizedBox(height: PanoOlcu.bosluk),
              ..._duyurular(tercih.yakitlar),
            ],
          ),
        ),
      ),
    );
  }

  List<Widget> _duyurular(Set<String> yakitlar) {
    final akis = _akis;
    final yazilar = Theme.of(context).textTheme;
    if (akis == null && !_okunamadi) {
      return const [
        Padding(
          padding: EdgeInsets.symmetric(vertical: 32),
          child: Center(
            child: CircularProgressIndicator(
                semanticsLabel: 'Duyurular yükleniyor'),
          ),
        ),
      ];
    }
    final kayitlar = [
      for (final kayit in akis?.bildirimler ?? const <AkisKaydi>[])
        if (yakitlar.contains(kayit.yakit)) kayit,
    ];
    return [
      if (_okunamadi)
        Padding(
          padding: const EdgeInsets.only(bottom: PanoOlcu.bosluk),
          child: Text(
            akis == null
                ? 'Duyurular okunamadı. Aşağı çekip yeniden dene.'
                : 'Yenilenemedi, son okunan duyurular gösteriliyor.',
            style: yazilar.bodyMedium,
          ),
        ),
      if (akis != null && kayitlar.isEmpty)
        Text('Seçtiğin yakıtlarda duyuru yok.', style: yazilar.bodyMedium),
      if (kayitlar.isNotEmpty)
        Card(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              for (final (i, kayit) in kayitlar.indexed) ...[
                if (i > 0) const Divider(),
                _Duyuru(kayit: kayit, simdi: widget.saat()),
              ],
            ],
          ),
        ),
    ];
  }
}

class _IzinKapali extends StatelessWidget {
  const _IzinKapali();

  @override
  Widget build(BuildContext context) => Card(
        child: Padding(
          padding: const EdgeInsets.all(PanoOlcu.kenar),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                'Telefonun Fullet için bildirim izni kapalı. Açmazsan '
                'aşağıdaki seçimler bildirim göndermez.',
                style: Theme.of(context).textTheme.bodyMedium,
              ),
              const SizedBox(height: 12),
              FilledButton(
                onPressed: () => bildirimIzniIste(context),
                child: const Text('Bildirimleri aç'),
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
                Text('Yakıtlar', style: yazilar.titleSmall),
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

class _Duyuru extends StatelessWidget {
  const _Duyuru({required this.kayit, required this.simdi});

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
