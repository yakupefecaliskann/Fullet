import 'package:firebase_messaging/firebase_messaging.dart';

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
    final belirtec =
        await FirebaseMessaging.instance.getToken().timeout(_zamanAsimi);
    return belirtec ?? (throw StateError('Firebase belirteç vermedi'));
  }

  @override
  Future<void> abone(String konu) =>
      FirebaseMessaging.instance.subscribeToTopic(konu).timeout(_zamanAsimi);

  @override
  Future<void> birak(String konu) => FirebaseMessaging.instance
      .unsubscribeFromTopic(konu)
      .timeout(_zamanAsimi);
}
