import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/data/defter/dolum.dart';
import 'package:fullet_flutter/features/defter/defter_denetleyicisi.dart';
import 'package:fullet_flutter/theme/pano.dart';

import '../../data/defter/ornek_dolum.dart';
import '../../destek/olaylar.dart';
import 'defter_kurulumu.dart';

final _litre = find.byKey(const ValueKey('Litre'));
final _tutar = find.byKey(const ValueKey('Tutar'));
final _km = find.byKey(const ValueKey('Km'));

String _metin(WidgetTester tester, Finder alan) =>
    tester.widget<TextField>(alan).controller!.text;

Future<void> _yaz(WidgetTester tester, Finder alan, String metin) async {
  await tester.ensureVisible(alan);
  await tester.enterText(alan, metin);
  await tester.pump();
}

Future<void> _kaydet(WidgetTester tester) async {
  await tester.ensureVisible(find.text('Kaydet'));
  await tester.pumpAndSettle();
  await tester.tap(find.text('Kaydet'));
  await tester.pumpAndSettle();
}

Future<void> _markaSec(WidgetTester tester, String marka) async {
  final secici = find.byType(DropdownButtonFormField<String?>);
  await tester.ensureVisible(secici);
  await tester.pumpAndSettle();
  await tester.tap(secici);
  await tester.pumpAndSettle();
  await tester.tap(find.text(marka).last);
  await tester.pumpAndSettle();
}

Future<void> _gunSec(WidgetTester tester, String yazan, String gun) async {
  await tester.ensureVisible(find.text(yazan));
  await tester.pumpAndSettle();
  await tester.tap(find.text(yazan));
  await tester.pumpAndSettle();
  await tester.tap(find.text(gun));
  await tester.tap(find.text('Tamam'));
  await tester.pumpAndSettle();
}

Future<DefterDenetleyicisi> _formuAc(
  WidgetTester tester, {
  List<Dolum> dolumlar = const [],
  String? duzenlenen,
  DolabilenTercihler? tercihler,
  String yakit = 'Motorin',
  bool fiyatVar = true,
  bool ilSecili = true,
  DateTime? simdi,
  ThemeData? tema,
  double yazi = 1,
}) async {
  final defter = await defteriKur(tester,
      dolumlar: dolumlar,
      tercihler: tercihler,
      yakit: yakit,
      fiyatVar: fiyatVar,
      ilSecili: ilSecili,
      simdi: simdi,
      tema: tema,
      yazi: yazi);
  final acan = find.text(duzenlenen ?? 'Dolum ekle');
  await tester.scrollUntilVisible(acan, 100,
      scrollable: find.byType(Scrollable).first);
  await tester.pumpAndSettle();
  await tester.tap(acan);
  await tester.pumpAndSettle();
  return defter;
}

