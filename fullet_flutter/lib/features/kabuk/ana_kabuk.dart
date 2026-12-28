import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../services/analytics_service.dart';
import '../../theme/pano.dart';
import '../defter/defter_ekrani.dart';
import '../fiyatlar/fiyatlar_ekrani.dart';
import '../haberler/haberler_ekrani.dart';
import '../harita/harita_ekrani.dart';
import 'harita_bagi.dart';

/// Alt gezinmedeki sekmeler; sıra çubuktaki sıradır (PRD v2 §3;
/// Haberler 28 Aralık 2026'da eklendi).
enum KabukSekmesi {
  fiyatlar(
      'Fiyatlar', Icons.local_gas_station_outlined, Icons.local_gas_station),
  haberler('Haberler', Icons.newspaper_outlined, Icons.newspaper),
  harita('Harita', Icons.map_outlined, Icons.map),
  defter('Defter', Icons.receipt_long_outlined, Icons.receipt_long);

  const KabukSekmesi(this.etiket, this.ikon, this.seciliIkon);

  final String etiket;
  final IconData ikon;
  final IconData seciliIkon;
}

/// Uygulamanın sekmeli kabuğu. Onboarding'den sonra açılan ilk ekran.
class AnaKabuk extends StatefulWidget {
  /// Uygulama açılınca seçili olan ve geri tuşunun döndüğü sekme
  /// (PRD v2 karar 2).
  static const anaSekme = KabukSekmesi.fiyatlar;

  /// [harita] yalnızca testte değişir: [HaritaEkrani] konum izni ister ve ağa
  /// çıkar.
  const AnaKabuk({super.key, this.harita = const HaritaEkrani()});

  final Widget harita;

  @override
  State<AnaKabuk> createState() => _AnaKabukState();
}

class _AnaKabukState extends State<AnaKabuk> {
  KabukSekmesi _secili = AnaKabuk.anaSekme;
  final _haritaBagi = HaritaBagi();

  /// En az bir kez açılan sekmeler. Harita kurulunca konum izni ister ve
  /// istasyonları indirir; kullanıcı ona geçmeden bunlar olmaz.
  final _acilanlar = {AnaKabuk.anaSekme};

  @override
  void dispose() {
    _haritaBagi.surusAcik.dispose();
    super.dispose();
  }

  void _sec(KabukSekmesi sekme) {
    if (sekme == _secili) return;
    unawaited(AnalyticsService.logTabOpened(sekme.name));
    setState(() {
      _secili = sekme;
      _acilanlar.add(sekme);
    });
  }

  /// Önce haritada açık olanı kapatır, sonra ana sekmeye döner; oradan
  /// uygulamadan çıkılır.
  void _geri() {
    final kapandi =
        _secili == KabukSekmesi.harita && (_haritaBagi.geri?.call() ?? false);
    if (!kapandi) _sec(AnaKabuk.anaSekme);
  }

  @override
  Widget build(BuildContext context) {
    return PopScope(
      canPop: _secili == AnaKabuk.anaSekme,
      onPopInvokedWithResult: (cikti, _) {
        if (!cikti) _geri();
      },
      child: Scaffold(
        // IndexedStack açılan sekmeleri ağaçta tutar: sekme değişince harita
        // (konum, indirilen istasyonlar, kamera) yeniden kurulmaz.
        body: IndexedStack(
          index: _secili.index,
          children: [
            for (final sekme in KabukSekmesi.values)
              _acilanlar.contains(sekme)
                  ? _icerik(sekme)
                  : const SizedBox.shrink(),
          ],
        ),
        // Çizgi: açık temada çubuk ile haritadaki panel aynı beyaz.
        bottomNavigationBar: DecoratedBox(
          position: DecorationPosition.foreground,
          decoration: BoxDecoration(
              border: Border(top: BorderSide(color: context.pano.cizgi))),
          child: NavigationBar(
            selectedIndex: _secili.index,
            onDestinationSelected: (i) => _sec(KabukSekmesi.values[i]),
            destinations: [
              for (final sekme in KabukSekmesi.values)
                NavigationDestination(
                  icon: sekme == KabukSekmesi.harita
                      ? _SurusRozeti(
                          acik: _haritaBagi.surusAcik, ikon: sekme.ikon)
                      : Icon(sekme.ikon),
                  selectedIcon: Icon(sekme.seciliIkon),
                  label: sekme.etiket,
                ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _icerik(KabukSekmesi sekme) => switch (sekme) {
        KabukSekmesi.fiyatlar => const FiyatlarEkrani(),
        KabukSekmesi.haberler => const HaberlerEkrani(),
        KabukSekmesi.harita =>
          Provider.value(value: _haritaBagi, child: widget.harita),
        KabukSekmesi.defter => const DefterEkrani(),
      };
}

/// Başka sekmedeyken Harita ikonunda nokta: sürüş takibi hâlâ açık.
class _SurusRozeti extends StatelessWidget {
  const _SurusRozeti({required this.acik, required this.ikon});

  final ValueListenable<bool> acik;
  final IconData ikon;

  @override
  Widget build(BuildContext context) => ValueListenableBuilder(
        valueListenable: acik,
        builder: (context, acik, _) => Badge(
          isLabelVisible: acik,
          backgroundColor: context.pano.marka,
          child: Icon(ikon, semanticLabel: acik ? 'Sürüş takibi açık' : null),
        ),
      );
}
