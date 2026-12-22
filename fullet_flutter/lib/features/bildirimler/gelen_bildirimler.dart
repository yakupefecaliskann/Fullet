import 'dart:async';

import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';

import '../../services/analytics_service.dart';
import '../../services/notification_service.dart';

/// Zam bildirimlerini uygulamaya bağlar: açıkken geleni gösterir ve [geldi]'yi,
/// dokunulanda [dokunuldu]'yu çağırır. Uygulama ömründe bir kez çağrılır.
Future<void> gelenBildirimleriDinle({
  required void Function() geldi,
  required void Function() dokunuldu,
}) async {
  // Firebase başlatılamadıysa (yapılandırma eksik) bildirim de yoktur.
  if (Firebase.apps.isEmpty) return;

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
        notificationId: 0, payload: '${mesaj.data['tur']}'));
    dokunuldu();
  }

  FirebaseMessaging.onMessageOpenedApp.listen(firebasedenAcildi);
  NotificationService.zamBildirimineDokunuldu = dokunuldu;

  final ilk = await FirebaseMessaging.instance.getInitialMessage();
  if (ilk != null) {
    firebasedenAcildi(ilk);
  } else if (await NotificationService.zamBildirimiyleAcildi()) {
    dokunuldu();
  }
}
