import 'package:firebase_messaging/firebase_messaging.dart';

import '../../services/firebase_servisi.dart';

/// Bildirim konularına abonelik. İşlemler ağ ister; başarısız olursa atar.
abstract interface class KonuAboneligi {
  /// Bu kurulumu tanıtan belirteç. Değişirse (yeni telefon, yeniden kurulum)
  /// eski abonelikler bu kuruluma ait değildir.
  Future<String> belirtec();
  Future<void> abone(String konu);
  Future<void> birak(String konu);
}

class FirebaseKonuAboneligi implements KonuAboneligi {
  const FirebaseKonuAboneligi();

  /// Çevrimdışıyken Firebase isteği süresiz bekletir.
  static const _zamanAsimi = Duration(seconds: 15);

  @override
  Future<String> belirtec() async {
    final belirtec = await (await _firebase()).getToken().timeout(_zamanAsimi);
    return belirtec ?? (throw StateError('Firebase belirteç vermedi'));
  }

  @override
  Future<void> abone(String konu) async =>
      (await _firebase()).subscribeToTopic(konu).timeout(_zamanAsimi);

  @override
  Future<void> birak(String konu) async =>
      (await _firebase()).unsubscribeFromTopic(konu).timeout(_zamanAsimi);

  static Future<FirebaseMessaging> _firebase() async =>
      await FirebaseServisi.hazir()
          ? FirebaseMessaging.instance
          : throw StateError('Firebase kurulamadı');
}
