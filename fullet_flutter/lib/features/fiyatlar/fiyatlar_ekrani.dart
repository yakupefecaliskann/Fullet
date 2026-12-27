import 'dart:async';

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../data/yayin/yayin_modelleri.dart';
import '../../providers/user_preferences_provider.dart';
import '../../theme/pano.dart';
import '../../utils/turkce_bicim.dart';
import '../ayarlar/ayarlar_ekrani.dart';
import '../bildirimler/bildirim_daveti.dart';
import '../bildirimler/bildirim_denetleyicisi.dart';
import '../bildirimler/bildirimler_ekrani.dart';
import 'fiyatlar_denetleyicisi.dart';
import 'il_fiyat_listesi.dart';
import 'il_secici.dart';
import 'yakit_secici.dart';
import 'zam_akisi.dart';

/// Açılış sekmesi: seçili ilde seçili yakıtın marka fiyatları ve zam akışı.
class FiyatlarEkrani extends StatefulWidget {
  const FiyatlarEkrani({super.key, this.saat = DateTime.now});

  final DateTime Function() saat;

  @override
  State<FiyatlarEkrani> createState() => _FiyatlarEkraniState();
}

class _FiyatlarEkraniState extends State<FiyatlarEkrani> {
  late final AppLifecycleListener _yasam;
  Timer? _dakika;

  @override
  void initState() {
    super.initState();
    _tazeTut();
    _yasam = AppLifecycleListener(
      onShow: () {
        setState(() {});
        _tazeTut();
      },
      onHide: () => _dakika?.cancel(),
    );
  }

  /// Uygulama görünürken her dakika "12 dk önce" metinlerini ilerletir ve
  /// veri eskidiyse yeniler; arka planda durur.
  void _tazeTut() {
    unawaited(_denetleyici.gerekirseYenile());
    _dakika?.cancel();
    _dakika = Timer.periodic(const Duration(minutes: 1), (_) {
      setState(() {});
      unawaited(_denetleyici.gerekirseYenile());
    });
  }

  FiyatlarDenetleyicisi get _denetleyici =>
      context.read<FiyatlarDenetleyicisi>();

  @override
  void dispose() {
    _dakika?.cancel();
    _yasam.dispose();
    super.dispose();
  }

  Future<void> _ilSec() async {
    final denetleyici = _denetleyici;
    final il = await ilSeciciyiAc(context, secili: denetleyici.il);
    if (il != null) await denetleyici.ilSec(il);
  }

