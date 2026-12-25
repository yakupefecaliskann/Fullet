import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/providers/tema_tercihi.dart';
import 'package:fullet_flutter/theme/pano.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

Future<TemaTercihi> _yukle(Map<String, Object> kayit) {
  SharedPreferences.setMockInitialValues(kayit);
  return TemaTercihi.yukle();
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('açılış ekranı açılışta ve her seçimde haberdar edilir', () async {
    final gidenler = <Object?>[];
    final mesajci =
        TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
    mesajci.setMockMethodCallHandler(TemaTercihi.kanal, (cagri) async {
      gidenler.add(cagri.arguments);
      if (cagri.arguments == 'light') throw PlatformException(code: 'hata');
      return null;
    });
    addTearDown(
        () => mesajci.setMockMethodCallHandler(TemaTercihi.kanal, null));

    final tercih = await _yukle({TemaTercihi.anahtar: true});
    await tercih.ayarla(ThemeMode.light);
    await tercih.ayarla(ThemeMode.system);
    await pumpEventQueue();
    expect(gidenler, ['dark', 'light', 'system']);
  });

  test('1.0.x kaydını okur: yok telefon, true koyu, false açık, bozuk telefon',
      () async {
    expect((await _yukle({})).mod, ThemeMode.system);
    expect((await _yukle({TemaTercihi.anahtar: true})).mod, ThemeMode.dark);
    expect((await _yukle({TemaTercihi.anahtar: false})).mod, ThemeMode.light);
    expect((await _yukle({TemaTercihi.anahtar: 'koyu'})).mod, ThemeMode.system);
  });

  test('seçimi kaydeder; telefona dönüş kaydı siler', () async {
    final tercih = await _yukle({});
    var bildirim = 0;
    tercih.addListener(() => bildirim++);
    final depo = await SharedPreferences.getInstance();

    await tercih.ayarla(ThemeMode.dark);
    expect(depo.getBool(TemaTercihi.anahtar), isTrue);
    await tercih.ayarla(ThemeMode.light);
    expect(depo.getBool(TemaTercihi.anahtar), isFalse);
    await tercih.ayarla(ThemeMode.light);
    await tercih.ayarla(ThemeMode.system);
    expect(depo.containsKey(TemaTercihi.anahtar), isFalse);
    expect(bildirim, 3);
  });

  testWidgets(
      'elle seçim telefonun temasını geçersiz kılar ve bütün uygulamaya uygulanır',
      (tester) async {
    tester.platformDispatcher.platformBrightnessTestValue = Brightness.light;
    addTearDown(tester.platformDispatcher.clearPlatformBrightnessTestValue);
    final tercih = await _yukle({TemaTercihi.anahtar: true});
    late BuildContext icerik;
    await tester.pumpWidget(ChangeNotifierProvider.value(
      value: tercih,
      child: Builder(
        builder: (context) => MaterialApp(
          theme: PanoTema.acik(),
          darkTheme: PanoTema.koyu(),
          themeMode: context.watch<TemaTercihi>().mod,
          home: Builder(builder: (c) {
            icerik = c;
            return const SizedBox();
          }),
        ),
      ),
    ));
    expect(Theme.of(icerik).brightness, Brightness.dark);
    expect(icerik.pano.zemin, PanoRenkleri.koyu.zemin);

    await tercih.ayarla(ThemeMode.system);
    await tester.pumpAndSettle();
    expect(Theme.of(icerik).brightness, Brightness.light);
  });
}
