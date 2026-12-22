import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/kabuk/ana_kabuk.dart';
import 'package:fullet_flutter/theme/pano.dart';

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

const _fiyatlarMetni = 'İlindeki fiyatlar ve zam akışı burada olacak.';
const _defterMetni = 'Dolum kayıtların ve aylık harcama özetin burada olacak.';

/// Sekme seçiliyken ekranda görünmesi gereken metin.
String _icerikMetni(KabukSekmesi sekme) => switch (sekme) {
      KabukSekmesi.fiyatlar => _fiyatlarMetni,
      KabukSekmesi.harita => 'sahte harita',
      KabukSekmesi.defter => _defterMetni,
    };

Finder _cubukta(String etiket) => find.descendant(
    of: find.byType(NavigationBar), matching: find.text(etiket));

Future<int Function()> _kur(WidgetTester tester) async {
  var kurulum = 0;
  await tester.pumpWidget(MaterialApp(
    theme: PanoTema.acik(),
    home: AnaKabuk.haritayla(harita: _SahteHarita(kuruldu: () => kurulum++)),
  ));
  return () => kurulum;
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

  testWidgets('açılış sekmesi sabitten gelir', (tester) async {
    await _kur(tester);

    final cubuk = tester.widget<NavigationBar>(find.byType(NavigationBar));
    expect(cubuk.selectedIndex, AnaKabuk.acilisSekmesi.index);
    expect(find.text(_icerikMetni(AnaKabuk.acilisSekmesi)), findsOneWidget);
    // F3'te Fiyatlar ekranı yok; F4'te sabit Fiyatlar'a dönünce bu satır da
    // bilinçli olarak değişir (PRD v2 karar 2).
    expect(AnaKabuk.acilisSekmesi, KabukSekmesi.harita);
  });

  testWidgets('sekmeye dokununca içerik değişir, harita yeniden kurulmaz',
      (tester) async {
    final kurulum = await _kur(tester);
    expect(kurulum(), 1);

    for (final sekme in [
      KabukSekmesi.fiyatlar,
      KabukSekmesi.defter,
      KabukSekmesi.harita,
    ]) {
      await tester.tap(_cubukta(sekme.etiket));
      await tester.pumpAndSettle();
      for (final diger in KabukSekmesi.values) {
        expect(find.text(_icerikMetni(diger)),
            diger == sekme ? findsOneWidget : findsNothing,
            reason: '${sekme.etiket} seçiliyken ${diger.etiket}');
      }
    }
    expect(kurulum(), 1);
  });

  testWidgets(
      'harita gezinme çubuğunun üstünde biter ve alt dolgu almaz; '
      'sistem çubuğunun payını NavigationBar alır', (tester) async {
    tester.view.padding = const FakeViewPadding(bottom: 63);
    tester.view.viewPadding = const FakeViewPadding(bottom: 63);
    addTearDown(tester.view.reset);
    final sistemCubugu = 63 / tester.view.devicePixelRatio;

    late EdgeInsets haritaninGorduguDolgu;
    await tester.pumpWidget(MaterialApp(
      theme: PanoTema.acik(),
      home: AnaKabuk.haritayla(
        harita: Builder(builder: (context) {
          haritaninGorduguDolgu = MediaQuery.viewPaddingOf(context);
          return const SizedBox.expand(key: Key('harita'));
        }),
      ),
    ));

    expect(haritaninGorduguDolgu.bottom, 0);
    final cubuk = find.byType(NavigationBar);
    expect(tester.getBottomLeft(find.byKey(const Key('harita'))).dy,
        tester.getTopLeft(cubuk).dy);
    expect(tester.getSize(cubuk).height, 68 + sistemCubugu);
  });
}
