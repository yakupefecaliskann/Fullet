import 'dart:async';

import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_crashlytics/firebase_crashlytics.dart';
import 'package:flutter/foundation.dart';

import '../firebase_options.dart';
import '../utils/app_log.dart';

/// Firebase'in tek kuruluşu. İlk kare bunu beklemez: fiyat ekranı Firebase
/// kullanmaz, kuruluşu da düşük donanımlı telefonda yüzlerce milisaniye sürer.
/// Kullanan her yer önce [hazir]'ı bekler.
abstract final class FirebaseServisi {
  static Future<bool>? _kurulus;

  /// İlk çağrı kurar. Yapılandırma eksikse ya da kuruluş düşerse `false`:
  /// uygulama ölçümsüz ve bildirimsiz çalışır.
  static Future<bool> hazir() => _kurulus ??= _kur();

  static Future<bool> _kur() async {
    try {
      await Firebase.initializeApp(
          options: DefaultFirebaseOptions.currentPlatform);
      return true;
    } catch (hata) {
      appLog('Firebase kurulamadı: $hata');
      return false;
    }
  }

  /// Yakalanmamış hataları Crashlytics'e yollar; Firebase daha kurulmadan
  /// atılan hata kuruluşu bekler, kaybolmaz.
  static void hatalariBildir() {
    FlutterError.onError = (ayrinti) => unawaited(_kaydet(
          (c) => c.recordFlutterFatalError(ayrinti),
          yoksa: () => FlutterError.presentError(ayrinti),
        ));
    // `FlutterError.onError` yalnızca widget ağacındaki hataları yakalar;
    // Future zincirlerinde ve platform kanallarında olanlar buraya düşer.
    PlatformDispatcher.instance.onError = (hata, iz) {
      unawaited(_kaydet(
        (c) => c.recordError(hata, iz, fatal: true),
        yoksa: () => appLog('Yakalanmamış hata: $hata\n$iz'),
      ));
      return true;
    };
  }

  static Future<void> _kaydet(
    Future<void> Function(FirebaseCrashlytics) crashlytics, {
    required void Function() yoksa,
  }) async {
    if (!await hazir()) return yoksa();
    try {
      await crashlytics(FirebaseCrashlytics.instance);
    } catch (hata) {
      // Dışarı atılırsa yeniden buraya düşer.
      appLog('Hata Crashlytics\'e yazılamadı: $hata');
    }
  }
}
