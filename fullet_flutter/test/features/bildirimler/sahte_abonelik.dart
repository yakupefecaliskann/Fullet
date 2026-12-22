import 'dart:async';

import 'package:fullet_flutter/features/bildirimler/konu_aboneligi.dart';

/// Bellekte konu aboneliği. [hata] doluyken konu işlemleri düşer; [gecikmeli]
/// ise düşen istek Firebase'in kuyruğundaki gibi bekler, [agGeldi] uygular.
class SahteAbonelik implements KonuAboneligi {
  final aboneler = <String>{};
  final istekler = <String>[];
  String kurulum = 'kurulum-1';
  Object? hata;
  bool gecikmeli = false;
  Completer<void>? bekle;
  Completer<void>? belirtecBekle;
  int belirtecIstegi = 0;
  final _kuyruk = <void Function()>[];

  void agGeldi() {
    hata = null;
    for (final is_ in _kuyruk) {
      is_();
    }
    _kuyruk.clear();
  }

  @override
  Future<String> belirtec() async {
    belirtecIstegi++;
    await belirtecBekle?.future;
    return kurulum;
  }

  @override
  Future<void> abone(String konu) async {
    istekler.add('+$konu');
    await bekle?.future;
    _uygula(() => aboneler.add(konu));
  }

  @override
  Future<void> birak(String konu) async {
    istekler.add('-$konu');
    _uygula(() => aboneler.remove(konu));
  }

  void _uygula(void Function() is_) {
    if (hata case final hata?) {
      if (gecikmeli) _kuyruk.add(is_);
      throw hata;
    }
    is_();
  }
}
