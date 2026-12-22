import 'package:flutter/widgets.dart';

/// İstasyon panelini harita gövdesinin altına yerleştirir. Panel en fazla
/// gövde yüksekliği eksi durum çubuğu kadar uzar; üst kenarı ve tutamacı
/// küçük ekranda ya da büyük yazıda da ekranda kalır, sığmayan içerik panelin
/// içinde kayar. Doğrudan bir `Stack`'in çocuğu olmalı.
class IstasyonPaneliYeri extends StatelessWidget {
  final Widget child;

  const IstasyonPaneliYeri({super.key, required this.child});

  @override
  Widget build(BuildContext context) {
    return Positioned(
      top: MediaQuery.paddingOf(context).top,
      left: 0,
      right: 0,
      bottom: 0,
      // Panelin üstündeki boş alan dokunuşu yutmaz: Column yalnızca
      // çocuklarına dokunulursa isabet sayar, harita kaydırılabilir kalır.
      child: Column(
        mainAxisAlignment: MainAxisAlignment.end,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [Flexible(child: child)],
      ),
    );
  }
}
