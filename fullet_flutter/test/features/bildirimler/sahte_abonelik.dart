import 'dart:async';

import 'package:fullet_flutter/features/bildirimler/konu_aboneligi.dart';

/// Bellekte konu aboneliği. [hata] doluyken konu işlemleri düşer; [gecikmeli]
/// ise düşen abonelik yine de gerçekleşir (yanıtı gelmeyen istek).
class SahteAbonelik implements KonuAboneligi {
  final aboneler = <String>{};
  final istekler = <String>[];
  String kurulum = 'kurulum-1';
  Object? hata;
  bool gecikmeli = false;
  Completer<void>? bekle;

  @override
  Future<String> belirtec() async => kurulum;

  @override
  Future<void> abone(String konu) async {
    istekler.add('+$konu');
    await bekle?.future;
    if (hata == null || gecikmeli) aboneler.add(konu);
    if (hata case final hata?) throw hata;
  }

  @override
  Future<void> birak(String konu) async {
    istekler.add('-$konu');
    if (hata case final hata?) throw hata;
    aboneler.remove(konu);
  }
}
