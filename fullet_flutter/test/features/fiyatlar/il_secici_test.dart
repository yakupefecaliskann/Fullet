import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/fiyatlar/il_secici.dart';
import 'package:fullet_flutter/features/fiyatlar/konumdan_il.dart';
import 'package:fullet_flutter/theme/pano.dart';

void main() {
  testWidgets('liste kapanırken gelen konum alttaki ekranı kapatmaz',
      (tester) async {
    final konum = Completer<KonumdanIlSonucu>();
    final gezgin = GlobalKey<NavigatorState>();
    await tester.pumpWidget(MaterialApp(
      navigatorKey: gezgin,
      theme: PanoTema.acik(),
      home: const Text('kök'),
    ));
    unawaited(gezgin.currentState!.push(MaterialPageRoute<void>(
        builder: (_) => const Scaffold(body: Text('alttaki ekran')))));
    await tester.pumpAndSettle();
    unawaited(showModalBottomSheet<String>(
      context: tester.element(find.text('alttaki ekran')),
      isScrollControlled: true,
      builder: (_) => IlSecici(ilBul: () => konum.future),
    ));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Konumumdan bul'));
    await tester.pump();

    gezgin.currentState!.pop();
    await tester.pump(const Duration(milliseconds: 50));
    expect(find.byType(IlSecici), findsOneWidget, reason: 'hâlâ kapanıyor');
    konum.complete((il: 'ANKARA', sorun: null));
    await tester.pumpAndSettle();
    expect(find.text('alttaki ekran'), findsOneWidget);
  });

  testWidgets('yatayda klavye açılınca sonuç görünür, yazılan yitmez',
      (tester) async {
    tester.view
      ..physicalSize = const Size(914, 411)
      ..devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    String? secilen;
    await tester.pumpWidget(MaterialApp(
      theme: PanoTema.acik(),
      home: Builder(
        builder: (context) => TextButton(
          onPressed: () async => secilen = await ilSeciciyiAc(context),
          child: const Text('aç'),
        ),
      ),
    ));
    await tester.tap(find.text('aç'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField), 'izm');
    tester.view.viewInsets = const FakeViewPadding(bottom: 262);
    await tester.pumpAndSettle();

    expect(tester.takeException(), isNull);
    expect(tester.testTextInput.isVisible, isTrue, reason: 'klavye kapanmadı');
    expect(find.text('izm'), findsOneWidget);
    expect(tester.getRect(find.text('İzmir')).bottom, lessThan(411 - 262));
    await tester.tap(find.text('İzmir'));
    await tester.pumpAndSettle();
    expect(secilen, 'IZMIR');
  });
}
