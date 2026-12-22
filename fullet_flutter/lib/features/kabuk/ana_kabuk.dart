import 'package:flutter/material.dart';

import '../../screens/modern_map_screen.dart';
import '../fiyatlar/fiyatlar_ekrani.dart';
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
  /// Uygulama açılınca seçili olan ve geri tuşunun döndüğü sekme
  /// (PRD v2 karar 2).
  static const anaSekme = KabukSekmesi.fiyatlar;

  /// [openGarageOnStart]: araç formu açık gelsin. Form haritanın üstünde
  /// açıldığı için o durumda ilk sekme Harita'dır.
  AnaKabuk({super.key, bool openGarageOnStart = false})
      : harita = ModernMapScreen(openGarageOnStart: openGarageOnStart),
        ilkSekme = openGarageOnStart ? KabukSekmesi.harita : anaSekme;

  /// Harita sekmesine başka bir ekran koyar. [ModernMapScreen] testte
  /// kurulamıyor (Firebase, Supabase, Google Maps); kabuk testi onun yerine
  /// basit bir widget verir.
  @visibleForTesting
  const AnaKabuk.haritayla(
      {super.key, required this.harita, this.ilkSekme = anaSekme});

  final Widget harita;
  final KabukSekmesi ilkSekme;

  @override
  State<AnaKabuk> createState() => _AnaKabukState();
}

class _AnaKabukState extends State<AnaKabuk> {
  late KabukSekmesi _secili = widget.ilkSekme;

  /// En az bir kez açılan sekmeler. Harita kurulunca konum izni ister ve
  /// istasyonları indirir; kullanıcı ona geçmeden bunlar olmaz.
  late final _acilanlar = {widget.ilkSekme};

  void _sec(KabukSekmesi sekme) => setState(() {
        _secili = sekme;
        _acilanlar.add(sekme);
      });

  @override
  Widget build(BuildContext context) {
    // Geri tuşu önce ana sekmeye döner, oradan uygulamadan çıkar.
    return PopScope(
      canPop: _secili == AnaKabuk.anaSekme,
      onPopInvokedWithResult: (cikti, _) {
        if (!cikti) _sec(AnaKabuk.anaSekme);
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
        bottomNavigationBar: NavigationBar(
          selectedIndex: _secili.index,
          onDestinationSelected: (i) => _sec(KabukSekmesi.values[i]),
          destinations: [
            for (final sekme in KabukSekmesi.values)
              NavigationDestination(
                icon: Icon(sekme.ikon),
                selectedIcon: Icon(sekme.seciliIkon),
                label: sekme.etiket,
              ),
          ],
        ),
      ),
    );
  }

  Widget _icerik(KabukSekmesi sekme) => switch (sekme) {
        KabukSekmesi.fiyatlar => const FiyatlarEkrani(),
        KabukSekmesi.harita => widget.harita,
        KabukSekmesi.defter => const YerTutucuEkran(
            baslik: 'Defter',
            aciklama: 'Dolum kayıtların ve aylık harcama özetin burada olacak.',
          ),
      };
}
