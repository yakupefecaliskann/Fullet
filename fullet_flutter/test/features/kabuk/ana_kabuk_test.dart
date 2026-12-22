import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/data/defter/dolum_deposu.dart';
import 'package:fullet_flutter/data/yayin/yayin_deposu.dart';
import 'package:fullet_flutter/features/defter/defter_denetleyicisi.dart';
import 'package:fullet_flutter/features/fiyatlar/fiyatlar_denetleyicisi.dart';
import 'package:fullet_flutter/features/kabuk/ana_kabuk.dart';
import 'package:fullet_flutter/providers/user_preferences_provider.dart';
import 'package:fullet_flutter/theme/pano.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../data/yayin/ornek_yayin.dart';
import '../../data/yayin/sahte_sunucu.dart';

/// ModernMapScreen testte kurulamadığı için harita sekmesine konan widget;
/// kaç kez kurulduğunu sayar.
class _SahteHarita extends StatefulWidget {
  const _SahteHarita({required this.kuruldu});

  final VoidCallback kuruldu;

  @override
  State<_SahteHarita> createState() => _SahteHaritaState();
}

class _SahteHaritaState extends State<_SahteHarita> {
  @override
  void initState() {
    super.initState();
    widget.kuruldu();
  }

  @override
  Widget build(BuildContext context) =>
      const SizedBox.expand(key: Key('harita'), child: Text('sahte harita'));
}

/// Sekme seçiliyken ekranda görünmesi gereken metin.
String _icerikMetni(KabukSekmesi sekme) => switch (sekme) {
      KabukSekmesi.fiyatlar => 'Zam akışı',
      KabukSekmesi.harita => 'sahte harita',
      KabukSekmesi.defter => 'Henüz dolum yok',
    };

Finder _cubukta(String etiket) => find.descendant(
    of: find.byType(NavigationBar), matching: find.text(etiket));

Future<void> _pompala(WidgetTester tester, Widget kabuk) async {
  SharedPreferences.setMockInitialValues({});
  final prefs = await SharedPreferences.getInstance();
  await tester.pumpWidget(MultiProvider(
    providers: [
      ChangeNotifierProvider(create: (_) => UserPreferencesProvider()),
      ChangeNotifierProvider(
        create: (_) => FiyatlarDenetleyicisi(
          depo: YayinDeposu(
              istemci: SahteSunucu({'ozet.json': ornekOzet()}).istemci,
              tercihler: prefs,
              kok: ornekKok),
          tercihler: prefs,
        ),
      ),
      ChangeNotifierProvider(
          create: (_) => DefterDenetleyicisi(depo: DolumDeposu(prefs))),
    ],
    child: MaterialApp(theme: PanoTema.acik(), home: kabuk),
  ));
  await tester.pumpAndSettle();
}

Future<int Function()> _kur(WidgetTester tester,
    {KabukSekmesi ilkSekme = AnaKabuk.anaSekme}) async {
  var kurulum = 0;
  await _pompala(
      tester,
      AnaKabuk.haritayla(
          harita: _SahteHarita(kuruldu: () => kurulum++), ilkSekme: ilkSekme));
  return () => kurulum;
}

void _yalnizcaGorunen(KabukSekmesi sekme) {
  for (final diger in KabukSekmesi.values) {
    expect(find.text(_icerikMetni(diger)),
        diger == sekme ? findsOneWidget : findsNothing,
        reason: '${sekme.etiket} seçiliyken ${diger.etiket}');
  }
}

void main() {
  testWidgets('üç sekme bu sırayla görünür: Fiyatlar, Harita, Defter',
      (tester) async {
    await _kur(tester);

    expect(KabukSekmesi.values.map((s) => s.etiket),
        ['Fiyatlar', 'Harita', 'Defter']);
    final x = [
      for (final etiket in ['Fiyatlar', 'Harita', 'Defter'])
        tester.getCenter(_cubukta(etiket)).dx,
    ];
    expect(x[0] < x[1] && x[1] < x[2], isTrue, reason: 'konumlar: $x');
  });

  testWidgets('Fiyatlar ile açılır; harita ilk geçişte kurulur, bir daha değil',
      (tester) async {
    final kurulum = await _kur(tester);
    _yalnizcaGorunen(KabukSekmesi.fiyatlar);
    // Harita kurulunca konum izni ister: açılışta kurulmamalı.
    expect(kurulum(), 0);

    for (final sekme in [
      KabukSekmesi.harita,
      KabukSekmesi.defter,
      KabukSekmesi.fiyatlar,
      KabukSekmesi.harita,
    ]) {
      await tester.tap(_cubukta(sekme.etiket));
      await tester.pumpAndSettle();
      _yalnizcaGorunen(sekme);
    }
    expect(kurulum(), 1);
  });

  testWidgets('araç formu isteniyorsa Harita ile açılır', (tester) async {
    expect(AnaKabuk().ilkSekme, KabukSekmesi.fiyatlar);
    expect(AnaKabuk(openGarageOnStart: true).ilkSekme, KabukSekmesi.harita);
    final kurulum = await _kur(tester, ilkSekme: KabukSekmesi.harita);
    _yalnizcaGorunen(KabukSekmesi.harita);
    expect(kurulum(), 1);
  });

  testWidgets('geri tuşu önce Fiyatlar\'a döner, oradan uygulamadan çıkar',
      (tester) async {
    await _kur(tester, ilkSekme: KabukSekmesi.harita);
    final cikislar = <MethodCall>[];
    tester.binding.defaultBinaryMessenger
        .setMockMethodCallHandler(SystemChannels.platform, (cagri) async {
      if (cagri.method == 'SystemNavigator.pop') cikislar.add(cagri);
      return null;
    });
    addTearDown(() => tester.binding.defaultBinaryMessenger
        .setMockMethodCallHandler(SystemChannels.platform, null));

    await tester.binding.handlePopRoute();
    await tester.pumpAndSettle();
    _yalnizcaGorunen(KabukSekmesi.fiyatlar);
    expect(cikislar, isEmpty);
    await tester.binding.handlePopRoute();
    expect(cikislar, hasLength(1));
  });

  testWidgets(
      'harita gezinme çubuğunun üstünde biter ve alt dolgu almaz; '
      'sistem çubuğunun payını NavigationBar alır', (tester) async {
    tester.view.padding = const FakeViewPadding(bottom: 63);
    tester.view.viewPadding = const FakeViewPadding(bottom: 63);
    addTearDown(tester.view.reset);
    final sistemCubugu = 63 / tester.view.devicePixelRatio;

    late EdgeInsets haritaninGorduguDolgu;
    await _pompala(
      tester,
      AnaKabuk.haritayla(
        ilkSekme: KabukSekmesi.harita,
        harita: Builder(builder: (context) {
          haritaninGorduguDolgu = MediaQuery.viewPaddingOf(context);
          return const SizedBox.expand(key: Key('harita'));
        }),
      ),
    );

    expect(haritaninGorduguDolgu.bottom, 0);
    final cubuk = find.byType(NavigationBar);
    expect(tester.getBottomLeft(find.byKey(const Key('harita'))).dy,
        tester.getTopLeft(cubuk).dy);
    expect(tester.getSize(cubuk).height, 68 + sistemCubugu);
  });
}
