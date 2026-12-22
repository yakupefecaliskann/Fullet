import 'dart:io';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/defter/defter_dosyalari.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  const kanal = MethodChannel('miguelruivo.flutter.plugins.filepicker');
  const dosyalar = DefterDosyalari();
  final cagrilar = <MethodCall>[];

  void yanitla(Object? yanit) {
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(kanal, (cagri) async {
      cagrilar.add(cagri);
      return yanit;
    });
  }

  setUp(cagrilar.clear);
  tearDown(() => TestDefaultBinaryMessengerBinding
      .instance.defaultBinaryMessenger
      .setMockMethodCallHandler(kanal, null));

  test('kaydetme: ad ve içerik gider, vazgeçme ayırt edilir', () async {
    yanitla('/document/defter.csv');
    final icerik = Uint8List.fromList([1, 2]);
    expect(await dosyalar.kaydet('defter.csv', icerik), isTrue);
    expect(cagrilar.single.method, 'save');
    final bilgi = cagrilar.single.arguments as Map<Object?, Object?>;
    expect(bilgi['fileName'], 'defter.csv');
    expect(bilgi['bytes'], icerik);
    yanitla(null);
    expect(await dosyalar.kaydet('defter.csv', icerik), isFalse);
  });

  test('seçme: içerik okunur, vazgeçilirse boş, çok büyük dosya reddedilir',
      () async {
    final klasor = await Directory.systemTemp.createTemp('defter');
    addTearDown(() => klasor.delete(recursive: true));
    final dosya = File('${klasor.path}/defter.csv');
    await dosya.writeAsBytes([1, 2, 3]);
    Map<String, Object> secilen(int boyut) =>
        {'path': dosya.path, 'name': 'defter.csv', 'size': boyut};

    yanitla([secilen(3)]);
    expect(await dosyalar.sec(), [1, 2, 3]);
    yanitla(null);
    expect(await dosyalar.sec(), isNull);
    yanitla([secilen(DefterDosyalari.enBuyukBoyut + 1)]);
    await expectLater(dosyalar.sec(), throwsFormatException);
    // Boyutunu söylemeyen kaynak da bütünüyle belleğe okunmaz.
    yanitla([
      {'uri': 'content://bulut/defter.csv', 'name': 'defter.csv'}
    ]);
    await expectLater(dosyalar.sec(), throwsFormatException);
  });
}
