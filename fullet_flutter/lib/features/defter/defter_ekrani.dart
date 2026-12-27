import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../data/defter/dolum.dart';
import '../../data/defter/dolum_csv.dart';
import '../../theme/pano.dart';
import '../../utils/app_log.dart';
import '../../utils/turkce_bicim.dart';
import '../puan/puan_istegi.dart';
import 'defter_denetleyicisi.dart';
import 'defter_dosyalari.dart';
import 'dolum_formu.dart';
import 'dolum_satiri.dart';
import 'ozet_karti.dart';

/// Defter sekmesi: bu ayın özeti ve dolum kayıtları (PRD v2 §3.3).
class DefterEkrani extends StatefulWidget {
  const DefterEkrani({
    super.key,
    this.saat = DateTime.now,
    this.dosyalar = const DefterDosyalari(),
  });

  final DateTime Function() saat;
  final DefterDosyalari dosyalar;

  @override
  State<DefterEkrani> createState() => _DefterEkraniState();
}

class _DefterEkraniState extends State<DefterEkrani> {
  late final AppLifecycleListener _yasam;

  @override
  void initState() {
    super.initState();
    // Sekme ağaçta kalır: uygulama arka plandayken ay değişmiş olabilir.
    _yasam = AppLifecycleListener(onShow: () => setState(() {}));
  }

  @override
  void dispose() {
    _yasam.dispose();
    super.dispose();
  }

  DateTime get _bugun => turkiyeGunu(widget.saat());

  void _soyle(String metin, {SnackBarAction? eylem}) {
    if (!mounted) return;
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(
        content: Text(metin),
        action: eylem,
        duration: const Duration(seconds: 6),
        // Ekran okuyucuyla "Geri al"a 6 saniyede yetişilmez.
        persist: eylem != null && MediaQuery.accessibleNavigationOf(context),
      ));
  }

  Future<void> _formuAc([Dolum? duzenlenen]) async {
    final defter = context.read<DefterDenetleyicisi>();
    final puan = context.read<PuanIstegi>();
    final onceki = defter.dolumlar.length;
    // "Geri al" bildirimi formun Kaydet düğmesini kapatmasın.
    ScaffoldMessenger.of(context).removeCurrentSnackBar();
    final silinen = await dolumFormunuAc(context,
        duzenlenen: duzenlenen, saat: widget.saat);
    if (defter.dolumlar.length > onceki) unawaited(puan.uygunsaIste());
    if (silinen == null) return;
    _soyle(
      'Dolum silindi.',
      eylem: SnackBarAction(
        label: 'Geri al',
        onPressed: () async {
          if (!await defter.ekle(silinen)) {
            _soyle('Geri alınamadı: telefona yazılamadı.');
          }
        },
      ),
    );
  }

  Future<void> _kaydet(String uzanti, Uint8List icerik, String tur) async {
    final gun = _bugun.toIso8601String().substring(0, 10);
    try {
      final oldu = await widget.dosyalar
          .kaydet('fullet-defter-$gun.$uzanti', icerik, tur: tur);
      if (oldu) _soyle('Dosya kaydedildi.');
    } on Exception catch (hata) {
      appLog('Defter dosyası kaydedilemedi: $hata');
      _soyle('Dosya kaydedilemedi. Başka bir klasör seçip yeniden dene.');
    }
  }

  Future<void> _disaAktar() => _kaydet(
      'csv', csvYaz(context.read<DefterDenetleyicisi>().dolumlar), 'text/csv');

  Future<void> _geriYukle() async {
    final defter = context.read<DefterDenetleyicisi>();
    try {
      final icerik = await widget.dosyalar.sec();
      if (icerik == null) return;
      final (:dolumlar, :okunamayan) = csvOku(icerik, bugun: _bugun);
      if (dolumlar.isEmpty) {
        _soyle(okunamayan == 0
            ? 'Dosyada dolum yok.'
            : 'Dosyadaki $okunamayan satırın hiçbiri okunamadı. '
                'Defterin değişmedi.');
        return;
      }
      final eklenen = await defter.geriYukle(dolumlar);
      if (eklenen == null) {
        _soyle('Geri yüklenemedi: telefona yazılamadı. Defterin değişmedi.');
        return;
      }
      final zatenOlan = dolumlar.length - eklenen;
      _soyle([
        '$eklenen dolum eklendi.',
        if (zatenOlan > 0) '$zatenOlan dolum zaten vardı.',
        if (okunamayan > 0) '$okunamayan satır okunamadı.',
      ].join(' '));
    } on Exception catch (hata) {
      appLog('Defter yedeği okunamadı: $hata');
      _soyle("Dosya okunamadı. Fullet'ten dışa aktardığın CSV'yi seç. "
          'Defterin değişmedi.');
    }
  }

  @override
  Widget build(BuildContext context) {
    final defter = context.watch<DefterDenetleyicisi>();
    final dolumlar = defter.dolumlar;
    return SafeArea(
      bottom: false,
      child: ListView(
        padding: const EdgeInsets.all(PanoOlcu.kenar),
        children: [
          _Baslik(
            disaAktar: dolumlar.isEmpty ? null : _disaAktar,
            geriYukle: _geriYukle,
          ),
          const SizedBox(height: 14),
          if (defter.okunamayanVar) ...[
            _OkunamayanUyarisi(
              kaydet: () => _kaydet(
                  'txt', utf8.encode(defter.okunamayanMetni), 'text/plain'),
              tamam: defter.okunamayanlarGoruldu,
            ),
            const SizedBox(height: 14),
          ],
          if (dolumlar.isNotEmpty) ...[
            OzetKarti(dolumlar: dolumlar, bugun: _bugun),
            const SizedBox(height: 14),
            FilledButton.icon(
              onPressed: _formuAc,
              icon: const Icon(Icons.add),
              label: const Text('Dolum ekle'),
            ),
            ..._aylar(dolumlar),
          ] else if (defter.okundu)
            _BosDefter(ekle: _formuAc),
        ],
      ),
    );
  }

  /// Yeniden eskiye dolumlar, her ayın başında başlığı.
  Iterable<Widget> _aylar(List<Dolum> dolumlar) sync* {
    final aylar = <DateTime, List<Dolum>>{};
    for (final d in dolumlar) {
      (aylar[DateTime.utc(d.tarih.year, d.tarih.month)] ??= []).add(d);
    }
    for (final MapEntry(key: ay, value: ayinkiler) in aylar.entries) {
      yield AyBasligi(
          ay: ay, toplam: ayinkiler.fold(0, (toplam, d) => toplam + d.tutar));
      for (final d in ayinkiler) {
        yield DolumSatiri(dolum: d, ac: () => _formuAc(d));
      }
    }
  }
}

