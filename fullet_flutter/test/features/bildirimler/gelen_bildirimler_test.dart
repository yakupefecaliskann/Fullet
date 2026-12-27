import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/bildirimler/gelen_bildirimler.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  test('uygulamayı açan bildirim bir kez işlenir', () async {
    SharedPreferences.setMockInitialValues({});
    Future<bool> yeni(String? kimlik) =>
        yeniMi(RemoteMessage(messageId: kimlik));
    expect(await yeni('a'), isTrue);
    expect(await yeni('a'), isFalse, reason: 'Android aynısını yeniden verdi');
    expect(await yeni('b'), isTrue);
    expect(await yeni(null), isTrue, reason: 'kimliksiz bildirim atlanmaz');
  });
}
