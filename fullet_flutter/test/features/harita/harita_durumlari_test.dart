import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/harita/harita_durumlari.dart';
import 'package:fullet_flutter/features/harita/harita_konumu.dart';
import 'package:fullet_flutter/theme/pano.dart';

/// Boş harita kartını kurar; hangi eylemin çağrıldığını kaydeder.
Future<List<String>> _kartiKur(
  WidgetTester tester, {
  bool istasyonHatasi = false,
  bool istasyonVar = false,
  Set<String> markalar = const {},
  Set<String>? kaynagiAcik,
  String yakit = 'Kursunsuz 95',
}) async {
  final cagrilar = <String>[];
  await tester.pumpWidget(MaterialApp(
    theme: PanoTema.acik(),
    home: Scaffold(
      body: BosHaritaKarti(
        istasyonHatasi: istasyonHatasi,
        istasyonVar: istasyonVar,
        selectedBrands: markalar,
        availableBrandKeys: kaynagiAcik,
        selectedFuel: yakit,
        yenidenDene: () => cagrilar.add('yeniden dene'),
        filtreyiTemizle: () => cagrilar.add('filtreyi temizle'),
      ),
    ),
  ));
  return cagrilar;
}

void main() {
  (String, SeritEylemi)? durum(
      {bool veri = false, String? surus, required KonumDurumu konum}) {
    final d =
        haritaDurumu(istasyonHatasi: veri, surusHatasi: surus, konum: konum);
    return d == null ? null : (d.metin, d.eylem);
  }

  const kaydir = 'Haritayı kaydırarak istasyon arayabilirsin.';

  test('öncelik: veri hatası, sürüş hatası, sonra konum', () {
    expect(durum(veri: true, surus: 's', konum: KonumDurumu.denied),
        ('İstasyonlar yenilenemedi.', SeritEylemi.istasyonlariYenile));
    expect(durum(surus: 's', konum: KonumDurumu.precise),
        ('s', SeritEylemi.surusuBaslat));
    expect(durum(konum: KonumDurumu.bulunamadi),
        ('Konumun bulunamadı. $kaydir', SeritEylemi.konumuBul));
  });

  test('her engelin düğmesi onu kaldıran yere gider', () {
    expect(durum(konum: KonumDurumu.serviceOff),
        ('Telefonun konumu kapalı. $kaydir', SeritEylemi.konumAyarlari));
    expect(durum(konum: KonumDurumu.denied),
        ('Konum izni yok. $kaydir', SeritEylemi.konumIzniIste));
    expect(durum(konum: KonumDurumu.kaliciRed),
        ('Konum izni kapalı. $kaydir', SeritEylemi.uygulamaAyarlari));
  });

  test('sürüş açılamazsa neden servis mi izin mi söylenir', () {
    expect(durum(surus: 's', konum: KonumDurumu.serviceOff), (
      'Sürüş takibi için telefonun konumunu aç.',
      SeritEylemi.konumAyarlari
    ));
    expect(durum(surus: 's', konum: KonumDurumu.denied),
        ('Sürüş takibi için konum izni gerekli.', SeritEylemi.surusIzniIste));
    expect(durum(surus: 's', konum: KonumDurumu.kaliciRed), (
      'Sürüş takibi için konum iznini ayarlardan aç.',
      SeritEylemi.uygulamaAyarlari
    ));
  });

  test('konum bilinirken ya da aranırken şerit yok', () {
    for (final konum in [
      KonumDurumu.fallback,
      KonumDurumu.precise,
      KonumDurumu.checking,
    ]) {
      expect(durum(konum: konum), isNull, reason: '$konum');
    }
  });

  test('kaydırma önerisi kapatılınca yalnızca neden yazar', () {
    expect(
        haritaDurumu(
          istasyonHatasi: false,
          surusHatasi: null,
          konum: KonumDurumu.denied,
          kaydirOner: false,
        ),
        (metin: 'Konum izni yok.', eylem: SeritEylemi.konumIzniIste));
  });

  testWidgets('büyük yazıda düğme metnin altına geçer', (tester) async {
    Future<void> kur(double yazi) => tester.pumpWidget(MaterialApp(
          theme: PanoTema.acik(),
          builder: (context, child) => MediaQuery.withClampedTextScaling(
              minScaleFactor: yazi, maxScaleFactor: yazi, child: child!),
          home: Scaffold(
            body: HaritaDurumSeridi(
              metin: 'Konum izni kapalı.',
              eylem: SeritEylemi.uygulamaAyarlari,
              basildi: () {},
            ),
          ),
        ));
    Rect yeri(String metin) => tester.getRect(find.text(metin));
    await kur(1);
    expect(yeri('Ayarlar').left, greaterThan(yeri('Konum izni kapalı.').right));
    await kur(2);
    expect(yeri('Ayarlar').top,
        greaterThanOrEqualTo(yeri('Konum izni kapalı.').bottom));
    expect(yeri('Ayarlar').left, yeri('Konum izni kapalı.').left);
    await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
  });

  testWidgets('şerit duyurulur ve düğmesi çalışır', (tester) async {
    var basildi = 0;
    await tester.pumpWidget(MaterialApp(
      theme: PanoTema.acik(),
      home: Scaffold(
        body: HaritaDurumSeridi(
          metin: 'Konum izni kapalı.',
          eylem: SeritEylemi.uygulamaAyarlari,
          basildi: () => basildi++,
        ),
      ),
    ));
    expect(tester.getSemantics(find.text('Konum izni kapalı.')),
        isSemantics(isLiveRegion: true));
    await tester.tap(find.text('Ayarlar'));
    expect(basildi, 1);
  });

  group('boş harita kartı', () {
    testWidgets('veri hatası: filtre olsa da yeniden çeker', (tester) async {
      final cagrilar = await _kartiKur(tester,
          istasyonHatasi: true, markalar: {'shell'}, kaynagiAcik: {});
      expect(find.text('İstasyonlar okunamadı'), findsOneWidget);
      expect(find.text('Filtreyi temizle'), findsNothing);
      await tester.tap(find.text('Yeniden dene'));
      expect(cagrilar, ['yeniden dene']);
    });

    testWidgets('marka var, yakıtının fiyatı bilinmiyor: kaydır denmez',
        (tester) async {
      final cagrilar = await _kartiKur(tester,
          istasyonVar: true,
          markalar: {'opet'},
          kaynagiAcik: {'opet'},
          yakit: 'LPG');
      expect(find.text('Opet istasyonlarının LPG fiyatını bilmiyoruz'),
          findsOneWidget);
      expect(find.textContaining('kaydır'), findsNothing);
      await tester.tap(find.text('Filtreyi temizle'));
      expect(cagrilar, ['filtreyi temizle']);
    });

    testWidgets('seçili markaların hepsinin kaynağı kapalı', (tester) async {
      await _kartiKur(tester, markalar: {'shell'}, kaynagiAcik: {'opet'});
      expect(find.text('Shell fiyatlarını şu an alamıyoruz'), findsOneWidget);
      expect(find.textContaining('kaydır'), findsNothing);
      expect(find.text('Filtreyi temizle'), findsOneWidget);
    });

    testWidgets('marka bu bölgede yok; kaynağı bilinmese de aynısı denir',
        (tester) async {
      for (final kaynak in [
        {'opet'},
        null
      ]) {
        await _kartiKur(tester,
            markalar: {'shell', 'opet'}, kaynagiAcik: kaynak);
        expect(find.text('Bu bölgede Shell, Opet istasyonu bulamadık'),
            findsOneWidget);
        expect(find.textContaining('kaydır'), findsOneWidget);
      }
    });

    testWidgets('filtre yokken: istasyon yok ya da fiyatı bilinmiyor',
        (tester) async {
      await _kartiKur(tester);
      expect(find.text('Bu bölgede istasyon bulamadık'), findsOneWidget);
      await _kartiKur(tester, istasyonVar: true, yakit: 'Motorin');
      expect(find.text('Buradaki istasyonların motorin fiyatını bilmiyoruz'),
          findsOneWidget);
      expect(find.byType(FilledButton), findsNothing);
    });
  });
}
