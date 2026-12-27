import 'dart:io';

import 'package:flutter_test/flutter_test.dart';

void main() {
  final manifest =
      File('android/app/src/main/AndroidManifest.xml').readAsStringSync();

  // Gizlilik politikası (admin_panel/public/privacy.html) ve Play veri
  // güvenliği formu bu ikisine dayanıyor.
  test('Firebase Analytics reklam kimliğine erişemez', () {
    for (final izin in [
      'com.google.android.gms.permission.AD_ID',
      'android.permission.ACCESS_ADSERVICES_AD_ID',
      'android.permission.ACCESS_ADSERVICES_ATTRIBUTION',
    ]) {
      expect(
          manifest, matches(RegExp('name="$izin"\\s+tools:node="remove"/>')));
    }
    expect(
        manifest,
        matches(RegExp('google_analytics_adid_collection_enabled"\\s+'
            'android:value="false"')));
  });

  test('bildirim kimliği kendiliğinden üretilmez', () {
    expect(
        manifest,
        matches(RegExp('firebase_messaging_auto_init_enabled"\\s+'
            'android:value="false"')));
  });
}
