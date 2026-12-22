import 'package:flutter/material.dart';

import '../../screens/modern_map_screen.dart';
import 'yer_tutucu_ekran.dart';

/// Alt gezinmedeki sekmeler; sıra çubuktaki sıradır (PRD v2 §3:
/// Fiyatlar · Harita · Defter).
enum KabukSekmesi {
  fiyatlar(
      'Fiyatlar', Icons.local_gas_station_outlined, Icons.local_gas_station),
  harita('Harita', Icons.map_outlined, Icons.map),
  defter('Defter', Icons.receipt_long_outlined, Icons.receipt_long);

  const KabukSekmesi(this.etiket, this.ikon, this.seciliIkon);

  final String etiket;
  final IconData ikon;
  final IconData seciliIkon;
}

/// Uygulamanın üç sekmeli kabuğu. Onboarding'den sonra açılan ilk ekran.
class AnaKabuk extends StatefulWidget {
  /// Uygulama açılınca seçili olan sekme.
  ///
  /// F4'te Fiyatlar ekranı hazır olunca Fiyatlar'a döner (PRD v2 karar 2).
  /// O zamana kadar Fiyatlar yalnızca yer tutucu; uygulama her adımda
  /// kullanılabilir kalsın diye açılış Harita.
  static const acilisSekmesi = KabukSekmesi.harita;

  /// Harita sekmesinde [ModernMapScreen]; [openGarageOnStart] ona geçer.
  AnaKabuk({super.key, bool openGarageOnStart = false})
      : harita = ModernMapScreen(openGarageOnStart: openGarageOnStart);

  /// Harita sekmesine başka bir ekran koyar. [ModernMapScreen] testte
  /// kurulamıyor (Firebase, Supabase, Google Maps); kabuk testi onun yerine
  /// basit bir widget verir.
  @visibleForTesting
  const AnaKabuk.haritayla({super.key, required this.harita});

  final Widget harita;

  @override
  State<AnaKabuk> createState() => _AnaKabukState();
}

class _AnaKabukState extends State<AnaKabuk> {
  KabukSekmesi _secili = AnaKabuk.acilisSekmesi;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      // IndexedStack bütün sekmeleri ağaçta tutar: sekme değişince harita
      // (konum, indirilen istasyonlar, kamera) yeniden kurulmaz.
      body: IndexedStack(
        index: _secili.index,
        children: [
          for (final sekme in KabukSekmesi.values) _icerik(sekme),
        ],
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _secili.index,
        onDestinationSelected: (i) =>
            setState(() => _secili = KabukSekmesi.values[i]),
        destinations: [
          for (final sekme in KabukSekmesi.values)
            NavigationDestination(
              icon: Icon(sekme.ikon),
              selectedIcon: Icon(sekme.seciliIkon),
              label: sekme.etiket,
            ),
        ],
      ),
    );
  }

  Widget _icerik(KabukSekmesi sekme) => switch (sekme) {
        KabukSekmesi.fiyatlar => const YerTutucuEkran(
            baslik: 'Fiyatlar',
            aciklama: 'İlindeki fiyatlar ve zam akışı burada olacak.',
          ),
        KabukSekmesi.harita => widget.harita,
        KabukSekmesi.defter => const YerTutucuEkran(
            baslik: 'Defter',
            aciklama: 'Dolum kayıtların ve aylık harcama özetin burada olacak.',
          ),
      };
}
