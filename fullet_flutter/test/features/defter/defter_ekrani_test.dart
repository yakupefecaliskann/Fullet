import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/data/defter/dolum.dart';
import 'package:fullet_flutter/data/defter/dolum_csv.dart';
import 'package:fullet_flutter/data/defter/dolum_deposu.dart';
import 'package:fullet_flutter/features/puan/puan_istegi.dart';
import 'package:fullet_flutter/theme/pano.dart';

import '../../data/defter/ornek_dolum.dart';
import 'defter_kurulumu.dart';

final _dolumlar = [
  ornekDolum('a', '2026-12-20', litre: 40, tutar: 2475.6, km: 85000),
  ornekDolum('b', '2026-12-05',
      litre: 38, tutar: 2310, km: 84400, marka: 'Opet'),
  ornekDolum('c', '2026-11-18', litre: 42, tutar: 2520, km: 83800),
];

class _SahtePuan implements PuanIstegi {
  var istek = 0;

  @override
  Future<void> uygunsaIste() async => istek++;

  @override
  Future<void> kullanildi() async {}
}

Future<void> _menu(WidgetTester tester, String secenek) async {
  await tester.tap(find.byTooltip('Yedekleme'));
  await tester.pumpAndSettle();
  await tester.tap(find.text(secenek));
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('boş defter: ne işe yaradığı ve dolum ekleme', (tester) async {
    await defteriKur(tester);
    expect(find.text('Henüz dolum yok'), findsOneWidget);
    expect(iceren('bize gönderilmez'), findsOneWidget);
    await tester.tap(find.text('Dolum ekle'));
    await tester.pumpAndSettle();
    expect(find.byTooltip('Kapat'), findsOneWidget);
  });

  testWidgets('özet bu ayı, liste bütün ayları gösterir', (tester) async {
    await defteriKur(tester, dolumlar: _dolumlar);
    expect(find.text('Aralık 2026 harcaması'), findsOneWidget);
    expect(iceren('4.785,60'), findsNWidgets(2)); // özet ve ay başlığı
    expect(find.text('61,35 TL'), findsOneWidget); // 4785,60 / 78
    // 78 L / 1200 km.
    expect(find.text('100 km tüketim (yaklaşık)'), findsOneWidget);
    expect(find.text('6,5 L'), findsOneWidget);
    expect(find.text('Motorin · Opet'), findsOneWidget);
    expect(find.text('5 Ara · 38,00 L · 84.400 km'), findsOneWidget);
    await tester.scrollUntilVisible(find.text('Kasım 2026'), 100);
    expect(iceren('2.520,00 TL'), findsNWidgets(2)); // ay başlığı ve dolum
  });

  testWidgets('tüketim hesaplanamıyorsa satırı yok; iki yakıtta adları yazar',
      (tester) async {
    await defteriKur(tester, dolumlar: [
      ornekDolum('a', '2026-12-20', litre: 40, tutar: 2400),
      ornekDolum('b', '2026-12-21', yakit: 'LPG', litre: 30, tutar: 900),
    ]);
    expect(iceren('100 km'), findsNothing);
    expect(find.text('Motorin 60,00 TL · LPG 30,00 TL'), findsOneWidget);
  });

  testWidgets('bu ay dolum yoksa harcama sıfır, ortalama gösterilmez',
      (tester) async {
    await defteriKur(tester, dolumlar: [_dolumlar.last]);
    expect(iceren('0,00 TL'), findsWidgets);
    expect(find.text('Ortalama litre fiyatı'), findsNothing);
  });

  testWidgets('puan yalnızca yeni dolum kaydedilince istenir', (tester) async {
    final puan = _SahtePuan();
    final defter = await defteriKur(tester, dolumlar: _dolumlar, puan: puan);
    await tester.tap(find.text('Dolum ekle'));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Kapat'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Motorin · Opet'));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Dolumu sil'));
    await tester.pumpAndSettle();
    expect(puan.istek, 0);

    await tester.tap(find.text('Dolum ekle'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const ValueKey('Litre')), '20');
    await tester.enterText(find.byKey(const ValueKey('Tutar')), '1200');
    await tester.ensureVisible(find.text('Kaydet'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Kaydet'));
    await tester.pumpAndSettle();
    expect(defter.dolumlar, hasLength(_dolumlar.length));
    expect(puan.istek, 1);
  });

  testWidgets('silinen dolum geri alınır', (tester) async {
    final defter = await defteriKur(tester, dolumlar: _dolumlar);
    await tester.tap(find.text('Motorin · Opet'));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Dolumu sil'));
    await tester.pumpAndSettle();
    expect(find.text('Dolum silindi.'), findsOneWidget);
    expect(find.text('Motorin · Opet'), findsNothing);
    expect(defter.dolumlar, hasLength(2));
    await tester.tap(find.text('Geri al'));
    await tester.pumpAndSettle();
    expect(defter.dolumlar.map((d) => d.kimlik), ['a', 'b', 'c']);
    expect(iceren('Geri alınamadı'), findsNothing);
  });

  testWidgets('geri alma süresi dolunca bildirim kapanır', (tester) async {
    await defteriKur(tester, dolumlar: _dolumlar);
    await tester.tap(find.text('Motorin · Opet'));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Dolumu sil'));
    await tester.pumpAndSettle();
    await tester.pump(const Duration(seconds: 7));
    await tester.pumpAndSettle();
    expect(find.text('Geri al'), findsNothing);
  });

  testWidgets('dışa aktarma: bugünün adıyla, bütün dolumlar', (tester) async {
    final dosyalar = SahteDosyalar();
    await defteriKur(tester, dolumlar: _dolumlar, dosyalar: dosyalar);
    await _menu(tester, 'Dışa aktar (CSV)');
    expect(find.text('Dosya kaydedildi.'), findsOneWidget);
    expect(dosyalar.kaydedilenler.keys, ['fullet-defter-2026-12-22.csv']);
    final yedek = csvOku(dosyalar.kaydedilenler.values.single,
        bugun: DateTime.utc(2026, 12, 22));
    expect(yedek.dolumlar.map((d) => d.kimlik), ['a', 'b', 'c']);
  });

  testWidgets('dışa aktarmadan vazgeçince bir şey söylenmez, hata söylenir',
      (tester) async {
    final dosyalar = SahteDosyalar()..vazgec = true;
    await defteriKur(tester, dolumlar: _dolumlar, dosyalar: dosyalar);
    await _menu(tester, 'Dışa aktar (CSV)');
    expect(find.byType(SnackBar), findsNothing);
    dosyalar.hata = Exception('yer yok');
    await _menu(tester, 'Dışa aktar (CSV)');
    expect(iceren('Dosya kaydedilemedi'), findsOneWidget);
  });

  testWidgets('boş defterde dışa aktarma kapalı', (tester) async {
    final dosyalar = SahteDosyalar();
    await defteriKur(tester, dosyalar: dosyalar);
    await _menu(tester, 'Dışa aktar (CSV)');
    expect(dosyalar.kaydedilenler, isEmpty);
  });

  testWidgets('geri yükleme eklenen, zaten olan ve okunamayanı söyler',
      (tester) async {
    final dosyalar = SahteDosyalar()
      ..secilecek = utf8.encode(
          '${utf8.decode(csvYaz(_dolumlar))}31.2.2026;Benzin;1;1;;;x\r\n');
    final defter = await defteriKur(tester,
        dolumlar: [_dolumlar.first], dosyalar: dosyalar);
    await _menu(tester, 'Yedekten geri yükle');
    expect(
        find.text('2 dolum eklendi. 1 dolum zaten vardı. '
            '1 satır okunamadı.'),
        findsOneWidget);
    expect(defter.dolumlar.map((d) => d.kimlik), ['a', 'b', 'c']);
  });

  testWidgets('okunamayan yedek defteri değiştirmez', (tester) async {
    final dosyalar = SahteDosyalar();
    final defter =
        await defteriKur(tester, dolumlar: _dolumlar, dosyalar: dosyalar);
    final onceki = defter.dolumlar;

    await _menu(tester, 'Yedekten geri yükle'); // vazgeçildi
    expect(find.byType(SnackBar), findsNothing);
    dosyalar.secilecek = utf8.encode('rastgele');
    await _menu(tester, 'Yedekten geri yükle');
    expect(iceren('Dosya okunamadı'), findsOneWidget);
    final baslik = utf8.decode(csvYaz([]));
    dosyalar.secilecek = utf8.encode('$baslik;;;;;;x\r\n;;;;;;y');
    await _menu(tester, 'Yedekten geri yükle');
    expect(iceren('2 satırın hiçbiri okunamadı'), findsOneWidget);
    dosyalar.secilecek = utf8.encode(baslik);
    await _menu(tester, 'Yedekten geri yükle');
    expect(find.text('Dosyada dolum yok.'), findsOneWidget);
    expect(defter.dolumlar, same(onceki));
  });

  testWidgets('geri yükleme telefona yazılamazsa söylenir', (tester) async {
    final tercihler = DolabilenTercihler();
    final defter = await defteriKur(tester,
        tercihler: tercihler,
        dosyalar: SahteDosyalar()..secilecek = csvYaz(_dolumlar));
    tercihler.dolu = true;
    await _menu(tester, 'Yedekten geri yükle');
    expect(iceren('telefona yazılamadı'), findsOneWidget);
    expect(defter.dolumlar, isEmpty);
  });

  testWidgets('okunamayan kayıt söylenir; ham hâli dosyaya alınabilir',
      (tester) async {
    final dosyalar = SahteDosyalar();
    await defteriKur(tester,
        tercihler: DolabilenTercihler({DolumDeposu.anahtar: 'yarım kay'}),
        dosyalar: dosyalar);
    expect(iceren('bazı kayıtlar okunamadı'), findsOneWidget);
    await tester.tap(find.text('Dosyaya kaydet'));
    await tester.pumpAndSettle();
    expect(dosyalar.kaydedilenler.keys, ['fullet-defter-2026-12-22.txt']);
    expect(utf8.decode(dosyalar.kaydedilenler.values.single), 'yarım kay');
    await tester.tap(find.text('Tamam'));
    await tester.pumpAndSettle();
    expect(iceren('bazı kayıtlar okunamadı'), findsNothing);
  });

  for (final (ad, tema) in [
    ('açık', PanoTema.acik),
    ('koyu', PanoTema.koyu),
  ]) {
    for (final (durum, dolumlar) in [
      ('boş', <Dolum>[]),
      (
        'dolu',
        [
          ..._dolumlar,
          ornekDolum('d', '2026-12-21',
              yakit: 'Kursunsuz 95',
              litre: 1999.99,
              tutar: 999999.99,
              km: 9999999,
              marka: 'Türkiye Petrolleri'),
        ]
      ),
    ]) {
      testWidgets('320 dp, 2× yazı, $ad tema, $durum: taşma yok',
          (tester) async {
        tester.view.physicalSize = const Size(320, 640);
        tester.view.devicePixelRatio = 1;
        addTearDown(tester.view.reset);
        await defteriKur(tester,
            tema: tema(),
            yazi: 2,
            dolumlar: dolumlar,
            tercihler: DolabilenTercihler({
              DolumDeposu.okunamayanAnahtari: ['eski'],
            }));
        expect(tester.takeException(), isNull);
        await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
        await expectLater(tester, meetsGuideline(labeledTapTargetGuideline));
        await expectLater(tester, meetsGuideline(textContrastGuideline));
        await tester.fling(find.byType(ListView), const Offset(0, -3000), 3000);
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
      });
    }
  }
}
