import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/services/notification_service.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  const kanal = MethodChannel('dexterous.com/flutter/local_notifications');
  final cagrilar = <MethodCall>[];

  void kur({bool iptalDuser = false}) {
    cagrilar.clear();
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(kanal, (cagri) async {
      cagrilar.add(cagri);
      if (iptalDuser && cagri.method == 'cancel') {
        throw PlatformException(code: 'error');
      }
      return cagri.method == 'initialize' ? true : null;
    });
  }

  tearDown(() => TestDefaultBinaryMessengerBinding
      .instance.defaultBinaryMessenger
      .setMockMethodCallHandler(kanal, null));

  test('1.0.x hatırlatıcıları ve kanalları silinir', () async {
    kur();
    await NotificationService.initialize();
    expect([
      for (final c in cagrilar)
        if (c.method == 'cancel') (c.arguments as Map)['id'],
    ], [
      1,
      2
    ]);
    expect([
      for (final c in cagrilar)
        if (c.method == 'deleteNotificationChannel') c.arguments,
    ], [
      'fuel_reminder',
      'garage_reminder',
      'price_alert'
    ]);
  });

  test('eski hatırlatıcı silinemezse uygulama yine açılır', () async {
    kur(iptalDuser: true);
    await NotificationService.initialize();
    expect(cagrilar.map((c) => c.method),
        containsAll(['createNotificationChannel', 'cancel']));
  });
}
