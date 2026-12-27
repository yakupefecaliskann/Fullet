import 'dart:async';

import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../services/analytics_service.dart';
import '../../services/firebase_servisi.dart';
import '../../services/notification_service.dart';

/// Zam bildirimlerini uygulamaya bağlar: açıkken geleni gösterir ve [geldi]'yi,
/// dokunulanda [dokunuldu]'yu çağırır. Uygulama ömründe bir kez çağrılır.
Future<void> gelenBildirimleriDinle({
  required void Function() geldi,
  required void Function() dokunuldu,
}) async {
  if (!await FirebaseServisi.hazir()) return;

  FirebaseMessaging.onMessage.listen((mesaj) {
    final bildirim = mesaj.notification;
    if (bildirim == null) return;
    unawaited(NotificationService.zamBildirimiGoster(
      baslik: bildirim.title ?? 'Fullet',
      metin: bildirim.body ?? '',
      etiket: bildirim.android?.tag,
    ));
    geldi();
  });

  void firebasedenAcildi(RemoteMessage mesaj) {
    unawaited(AnalyticsService.logNotificationOpened(
        notificationId: 0, payload: '${mesaj.data['tur'] ?? ''}'));
    dokunuldu();
  }

  FirebaseMessaging.onMessageOpenedApp.listen(firebasedenAcildi);
  NotificationService.zamBildirimineDokunuldu = dokunuldu;

  final ilk = await FirebaseMessaging.instance.getInitialMessage();
  if (ilk != null) {
    if (await yeniMi(ilk)) firebasedenAcildi(ilk);
  } else if (await NotificationService.zamBildirimiyleAcildi()) {
    dokunuldu();
  }
}

/// Android, bildirimle açılmış uygulamayı "Son uygulamalar"dan yeniden kurunca
/// aynı bildirimi bir daha verir.
@visibleForTesting
Future<bool> yeniMi(RemoteMessage mesaj) async {
  const anahtar = 'sonAcilanBildirim';
  final tercihler = await SharedPreferences.getInstance();
  final kimlik = mesaj.messageId;
  if (kimlik == null) return true;
  if (kimlik == tercihler.getString(anahtar)) return false;
  await tercihler.setString(anahtar, kimlik);
  return true;
}
