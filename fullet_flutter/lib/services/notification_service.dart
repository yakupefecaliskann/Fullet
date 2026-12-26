import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';

import '../features/bildirimler/bildirim_konulari.dart';
import '../theme/pano.dart';
import '../utils/app_log.dart';
import 'analytics_service.dart';

/// Bildirim küçük ikonu (android/app/src/main/res/drawable/ic_stat_fullet.xml).
const bildirimIkonu = '@drawable/ic_stat_fullet';

class NotificationService {
  static final FlutterLocalNotificationsPlugin _plugin =
      FlutterLocalNotificationsPlugin();

  static Future<void> initialize() async {
    // Durum çubuğu ikonun yalnızca alfasını kullanır: renkli uygulama ikonu
    // düz beyaz bir kare olarak görünürdü. Uyarlanabilir ikon da küçük ikon
    // olmamalı (Android 8.0'da Sistem Arayüzü çökmesi bildirildi). Siluet
    // tool/ikon_uret.py'den.
    await _plugin.initialize(
      const InitializationSettings(
          android: AndroidInitializationSettings(bildirimIkonu)),
      onDidReceiveNotificationResponse: _onNotificationTap,
    );
    // Firebase bildirimi bu kanala düşer; kanal yoksa Android onu sessiz
    // "Çeşitli" kanalında gösterir.
    final android = _plugin.resolvePlatformSpecificImplementation<
        AndroidFlutterLocalNotificationsPlugin>();
    await android?.createNotificationChannel(const AndroidNotificationChannel(
      zamKanali,
      _zamKanaliAdi,
      description: _zamKanaliAciklamasi,
      importance: Importance.high,
    ));
    await _eskiHatirlaticilariSil(android);
  }

  /// 1.0.x'in kurduğu yakıt (1) ve garaj (2) hatırlatıcıları güncellemeden
  /// sonra da çalardı; kanalları da telefonun ayarlarında kalırdı. Temizlik
  /// düşerse uygulama yine açılır, sonraki açılışta yeniden denenir.
  static Future<void> _eskiHatirlaticilariSil(
      AndroidFlutterLocalNotificationsPlugin? android) async {
    try {
      for (final kimlik in const [1, 2]) {
        await _plugin.cancel(kimlik);
      }
      for (final kanal in const [
        'fuel_reminder',
        'garage_reminder',
        'price_alert',
      ]) {
        await android?.deleteNotificationChannel(kanal);
      }
    } catch (e) {
      appLog('Eski hatırlatıcılar silinemedi: $e');
    }
  }

  static const _zamKanaliAdi = 'Zam ve indirim';
  static const _zamKanaliAciklamasi =
      'Seçtiğin il ve yakıtlardaki fiyat değişimleri';

  /// Zam bildirimine dokunulunca çağrılır (bkz. gelen_bildirimler.dart).
  static void Function()? zamBildirimineDokunuldu;

  static const _zamYuku = 'zam_bildirimi';

  /// Uygulama açıkken gelen Firebase bildirimini Android göstermez; aynı
  /// kanalda ve etikette burada gösterilir.
  static Future<void> zamBildirimiGoster({
    required String baslik,
    required String metin,
    String? etiket,
  }) =>
      _plugin.show(
        0,
        baslik,
        metin,
        NotificationDetails(
          android: AndroidNotificationDetails(
            zamKanali,
            _zamKanaliAdi,
            channelDescription: _zamKanaliAciklamasi,
            importance: Importance.high,
            priority: Priority.high,
            icon: bildirimIkonu,
            color: PanoRenkleri.acik.marka,
            tag: etiket,
            // Uzun metin kesilmesin; bildirim açılınca bütünü okunur.
            styleInformation: BigTextStyleInformation(metin),
          ),
        ),
        payload: _zamYuku,
      );

  /// Uygulama, kapalıyken dokunulan bir zam bildirimiyle mi açıldı?
  static Future<bool> zamBildirimiyleAcildi() async {
    final acilis = await _plugin.getNotificationAppLaunchDetails();
    return (acilis?.didNotificationLaunchApp ?? false) &&
        acilis?.notificationResponse?.payload == _zamYuku;
  }

  static void _onNotificationTap(NotificationResponse response) {
    if (response.payload == _zamYuku) zamBildirimineDokunuldu?.call();
    AnalyticsService.logNotificationOpened(
      notificationId: response.id ?? 0,
      payload: response.payload ?? '',
    );
  }

  static Future<bool> requestPermission() async {
    final android = _plugin.resolvePlatformSpecificImplementation<
        AndroidFlutterLocalNotificationsPlugin>();
    final granted = await android?.requestNotificationsPermission();
    return granted ?? false;
  }

  /// Kullanıcı telefonun ayarlarından zam bildirimlerinin kanalını kapattı.
  static Future<bool> zamKanaliKapali() async {
    final android = _plugin.resolvePlatformSpecificImplementation<
        AndroidFlutterLocalNotificationsPlugin>();
    final kanallar = await android?.getNotificationChannels();
    return kanallar?.any((kanal) =>
            kanal.id == zamKanali && kanal.importance == Importance.none) ??
        false;
  }

  @visibleForTesting
  static const ayarKanali = MethodChannel('fullet/bildirim_ayarlari');

  /// Telefonun Fullet bildirimleri sayfasını açar (MainActivity.kt).
  static Future<void> ayarlariAc() async {
    try {
      await ayarKanali.invokeMethod<void>('ac');
    } on PlatformException catch (hata) {
      appLog('Bildirim ayarları açılamadı: $hata');
    }
  }

  static Future<bool> areNotificationsEnabled() async {
    final android = _plugin.resolvePlatformSpecificImplementation<
        AndroidFlutterLocalNotificationsPlugin>();
    return await android?.areNotificationsEnabled() ?? false;
  }
}
