import 'dart:async';

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../data/yayin/yayin_modelleri.dart';
import '../../providers/user_preferences_provider.dart';
import '../../theme/pano.dart';
import '../../utils/app_log.dart';
import '../../utils/turkce_bicim.dart';
import '../fiyatlar/fiyatlar_denetleyicisi.dart';
import '../fiyatlar/zam_akisi.dart';

/// Haberler sekmesi: beklenen değişimler, gerçekleşenler ve kaynağı açılan
/// haber başlıkları. Verisi Fiyatlar ekranınınkiyle aynı özettir; onu açık
/// tutan ve yenileyen de odur.
class HaberlerEkrani extends StatefulWidget {
  const HaberlerEkrani({super.key, this.saat = DateTime.now});

  final DateTime Function() saat;

  @override
  State<HaberlerEkrani> createState() => _HaberlerEkraniState();
}

class _HaberlerEkraniState extends State<HaberlerEkrani> {
  static const _ilkDegisim = 5;
  static const _ilkBaslik = 10;

  /// Boşsa bütün yakıtlar.
  String? _yakit;
  bool _butunBasliklar = false;

  Future<void> _ac(Haber haber) async {
    try {
      if (await launchUrl(haber.link, mode: LaunchMode.externalApplication)) {
        return;
      }
    } on Object catch (hata) {
      appLog('Haber açılamadı: $hata');
    }
    if (!mounted) return;
    ScaffoldMessenger.of(context)
        .showSnackBar(const SnackBar(content: Text('Haber açılamadı.')));
  }

  bool _uyar(String yakit) => _yakit == null || _yakit == yakit;

  @override
  Widget build(BuildContext context) {
    final veri = context.watch<FiyatlarDenetleyicisi>();
    final yazilar = Theme.of(context).textTheme;
    final ozet = veri.ozet;
    return SafeArea(
      bottom: false,
      child: RefreshIndicator(
        onRefresh: veri.yenile,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.all(PanoOlcu.kenar),
          children: [
            Semantics(
              header: true,
              child: Text('Haberler', style: yazilar.headlineLarge),
            ),
            const SizedBox(height: 4),
            Text('Türkiye geneli zam ve indirimler', style: yazilar.bodyMedium),
            const SizedBox(height: 14),
            _Suzgec(
              secili: _yakit,
              secildi: (yakit) => setState(() => _yakit = yakit),
            ),
            if (veri.akisYenilenemedi) ...[
              const SizedBox(height: 14),
              Text(
                ozet == null
                    ? 'Haberler şu an okunamadı.'
                    : 'Haberler yenilenemedi, son okunan gösteriliyor.',
                style: yazilar.bodySmall,
              ),
            ],
            if (ozet != null)
              ..._bolumler(ozet)
            else if (!veri.akisYenilenemedi)
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 48),
                child: Center(
                  child: CircularProgressIndicator(
                      semanticsLabel: 'Haberler yükleniyor'),
                ),
              ),
          ],
        ),
      ),
    );
  }

  Iterable<Widget> _bolumler(YayinOzeti ozet) sync* {
    final beklenen = [
      for (final b in ozet.beklentiler)
        if (b.durum == BeklentiDurumu.beklenen && _uyar(b.yakit))
          ZamAkisiOgesi.beklenti(b),
    ];
    yield _Bolum(
      baslik: 'Beklenen',
      not: beklenen.isEmpty
          ? null
          : 'Haberlere dayanır, kesinleşmemiştir. Fiyatlar değişince '
              '"Gerçekleşen" bölümüne geçer.',
      bos: 'Şu an haberlerde beklenen bir zam ya da indirim yok.',
      satirlar: [for (final oge in beklenen) ZamAkisiSatiri(oge: oge)],
    );

    final degisimler = [
      for (final o in ozet.gosterilecekOlaylar)
        if (_uyar(o.yakit)) ZamAkisiOgesi.olay(o),
    ]..sort((a, b) => b.an.compareTo(a.an));
    yield _Bolum(
      baslik: 'Gerçekleşen',
      not: degisimler.isEmpty
          ? null
          : 'Haberden değil, markaların kendi fiyatlarından.',
      bos: 'Son iki haftada fiyat değişmedi.',
      satirlar: [
        for (final oge in degisimler.take(_ilkDegisim))
          ZamAkisiSatiri(oge: oge),
      ],
    );

    final haberler = [
      for (final h in ozet.haberler)
        // Yalnızca "akaryakıt" diyen haber bütün yakıtları ilgilendirir.
        if (h.yakitlar.isEmpty || _yakit == null || h.yakitlar.contains(_yakit))
          h,
    ];
    final gorunen =
        _butunBasliklar ? haberler : haberler.take(_ilkBaslik).toList();
    yield _Bolum(
      baslik: 'Haber başlıkları',
      not: haberler.isEmpty ? null : 'Dokununca haber kendi sitesinde açılır.',
      bos: 'Son bir haftada zam ya da indirim haberi yok.',
      satirlar: [
        for (final haber in gorunen)
          HaberSatiri(
            haber: haber,
            simdi: widget.saat(),
            ac: () => unawaited(_ac(haber)),
          ),
      ],
      alt: gorunen.length == haberler.length
          ? null
          : TextButton(
              onPressed: () => setState(() => _butunBasliklar = true),
              child: Text('${haberler.length} haberin tümünü göster'),
            ),
    );
  }
}