class _Baslik extends StatelessWidget {
  const _Baslik({required this.disaAktar, required this.geriYukle});

  /// Defter boşsa boş: dışa aktarılacak bir şey yok.
  final VoidCallback? disaAktar;
  final VoidCallback geriYukle;

  @override
  Widget build(BuildContext context) => Row(
        children: [
          Expanded(
            child: Semantics(
              header: true,
              child: Text('Defter',
                  style: Theme.of(context).textTheme.headlineLarge),
            ),
          ),
          PopupMenuButton<VoidCallback>(
            tooltip: 'Yedekleme',
            onSelected: (islem) => islem(),
            itemBuilder: (_) => [
              PopupMenuItem(
                value: disaAktar,
                enabled: disaAktar != null,
                child: const Text('Dışa aktar (CSV)'),
              ),
              PopupMenuItem(
                value: geriYukle,
                child: const Text('Yedekten geri yükle'),
              ),
            ],
          ),
        ],
      );
}

class _BosDefter extends StatelessWidget {
  const _BosDefter({required this.ekle});

  final VoidCallback ekle;

  @override
  Widget build(BuildContext context) {
    final yazilar = Theme.of(context).textTheme;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(PanoOlcu.kenar),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const ExcludeSemantics(
                child: Icon(Icons.receipt_long_outlined, size: 28)),
            const SizedBox(height: 10),
            Text('Henüz dolum yok', style: yazilar.titleLarge),
            const SizedBox(height: PanoOlcu.bosluk),
            Text(
              'Litreyi ya da tutarı gir; biliyorsak diğerini ilindeki '
              'fiyattan önerelim. '
              'Kayıtların telefonunda kalır, bize gönderilmez.',
              style: yazilar.bodyMedium?.copyWith(color: context.pano.soluk),
            ),
            const SizedBox(height: PanoOlcu.kenar),
            FilledButton(onPressed: ekle, child: const Text('Dolum ekle')),
          ],
        ),
      ),
    );
  }
}

/// Kaydın okunamayan bölümü silinmedi; kullanıcı ham hâlini alabilir.
class _OkunamayanUyarisi extends StatelessWidget {
  const _OkunamayanUyarisi({required this.kaydet, required this.tamam});

  final VoidCallback kaydet;
  final VoidCallback tamam;

  @override
  Widget build(BuildContext context) => Card(
        color: context.pano.bolum,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(
              PanoOlcu.kenar, PanoOlcu.kenar, PanoOlcu.kenar, 4),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Semantics(
                liveRegion: true,
                child: Text(
                  'Defterdeki bazı kayıtlar okunamadı. Silinmediler: ham hâlleri '
                  'telefonda duruyor, istersen dosyaya kaydedebilirsin.',
                  style: Theme.of(context).textTheme.bodyMedium,
                ),
              ),
              OverflowBar(
                overflowAlignment: OverflowBarAlignment.start,
                children: [
                  TextButton(
                      onPressed: kaydet, child: const Text('Dosyaya kaydet')),
                  TextButton(onPressed: tamam, child: const Text('Tamam')),
                ],
              ),
            ],
          ),
        ),
      );
}
