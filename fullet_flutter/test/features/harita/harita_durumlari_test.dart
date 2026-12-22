import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/harita/harita_durumlari.dart';
import 'package:fullet_flutter/features/harita/harita_konumu.dart';

/// Boş harita kartını kurar; hangi eylemin çağrıldığını kaydeder.
Future<List<String>> _kartiKur(
  WidgetTester tester, {
  bool hasError = false,
  Set<String> selectedBrands = const {},
  Set<String>? availableBrandKeys,
  String selectedFuel = 'Kursunsuz 95',
}) async {
  final cagrilar = <String>[];
  await tester.pumpWidget(MaterialApp(
    home: Scaffold(
      body: BosHaritaKarti(
        hasError: hasError,
        selectedBrands: selectedBrands,
        availableBrandKeys: availableBrandKeys,
        selectedFuel: selectedFuel,
        onRetry: () => cagrilar.add('tekrar dene'),
        onClearFilters: () => cagrilar.add('filtreyi temizle'),
      ),
    ),
  ));
  return cagrilar;
}

void main() {
  String? mesaj({String? veri, String? surus, required KonumDurumu konum}) =>
      haritaDurumMesaji(
          stationLoadError: veri, drivingError: surus, locationState: konum);

  test('öncelik: veri hatası, sürüş hatası, sonra konum', () {
    expect(mesaj(veri: 'v', surus: 's', konum: KonumDurumu.denied), 'v');
    expect(mesaj(surus: 's', konum: KonumDurumu.denied), 's');
    expect(mesaj(konum: KonumDurumu.denied),
        'Konum izni yok. Haritayı kaydırarak istasyon arayabilirsin.');
    expect(mesaj(konum: KonumDurumu.serviceOff),
        'Telefonun konumu kapalı. Haritayı kaydırarak istasyon arayabilirsin.');
    expect(mesaj(konum: KonumDurumu.bulunamadi),
        'Konumun bulunamadı. Haritayı kaydırarak istasyon arayabilirsin.');
  });

  test('konum bilinirken ya da aranırken şerit yok', () {
    for (final konum in [
      KonumDurumu.fallback,
      KonumDurumu.precise,
      KonumDurumu.checking,
    ]) {
      expect(mesaj(konum: konum), isNull, reason: '$konum');
    }
  });

  group('boş harita kartı', () {
    testWidgets('veri hatası: filtre olsa da "Tekrar dene" yeniden çeker',
        (tester) async {
      final cagrilar = await _kartiKur(tester,
          hasError: true, selectedBrands: {'shell'}, availableBrandKeys: {});

      expect(find.text('Veri alınamadı'), findsOneWidget);
      expect(find.text('Bağlantıyı kontrol edip tekrar deneyebilirsin.'),
          findsOneWidget);
      expect(find.text('Filtreyi temizle'), findsNothing);
      await tester.tap(find.text('Tekrar dene'));
      expect(cagrilar, ['tekrar dene']);
    });

    testWidgets('seçili markaların hepsinin kaynağı kapalı', (tester) async {
      final cagrilar = await _kartiKur(tester,
          selectedBrands: {'shell'}, availableBrandKeys: {'opet'});

      expect(find.text('Shell şu anda güncellenemiyor'), findsOneWidget);
      expect(find.textContaining('Shell fiyat kaynağı şu anda yayında değil'),
          findsOneWidget);
      await tester.tap(find.text('Filtreyi temizle'));
      expect(cagrilar, ['filtreyi temizle']);
    });

    testWidgets('marka bu bölgede yok (bir kısmının kaynağı açık)',
        (tester) async {
      final cagrilar = await _kartiKur(tester,
          selectedBrands: {'shell', 'opet'}, availableBrandKeys: {'opet'});

      expect(find.text('Bu bölgede Shell, Opet yok'), findsOneWidget);
      expect(
          find.text('Shell, Opet için Benzin fiyatı bu harita alanında '
              'görünmüyor. Haritayı kaydırarak farklı bölgede ara veya '
              'filtreyi temizle.'),
          findsOneWidget);
      await tester.tap(find.text('Filtreyi temizle'));
      expect(cagrilar, ['filtreyi temizle']);
    });

    testWidgets('marka kaynakları henüz bilinmiyorsa "bölgede yok" denir',
        (tester) async {
      await _kartiKur(tester, selectedBrands: {'shell'});

      expect(find.text('Bu bölgede Shell yok'), findsOneWidget);
      expect(find.text('Filtreyi temizle'), findsOneWidget);
    });

    testWidgets('filtre ve hata yokken: fiyat yok, düğme yok', (tester) async {
      await _kartiKur(tester, selectedFuel: 'Motorin');

      expect(find.text('Bu bölgede fiyat bulunamadı'), findsOneWidget);
      expect(find.text('Motorin için doğrulanmış fiyat verisi görünmüyor.'),
          findsOneWidget);
      expect(find.text('Tekrar dene'), findsNothing);
      expect(find.text('Filtreyi temizle'), findsNothing);
    });
  });
}