/// Bütün yakıtlar ya da biri.
class _Suzgec extends StatelessWidget {
  const _Suzgec({required this.secili, required this.secildi});

  final String? secili;
  final ValueChanged<String?> secildi;

  @override
  Widget build(BuildContext context) => Wrap(
        spacing: PanoOlcu.bosluk,
        children: [
          for (final yakit in [null, ...UserPreferencesProvider.supportedFuels])
            ChoiceChip(
              label: Text(yakit == null ? 'Tümü' : yakitAdi(yakit)),
              selected: secili == yakit,
              onSelected: (_) => secildi(yakit),
            ),
        ],
      );
}

class _Bolum extends StatelessWidget {
  const _Bolum({
    required this.baslik,
    required this.not,
    required this.bos,
    required this.satirlar,
    this.alt,
  });

  final String baslik;
  final String? not;

  /// Satır yokken yazılan cümle.
  final String bos;
  final List<Widget> satirlar;
  final Widget? alt;

  @override
  Widget build(BuildContext context) {
    final yazilar = Theme.of(context).textTheme;
    return Padding(
      padding: const EdgeInsets.only(top: 14),
      child: Card(
        child: Padding(
          padding: const EdgeInsets.all(PanoOlcu.kenar),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Semantics(
                header: true,
                child: Text(baslik, style: yazilar.titleLarge),
              ),
              const SizedBox(height: 4),
              Text(not ?? bos, style: yazilar.bodySmall),
              if (satirlar.isNotEmpty) const SizedBox(height: PanoOlcu.bosluk),
              for (final (i, satir) in satirlar.indexed) ...[
                if (i > 0) const Divider(height: 1),
                satir,
              ],
              if (alt case final alt?) alt,
            ],
          ),
        ),
      ),
    );
  }
}

class HaberSatiri extends StatelessWidget {
  const HaberSatiri({
    super.key,
    required this.haber,
    required this.simdi,
    required this.ac,
  });

  final Haber haber;
  final DateTime simdi;
  final VoidCallback ac;

  @override
  Widget build(BuildContext context) {
    final pano = context.pano;
    final yazilar = Theme.of(context).textTheme;
    final (ikon, renk) = switch (haber.yon) {
      Yon.zam => (Icons.trending_up_rounded, pano.zam),
      Yon.indirim => (Icons.trending_down_rounded, pano.indirim),
      null => (Icons.swap_vert_rounded, pano.soluk),
    };
    return MergeSemantics(
      child: Semantics(
        link: true,
        child: InkWell(
          onTap: ac,
          child: Padding(
            padding: const EdgeInsets.symmetric(vertical: 12),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                ExcludeSemantics(child: Icon(ikon, color: renk)),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(haber.baslik, style: yazilar.titleSmall),
                      const SizedBox(height: 4),
                      Text(
                        '${haber.kaynak} · ${onceMetni(haber.tarih, simdi)}',
                        style: yazilar.bodySmall,
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: PanoOlcu.bosluk),
                ExcludeSemantics(
                  child: Icon(Icons.open_in_new, size: 18, color: pano.soluk),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
