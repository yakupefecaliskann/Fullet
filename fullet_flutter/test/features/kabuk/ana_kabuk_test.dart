import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/kabuk/ana_kabuk.dart';
import 'package:fullet_flutter/features/kabuk/harita_bagi.dart';
import 'package:fullet_flutter/theme/pano.dart';
import 'package:provider/provider.dart';

import '../../data/yayin/ornek_yayin.dart';
import '../../data/yayin/sahte_sunucu.dart';
import '../../destek/olaylar.dart';
import '../../destek/saglayicilar.dart';

/// Harita sekmesine HaritaEkrani yerine konan widget; kaç kez kurulduğunu
/// sayar.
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
  await tester.pumpWidget(await saglayicilarla(
    MaterialApp(theme: PanoTema.acik(), home: kabuk),
    istemci: SahteSunucu({'ozet.json': ornekOzet()}).istemci,
  ));
  await tester.pumpAndSettle();
}

Future<int Function()> _kur(WidgetTester tester) async {
  var kurulum = 0;
  await _pompala(
      tester, AnaKabuk(harita: _SahteHarita(kuruldu: () => kurulum++)));
  return () => kurulum;
}

Future<void> _gec(WidgetTester tester, KabukSekmesi sekme) async {
  await tester.tap(_cubukta(sekme.etiket));
  await tester.pumpAndSettle();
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
      await _gec(tester, sekme);
      _yalnizcaGorunen(sekme);
    }
    expect(kurulum(), 1);
  });

  testWidgets('sekme değişince ölçülür; seçili sekmeye dokunmak sayılmaz',
      (tester) async {
    final olaylar = olaylariIzle();
    await _kur(tester);
    await _gec(tester, KabukSekmesi.fiyatlar);
    await _gec(tester, KabukSekmesi.defter);
    await _gec(tester, KabukSekmesi.defter);
    expect(olaylar, ['tab_opened {tab: defter}']);
  });

  testWidgets('geri tuşu önce Fiyatlar\'a döner, oradan uygulamadan çıkar',
      (tester) async {
    await _kur(tester);
    await _gec(tester, KabukSekmesi.harita);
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

  testWidgets('geri tuşu haritada açık paneli kapatır, sekme değişmez',
      (tester) async {
    var panel = true;
    await _pompala(
      tester,
      AnaKabuk(
        harita: Builder(builder: (context) {
          context.read<HaritaBagi>().geri = () {
            final acikti = panel;
            panel = false;
            return acikti;
          };
          return const SizedBox.expand(child: Text('sahte harita'));
        }),
      ),
    );
    await _gec(tester, KabukSekmesi.harita);

    await tester.binding.handlePopRoute();
    await tester.pumpAndSettle();
    _yalnizcaGorunen(KabukSekmesi.harita);
    expect(panel, isFalse);
    await tester.binding.handlePopRoute();
    await tester.pumpAndSettle();
    _yalnizcaGorunen(KabukSekmesi.fiyatlar);

    // Panel açıkken başka sekmeye geçildiyse geri tuşu ona dokunmaz.
    await _gec(tester, KabukSekmesi.defter);
    panel = true;
    await tester.binding.handlePopRoute();
    await tester.pumpAndSettle();
    _yalnizcaGorunen(KabukSekmesi.fiyatlar);
    expect(panel, isTrue);
  });

  testWidgets('sürüş takibi başka sekmede Harita ikonunda görünür',
      (tester) async {
    late HaritaBagi bag;
    await _pompala(
      tester,
      AnaKabuk(
        harita: Builder(builder: (context) {
          bag = context.read<HaritaBagi>();
          return const SizedBox.expand();
        }),
      ),
    );
    await _gec(tester, KabukSekmesi.harita);
    bag.surusAcik.value = true;
    await _gec(tester, KabukSekmesi.defter);
    expect(find.bySemanticsLabel(RegExp('Sürüş takibi açık')), findsOneWidget);
    expect(tester.widget<Badge>(find.byType(Badge)).isLabelVisible, isTrue);

    bag.surusAcik.value = false;
    await tester.pump();
    expect(tester.widget<Badge>(find.byType(Badge)).isLabelVisible, isFalse);
  });

  testWidgets('harita başka sekme açıkken görünmediğini bilir', (tester) async {
    // myLocationEnabled buna bağlı: görünmeyen harita GPS çalıştırmaz.
    late bool gorunur;
    await _pompala(
      tester,
      AnaKabuk(
        harita: Builder(builder: (context) {
          gorunur = Visibility.of(context);
          return const SizedBox.expand();
        }),
      ),
    );
    await _gec(tester, KabukSekmesi.harita);
    expect(gorunur, isTrue);
    await _gec(tester, KabukSekmesi.defter);
    expect(gorunur, isFalse);
    await _gec(tester, KabukSekmesi.harita);
    expect(gorunur, isTrue);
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
      AnaKabuk(
        harita: Builder(builder: (context) {
          haritaninGorduguDolgu = MediaQuery.viewPaddingOf(context);
          return const SizedBox.expand(key: Key('harita'));
        }),
      ),
    );

    await _gec(tester, KabukSekmesi.harita);
    expect(haritaninGorduguDolgu.bottom, 0);
    final cubuk = find.byType(NavigationBar);
    expect(tester.getBottomLeft(find.byKey(const Key('harita'))).dy,
        tester.getTopLeft(cubuk).dy);
    expect(tester.getSize(cubuk).height, 68 + sistemCubugu);
  });
}
