import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/fiyatlar/konumdan_bul.dart';
import 'package:fullet_flutter/features/fiyatlar/konumdan_il.dart';
import 'package:fullet_flutter/theme/pano.dart';
import 'package:geolocator/geolocator.dart';

import '../../destek/sahte_konum_servisi.dart';

Future<List<String>> _bas(WidgetTester tester,
    {required KonumdanIlSonucu sonuc}) async {
  final bulunan = <String>[];
  await tester.pumpWidget(MaterialApp(
    theme: PanoTema.acik(),
    home: Scaffold(
      body: KonumdanBul(
        key: UniqueKey(),
        bulundu: bulunan.add,
        ilBul: () async => sonuc,
      ),
    ),
  ));
  await tester.tap(find.text('Konumumdan bul'));
  await tester.pump();
  return bulunan;
}

void main() {
  testWidgets('bulunan il bildirilir', (tester) async {
    expect(await _bas(tester, sonuc: (il: 'IZMIR', sorun: null)), ['IZMIR']);
    expect(find.textContaining('listeden'), findsNothing);
  });

  testWidgets('bulunamazsa nedeni ve listenin yolu yazar', (tester) async {
    for (final sorun in KonumdanIlSorunu.values) {
      expect(await _bas(tester, sonuc: (il: null, sorun: sorun)), isEmpty);
      expect(find.text('${sorun.metin} İlini listeden seçebilirsin.'),
          findsOneWidget);
    }
  });

  test('konum eklentisi hata atarsa "bulunamadı" denir', () async {
    SahteKonumServisi.kur().bozuk = true;
    expect(await konumdanIl(), (il: null, sorun: KonumdanIlSorunu.konumYok));
  });

  testWidgets('yalnızca telefonda açılacak ayar varsa düğmesi çıkar',
      (tester) async {
    final telefon = SahteKonumServisi.kur();
    for (final sorun in KonumdanIlSorunu.values) {
      telefon.acilanlar.clear();
      await _bas(tester, sonuc: (il: null, sorun: sorun));
      final (etiket, ayar) = switch (sorun) {
        KonumdanIlSorunu.servisKapali => ('Konumu aç', 'konum'),
        KonumdanIlSorunu.izinKapali => ('Ayarlar', 'uygulama'),
        _ => (null, null),
      };
      if (etiket == null) {
        expect(find.byType(TextButton), findsOneWidget, reason: '$sorun');
        continue;
      }
      await tester.tap(find.text(etiket));
      expect(telefon.acilanlar, [ayar]);
    }
  });

  group('konumdanIl engelin nedenini söyler', () {
    for (final (ad, kur, sorun)
        in <(String, void Function(SahteKonumServisi), KonumdanIlSorunu)>[
      (
        'servis kapalı',
        (t) => t.servisAcik = false,
        KonumdanIlSorunu.servisKapali
      ),
      (
        'ret',
        (t) => t.izin = t.yanit = LocationPermission.denied,
        KonumdanIlSorunu.izinYok
      ),
      (
        'kalıcı ret',
        (t) => t
          ..izin = LocationPermission.denied
          ..yanit = LocationPermission.deniedForever,
        KonumdanIlSorunu.izinKapali
      ),
      ('konum yok', (t) => t.anlik = null, KonumdanIlSorunu.konumYok),
    ]) {
      testWidgets(ad, (tester) async {
        kur(SahteKonumServisi.kur());
        expect(await konumdanIl(), (il: null, sorun: sorun));
      });
    }
  });
}