void main() {
  testWidgets('kaydedilen dolum içeriği olmadan ölçülür', (tester) async {
    final olaylar = olaylariIzle();
    final tercihler = DolabilenTercihler()..dolu = true;
    await _formuAc(tester, tercihler: tercihler);
    await _yaz(tester, _litre, '40,5');
    await _kaydet(tester);
    expect(olaylar, isEmpty, reason: 'yazılamadı');
    tercihler.dolu = false;
    await _kaydet(tester);
    expect(olaylar, ['refuel_added']);
  });

  testWidgets('düzenleme yeni dolum sayılmaz', (tester) async {
    final olaylar = olaylariIzle();
    await _formuAc(tester,
        dolumlar: [ornekDolum('a', '2026-12-10', marka: 'Opet')],
        duzenlenen: 'Motorin · Opet');
    await _yaz(tester, _litre, '10');
    await _kaydet(tester);
    expect(olaylar, isEmpty);
  });

  testWidgets('litre yazılınca tutar il fiyatından önerilir ve kaydedilir',
      (tester) async {
    final defter = await _formuAc(tester);
    expect(find.text('22 Aralık 2026'), findsOneWidget);
    await _yaz(tester, _litre, '40,5');
    // İki markanın alt medyanı: 61,50.
    expect(_metin(tester, _tutar), '2.490,75');
    expect(iceren('Öneri: İstanbul orta fiyatı 61,50 TL/L.'), findsOneWidget);
    await _kaydet(tester);
    expect(defter.dolumlar.single.toJson(), {
      'kimlik': defter.dolumlar.single.kimlik,
      'tarih': '2026-12-22',
      'yakit': 'Motorin',
      'litre': 40.5,
      'tutar': 2490.75,
    });
    expect(find.text('Kaydet'), findsNothing);
  });

  testWidgets('tutar yazılınca litre önerilir; marka seçilince onun fiyatından',
      (tester) async {
    final defter = await _formuAc(tester);
    await _yaz(tester, _tutar, '1.000');
    expect(_metin(tester, _litre), '16,26'); // 1000 / 61,50
    await _markaSec(tester, 'Opet');
    expect(_metin(tester, _litre), '16,16'); // 1000 / 61,89
    expect(iceren('Öneri: Opet İstanbul fiyatı 61,89 TL/L.'), findsOneWidget);
    // Shell fiyat yayımlamıyor: başka markanın fiyatı onun gibi önerilmez.
    await _markaSec(tester, 'Shell');
    expect(_metin(tester, _litre), '');
    expect(iceren('Öneri:'), findsNothing);
    await _markaSec(tester, 'Opet');
    await _kaydet(tester);
    expect(defter.dolumlar.single.marka, 'Opet');
  });

  testWidgets('fiyatı bilinmeyen günde nedeni yazar, dönünce yeniden önerir',
      (tester) async {
    await _formuAc(tester);
    expect(iceren('fiyat bilmiyoruz'), findsNothing);
    await _yaz(tester, _litre, '40');
    expect(_metin(tester, _tutar), '2.460,00');
    await _gunSec(tester, '22 Aralık 2026', '1');
    expect(_metin(tester, _tutar), '');
    expect(
        iceren('Bu seçim için fiyat bilmiyoruz; fişten yaz.'), findsOneWidget);
    await _gunSec(tester, '1 Aralık 2026', '22');
    expect(_metin(tester, _tutar), '2.460,00');
    expect(iceren('fiyat bilmiyoruz'), findsNothing);
  });

  testWidgets('il seçilmediyse ya da fiyat yüklenmediyse öyle yazar',
      (tester) async {
    await _formuAc(tester, ilSecili: false);
    await _yaz(tester, _litre, '40');
    expect(iceren('Öneri için Fiyatlar ekranında ilini seç.'), findsOneWidget);
    await tester.pumpWidget(const SizedBox());
    await _formuAc(tester, fiyatVar: false);
    await _yaz(tester, _litre, '40');
    expect(
        iceren('İlindeki fiyatlar yüklenemedi; fişten yaz.'), findsOneWidget);
  });

  testWidgets('silinen alan yazılırken dolmaz, seçim değişince önerilir',
      (tester) async {
    await _formuAc(tester);
    await _yaz(tester, _litre, '40');
    await _yaz(tester, _tutar, '');
    expect(_metin(tester, _tutar), '');
    await _markaSec(tester, 'Opet');
    expect(_metin(tester, _tutar), '2.475,60'); // 40 × 61,89
  });

  testWidgets('öneri kullanıcının yazdığını ezmez', (tester) async {
    await _formuAc(tester);
    await _yaz(tester, _litre, '40');
    expect(_metin(tester, _tutar), '2.460,00');
    // Öneri, kaynağı değiştikçe yenilenir; kullanıcı düzeltince onun olur.
    await _yaz(tester, _litre, '50');
    expect(_metin(tester, _tutar), '3.075,00');
    await _yaz(tester, _tutar, '3000');
    expect(iceren('Öneri:'), findsNothing);
    expect(find.text('Litre fiyatı 60,00 TL'), findsOneWidget);
    await _yaz(tester, _litre, '55');
    await _markaSec(tester, 'Opet');
    await tester.ensureVisible(find.text('LPG'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('LPG'));
    await tester.pumpAndSettle();
    expect(_metin(tester, _litre), '55');
    expect(_metin(tester, _tutar), '3000');
  });

  testWidgets('yeniden yazmak için silinen alan yazılırken doldurulmaz',
      (tester) async {
    await _formuAc(tester);
    await _yaz(tester, _litre, '40');
    await _yaz(tester, _tutar, '');
    expect(_metin(tester, _tutar), '');
    // Boş bırakıp geçerse yeniden önerilir.
    await tester.showKeyboard(_km);
    await tester.pump();
    expect(_metin(tester, _tutar), '2.460,00');
    // Kaynağı silinen öneri de silinir.
    await _yaz(tester, _litre, '');
    expect(_metin(tester, _tutar), '');
  });

  testWidgets('önerilen alana dokununca hepsi seçilir', (tester) async {
    await _formuAc(tester);
    await _yaz(tester, _litre, '40');
    await tester.ensureVisible(_tutar);
    // İkinci dokunuşta alan zaten odaktadır.
    for (var i = 0; i < 2; i++) {
      await tester.tap(_tutar);
      await tester.pumpAndSettle(const Duration(milliseconds: 500));
      final secim = tester.widget<TextField>(_tutar).controller!.selection;
      expect((secim.start, secim.end), (0, '2.460,00'.length),
          reason: '${i + 1}. dokunuş');
    }
  });

  testWidgets('fiyat yoksa öneri yok, form yine kaydeder', (tester) async {
    final defter = await _formuAc(tester, fiyatVar: false);
    await _yaz(tester, _litre, '40');
    expect(_metin(tester, _tutar), '');
    await _kaydet(tester);
    expect(find.text('Tutarı yaz, ör. 2.800'), findsOneWidget);
    expect(defter.dolumlar, isEmpty);
    await _yaz(tester, _tutar, '2400');
    await _kaydet(tester);
    expect(defter.dolumlar.single.tutar, 2400);
  });

  testWidgets('bayat fiyattan öneri bunu söyler', (tester) async {
    await _formuAc(tester, simdi: DateTime.utc(2026, 12, 25, 5));
    await _markaSec(tester, 'Opet');
    await _yaz(tester, _litre, '40');
    expect(iceren('(3 gün önce doğrulandı)'), findsOneWidget);
  });

  testWidgets('geçersiz değerler kaydedilmez, nedeni yazılır', (tester) async {
    final defter = await _formuAc(tester);
    await _kaydet(tester);
    expect(find.text('Litreyi yaz, ör. 45,5'), findsOneWidget);
    await _yaz(tester, _litre, '0');
    await _yaz(tester, _tutar, '2400');
    await _yaz(tester, _km, '12,5');
    await _kaydet(tester);
    expect(find.text('Litreyi yaz, ör. 45,5'), findsOneWidget);
    expect(find.text('Kilometreyi tam sayı yaz, ör. 84.250'), findsOneWidget);
    // İlk hatalı alan ekrana gelir.
    expect(tester.widget<TextField>(_litre).focusNode!.hasFocus, isTrue);
    expect(defter.dolumlar, isEmpty);
    await _yaz(tester, _litre, '40');
    await _kaydet(tester);
    expect(defter.dolumlar, isEmpty, reason: 'km sessizce atılmaz');
    await _yaz(tester, _km, '84.250');
    await _kaydet(tester);
    expect(defter.dolumlar.single.km, 84250);
  });

  testWidgets('çelişen km uyarılır ama kaydedilir', (tester) async {
    final defter = await _formuAc(tester,
        dolumlar: [ornekDolum('a', '2026-12-10', km: 84250)]);
    await _yaz(tester, _litre, '40');
    await _yaz(tester, _km, '84300');
    expect(iceren('çelişiyor'), findsNothing);
    await _yaz(tester, _km, '8430');
    expect(iceren('çelişiyor'), findsOneWidget);
    await _kaydet(tester);
    expect(defter.dolumlar, hasLength(2));
  });

  testWidgets('düzenleme alanları doldurur, kimliği korur', (tester) async {
    final defter = await _formuAc(tester,
        dolumlar: [
          ornekDolum('a', '2026-12-10',
              yakit: 'LPG', litre: 30.5, tutar: 900, km: 84250, marka: 'Milan'),
        ],
        duzenlenen: 'LPG · Milan');
    expect(find.text('Dolumu düzenle'), findsOneWidget);
    expect(find.text('10 Aralık 2026'), findsOneWidget);
    expect(_metin(tester, _litre), '30,50');
    expect(iceren('Öneri:'), findsNothing);
    await _yaz(tester, _tutar, '950,5');
    await _kaydet(tester);
    expect(
        defter.dolumlar.single.toJson(),
        ornekDolum('a', '2026-12-10',
                yakit: 'LPG',
                litre: 30.5,
                tutar: 950.5,
                km: 84250,
                marka: 'Milan')
            .toJson());
  });

  testWidgets('tarih seçici bugünden sonrasını açmaz', (tester) async {
    final defter = await _formuAc(tester);
    await _yaz(tester, _litre, '40');
    await tester.ensureVisible(find.text('22 Aralık 2026'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('22 Aralık 2026'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('23'));
    await tester.tap(find.text('Tamam'));
    await tester.pumpAndSettle();
    expect(find.text('22 Aralık 2026'), findsOneWidget);
    await tester.tap(find.text('22 Aralık 2026'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('21'));
    await tester.tap(find.text('Tamam'));
    await tester.pumpAndSettle();
    expect(find.text('21 Aralık 2026'), findsOneWidget);
    await _kaydet(tester);
    expect(defter.dolumlar.single.tarih, DateTime.utc(2026, 12, 21));
  });

  testWidgets('saati geri alınmış telefonda gelecekteki dolum kaydedilmez',
      (tester) async {
    final defter = await _formuAc(tester,
        dolumlar: [ornekDolum('a', '2026-12-10', marka: 'Opet')],
        duzenlenen: 'Motorin · Opet',
        simdi: DateTime.utc(2026, 12, 1));
    await _yaz(tester, _litre, '10');
    await _kaydet(tester);
    expect(find.text('Gelecekteki bir tarih kaydedilemez.'), findsOneWidget);
    expect(defter.dolumlar.single.litre, 40);
    await tester.tap(find.text('10 Aralık 2026'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Tamam'));
    await tester.pumpAndSettle();
    await _kaydet(tester);
    expect(defter.dolumlar.single.tarih, DateTime.utc(2026, 12));
  });

  testWidgets('yazılamazsa form girilenlerle açık kalır', (tester) async {
    final tercihler = DolabilenTercihler();
    final defter = await _formuAc(tester, tercihler: tercihler);
    await _yaz(tester, _litre, '40');
    tercihler.dolu = true;
    await _kaydet(tester);
    expect(iceren('Telefona yazılamadı'), findsOneWidget);
    expect(_metin(tester, _litre), '40');
    expect(defter.dolumlar, isEmpty);
    tercihler.dolu = false;
    await _kaydet(tester);
    expect(defter.dolumlar, hasLength(1));
  });

  testWidgets('hesaplanamayan öneri için açıklama yazılmaz', (tester) async {
    await _formuAc(tester);
    await _yaz(tester, _litre, '40');
    expect(iceren('Öneri: '), findsOneWidget);
    await _yaz(tester, _litre, '0');
    expect(_metin(tester, _tutar), '');
    expect(iceren('Öneri: '), findsNothing);
  });

  testWidgets('yazma sürerken yeniden dokunma ikinci dolum eklemez',
      (tester) async {
    final tercihler = DolabilenTercihler();
    final defter = await _formuAc(tester, tercihler: tercihler);
    await _yaz(tester, _litre, '40');
    await tester.ensureVisible(find.text('Kaydet'));
    await tester.pumpAndSettle();
    tercihler.bekle = Completer();
    await tester.tap(find.text('Kaydet'));
    await tester.pump();
    await tester.tap(find.text('Kaydet'));
    await tester.pump();
    tercihler.bekle!.complete();
    await tester.pumpAndSettle();
    expect(defter.dolumlar, hasLength(1));
  });

  testWidgets('geri tuşu ve çarpı yazılanı sormadan silmez', (tester) async {
    final defter = await _formuAc(tester);
    Future<void> geri() async {
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
    }

    await _yaz(tester, _litre, '40');
    await geri();
    expect(find.text('Kaydetmeden çıkılsın mı?'), findsOneWidget);
    await tester.tap(find.text('Yazmaya dön'));
    await tester.pumpAndSettle();
    expect(_metin(tester, _litre), '40');

    await tester.tap(find.byTooltip('Kapat'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Çık'));
    await tester.pumpAndSettle();
    expect(_litre, findsNothing);
    expect(defter.dolumlar, isEmpty);

    // Hiçbir şey yazılmadıysa sorulmaz.
    await tester.tap(find.text('Dolum ekle'));
    await tester.pumpAndSettle();
    await geri();
    expect(find.text('Kaydetmeden çıkılsın mı?'), findsNothing);
    expect(_litre, findsNothing);
  });

  testWidgets('klavyenin ileri tuşu litreden tutara, oradan km\'ye geçer',
      (tester) async {
    await _formuAc(tester);
    await _yaz(tester, _litre, '40');
    for (final alan in [_tutar, _km]) {
      await tester.testTextInput.receiveAction(TextInputAction.next);
      await tester.pumpAndSettle();
      expect(tester.widget<TextField>(alan).focusNode!.hasFocus, isTrue);
    }
  });

  testWidgets('ileri tuşuyla gelinen önerinin üstüne yazılır, sonuna eklenmez',
      (tester) async {
    await _formuAc(tester);
    await _yaz(tester, _litre, '40');
    final oneri = _metin(tester, _tutar);
    expect(oneri, isNotEmpty);
    await tester.testTextInput.receiveAction(TextInputAction.next);
    await tester.pumpAndSettle();
    expect(tester.widget<TextField>(_tutar).controller!.selection,
        TextSelection(baseOffset: 0, extentOffset: oneri.length));
  });

  testWidgets('virgülden sonra üçüncü hane yazılmaz', (tester) async {
    await _formuAc(tester);
    for (final alan in [_litre, _tutar]) {
      await _yaz(tester, alan, '3.500,00');
      await _yaz(tester, alan, '3.500,003');
      expect(_metin(tester, alan), '3.500,00');
      await _yaz(tester, alan, '3.600,5');
      expect(_metin(tester, alan), '3.600,5');
    }
  });

  testWidgets('klavye açıkken litre yazılırken önerilen tutar görünür',
      (tester) async {
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = const Size(360, 806);
    tester.view.viewInsets = const FakeViewPadding(bottom: 320);
    addTearDown(tester.view.reset);
    await _formuAc(tester);
    await tester.showKeyboard(_litre);
    await tester.enterText(_litre, '40');
    await tester.pumpAndSettle();
    expect(tester.getBottomLeft(_tutar).dy, lessThanOrEqualTo(806 - 320));
  });

  testWidgets('iki kez hızlı dokunma tek dolum kaydeder', (tester) async {
    final defter = await _formuAc(tester);
    await _yaz(tester, _litre, '40');
    await tester.ensureVisible(find.text('Kaydet'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Kaydet'));
    await tester.tap(find.text('Kaydet'), warnIfMissed: false);
    await tester.pumpAndSettle();
    expect(defter.dolumlar, hasLength(1));
  });

  for (final (ad, tema) in [
    ('açık', PanoTema.acik),
    ('koyu', PanoTema.koyu),
  ]) {
    testWidgets('320 dp, 2× yazı, $ad tema: taşma yok', (tester) async {
      tester.view.physicalSize = const Size(320, 640);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.reset);
      await _formuAc(tester,
          tema: tema(),
          yazi: 2,
          dolumlar: [
            ornekDolum('a', '2026-12-10', km: 84250, marka: 'Opet'),
          ],
          duzenlenen: 'Motorin · Opet');
      Future<void> denetle() async {
        expect(tester.takeException(), isNull);
        await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
        await expectLater(tester, meetsGuideline(labeledTapTargetGuideline));
        await expectLater(tester, meetsGuideline(textContrastGuideline));
      }

      await denetle();
      await _yaz(tester, _tutar, '');
      await _yaz(tester, _litre, '2000');
      await _yaz(tester, _km, '1,5');
      await denetle();
      await _kaydet(tester);
      await denetle();
      await tester.ensureVisible(find.text('Yakıt'));
      await tester.pumpAndSettle();
      await denetle();
    });
  }

  testWidgets('birimler görünür ama ekran okuyucuda ayrı durak olmaz',
      (tester) async {
    await _formuAc(tester);
    await _yaz(tester, _litre, '40');
    await _yaz(tester, _km, '84250');
    for (final birim in ['L', 'km']) {
      expect(find.text(birim), findsOneWidget);
      expect(find.semantics.byLabel(birim), findsNothing);
    }
    expect(find.semantics.byLabel(RegExp('Litre, L')), findsOne);
  });
}
