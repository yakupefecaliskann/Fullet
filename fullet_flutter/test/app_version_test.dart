import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/utils/app_version.dart';
import 'package:package_info_plus/package_info_plus.dart';

void main() {
  test('sürüm okunamazsa boş kalır, atmaz; okununca saklanır', () async {
    TestWidgetsFlutterBinding.ensureInitialized();
    final kanallar =
        TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
    const kanal = MethodChannel('dev.fluttercommunity.plus/package_info');
    kanallar.setMockMethodCallHandler(
        kanal, (_) => throw PlatformException(code: 'yok'));
    addTearDown(() => kanallar.setMockMethodCallHandler(kanal, null));
    await AppVersion.init();
    expect(AppVersion.current, isNull);

    PackageInfo.setMockInitialValues(
        appName: 'Fullet',
        packageName: 'com.fullet.app',
        version: '1.1.0',
        buildNumber: '11',
        buildSignature: '');
    await AppVersion.init();
    expect(AppVersion.current, '1.1.0');
  });
}