  @override
  Widget build(BuildContext context) {
    final veri = context.watch<FiyatlarDenetleyicisi>();
    final tercihler = context.watch<UserPreferencesProvider>();
    final bildirimler = context.watch<BildirimDenetleyicisi>();
    final simdi = widget.saat();
    final ozet = veri.ozet;
    final fiyatlar =
        veri.fiyatlar?.yakitlar[tercihler.selectedFuel] ?? const [];
    return SafeArea(
      bottom: false,
      child: RefreshIndicator(
        onRefresh: veri.yenile,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.all(PanoOlcu.kenar),
          children: [
            Row(
              children: [
                Expanded(child: _IlBasligi(ad: veri.ilAdi, ac: _ilSec)),
                IconButton(
                  tooltip: 'Bildirimler',
                  icon: const Icon(Icons.notifications_outlined),
                  onPressed: () => BildirimlerEkrani.ac(Navigator.of(context)),
                ),
                IconButton(
                  tooltip: 'Ayarlar',
                  icon: const Icon(Icons.settings_outlined),
                  onPressed: () => Navigator.of(context).push(
                    MaterialPageRoute<void>(
                        builder: (_) => const AyarlarEkrani()),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 14),
            YakitSecici(
              secili: tercihler.selectedFuel,
              secildi: tercihler.setSelectedFuel,
            ),
            const SizedBox(height: 14),
            ..._uyarilar(veri, fiyatlar, simdi),
            if (veri.fiyatlar != null) ...[
              IlFiyatListesi(
                yakit: tercihler.selectedFuel,
                fiyatlar: fiyatlar,
                simdi: simdi,
              ),
              const SizedBox(height: PanoOlcu.bosluk),
              const _IlFiyatiNotu(),
            ] else
              _FiyatYok(veri: veri, ilSec: _ilSec),
            if (bildirimler.davetGoster || bildirimler.izinKayboldu) ...[
              const SizedBox(height: 14),
              bildirimler.izinKayboldu
                  ? const BildirimDaveti.izinKayboldu()
                  : const BildirimDaveti(),
            ],
            if (veri.akisYenilenemedi) ...[
              const SizedBox(height: 14),
              Text(
                ozet == null
                    ? 'Zam akışı şu an okunamadı.'
                    : 'Zam akışı yenilenemedi, son okunan gösteriliyor.',
                style: Theme.of(context).textTheme.bodySmall,
              ),
            ],
            if (ozet != null) ...[
              const SizedBox(height: 14),
              ZamAkisiKarti(ogeler: zamAkisiOgeleri(ozet)),
            ],
          ],
        ),
      ),
    );
  }

  Iterable<Widget> _uyarilar(FiyatlarDenetleyicisi veri,
      List<MarkaFiyati> fiyatlar, DateTime simdi) sync* {
    final enYeni = enYeniDogrulama(fiyatlar);
    final bayat = enYeni != null && !tazeMi(enYeni, simdi);
    final metin = [
      if (bayat)
        'Fiyatlar en son ${onceMetni(enYeni, simdi)} doğrulandı; değişmiş '
            'olabilir.',
      if (veri.yenilenemedi && veri.fiyatlar != null)
        'Yenilenemedi, son okunan fiyatlar gösteriliyor.',
    ].join(' ');
    if (metin.isEmpty) return;
    yield _Uyari(metin);
    yield const SizedBox(height: 14);
  }
}

/// Listedeki fiyatların en yeni doğrulama anı; hiçbirinde yoksa boş.
DateTime? enYeniDogrulama(List<MarkaFiyati> fiyatlar) =>
    fiyatlar.map((f) => f.sonDogrulama).nonNulls.fold(null,
        (enYeni, an) => enYeni == null || an.isAfter(enYeni) ? an : enYeni);

class _IlBasligi extends StatelessWidget {
  const _IlBasligi({required this.ad, required this.ac});

  final String? ad;
  final VoidCallback ac;

  @override
  Widget build(BuildContext context) => Semantics(
        button: true,
        header: true,
        hint: 'İli değiştir',
        child: InkWell(
          onTap: ac,
          borderRadius: BorderRadius.circular(PanoOlcu.koseKucuk),
          child: ConstrainedBox(
            constraints: const BoxConstraints(minHeight: PanoOlcu.dokunma),
            child: Row(
              children: [
                Flexible(
                  // Uzun il adı harften bölünmesin, sığana kadar küçülsün.
                  child: FittedBox(
                    fit: BoxFit.scaleDown,
                    alignment: Alignment.centerLeft,
                    child: Text(ad ?? 'İl seç',
                        style: Theme.of(context).textTheme.headlineLarge),
                  ),
                ),
                const SizedBox(width: 4),
                const Icon(Icons.expand_more),
              ],
            ),
          ),
        ),
      );
}

/// Fiyatların neden istasyon istasyon değil il düzeyinde olduğu.
class _IlFiyatiNotu extends StatelessWidget {
  const _IlFiyatiNotu();

  @override
  Widget build(BuildContext context) => Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          ExcludeSemantics(
            child: Icon(Icons.info_outline,
                size: MediaQuery.textScalerOf(context).scale(16),
                color: context.pano.soluk),
          ),
          const SizedBox(width: PanoOlcu.bosluk),
          Expanded(
            child: Text(
              'Markalar fiyatı il düzeyinde yayımlar; istasyonda birkaç kuruş '
              'farklı olabilir. Sıralama alfabetik.',
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ),
        ],
      );
}

class _Uyari extends StatelessWidget {
  const _Uyari(this.metin);

  final String metin;

  @override
  Widget build(BuildContext context) {
    final pano = context.pano;
    return Semantics(
      liveRegion: true,
      child: Container(
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
          color: pano.bolum,
          borderRadius: BorderRadius.circular(PanoOlcu.koseKucuk),
        ),
        child: Row(
          children: [
            ExcludeSemantics(
                child: Icon(Icons.warning_amber_rounded, color: pano.murekkep)),
            const SizedBox(width: 12),
            Expanded(
              child: Text(metin, style: Theme.of(context).textTheme.bodyMedium),
            ),
          ],
        ),
      ),
    );
  }
}

/// Gösterilecek fiyat yokken: il seçilmemiş, yükleniyor ya da okunamadı.
class _FiyatYok extends StatelessWidget {
  const _FiyatYok({required this.veri, required this.ilSec});

  final FiyatlarDenetleyicisi veri;
  final VoidCallback ilSec;

  @override
  Widget build(BuildContext context) {
    if (veri.il == null) {
      return _kart(
          context, 'Hangi ilin fiyatlarını görmek istersin?', 'İl seç', ilSec);
    }
    // Kendiliğinden yeniden denerken kart yerinde kalır, yalnızca düğmesi
    // bekler: ekran yanıp sönmesin.
    if (veri.yenilenemedi) {
      return _kart(
          context,
          'Fiyatlar şu an okunamadı. İnternetin açıksa biraz sonra yeniden '
              'dene.',
          'Yeniden dene',
          veri.yenileniyor ? null : veri.yenile);
    }
    return const Padding(
      padding: EdgeInsets.symmetric(vertical: 48),
      child: Center(
        child: CircularProgressIndicator(semanticsLabel: 'Fiyatlar yükleniyor'),
      ),
    );
  }

  Widget _kart(BuildContext context, String metin, String dugme,
          VoidCallback? bas) =>
      Card(
        child: Padding(
          padding: const EdgeInsets.all(PanoOlcu.kenar),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(metin, style: Theme.of(context).textTheme.bodyLarge),
              const SizedBox(height: PanoOlcu.kenar),
              FilledButton(onPressed: bas, child: Text(dugme)),
            ],
          ),
        ),
      );
}
