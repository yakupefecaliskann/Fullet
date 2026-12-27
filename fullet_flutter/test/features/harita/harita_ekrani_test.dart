import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/harita/harita_durumlari.dart';
import 'package:fullet_flutter/features/harita/harita_ekrani.dart';
import 'package:fullet_flutter/features/harita/harita_filtreleri.dart';
import 'package:fullet_flutter/features/harita/istasyon_arama.dart';
import 'package:fullet_flutter/features/harita/istasyon_paneli.dart';
import 'package:fullet_flutter/features/harita/surus_modu.dart';
import 'package:fullet_flutter/features/harita/surus_seridi.dart';
import 'package:fullet_flutter/features/kabuk/harita_bagi.dart';
import 'package:fullet_flutter/models/station.dart';
import 'package:fullet_flutter/services/supabase_istemcisi.dart';
import 'package:fullet_flutter/theme/pano.dart';
import 'package:geolocator/geolocator.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:supabase/supabase.dart';

import '../../data/yayin/sahte_sunucu.dart';
import '../../destek/saglayicilar.dart';
import '../../destek/sahte_dokunarak_gezinme.dart';
import '../../destek/sahte_konum_servisi.dart';

const _ankara = LatLng(39.93, 32.85);
const _izmir = LatLng(38.42, 27.14);

/// Ekranın verdiği kamera hareketlerini sayan harita.
class _SahteHarita implements GoogleMapController {
  var hareket = 0;

  /// Ankara'da yakınlık 14: görünen alan birkaç kilometre.
  @override
  Future<LatLngBounds> getVisibleRegion() async => LatLngBounds(
      southwest: const LatLng(39.90, 32.83),
      northeast: const LatLng(39.96, 32.87));

  @override
  Future<void> moveCamera(CameraUpdate cameraUpdate) async => hareket++;

  @override
  Future<void> animateCamera(CameraUpdate cameraUpdate,
          {Duration? duration}) async =>
      hareket++;

  @override
  void dispose() {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

final _istasyon = {
  'id': 1,
  'marka': 'Opet',
  'isim': 'Opet Çankaya',
  'il': 'ANKARA',
  'ilce': 'CANKAYA',
  'enlem': 39.931,
  'boylam': 32.851,
  'aktif': true,
  'visibility_status': 'visible',
  'fiyatlar': <Object>[],
};

GoogleMap _harita(WidgetTester tester) =>
    tester.widget<GoogleMap>(find.byType(GoogleMap, skipOffstage: false));

/// İstasyon sorgularının merkezleri ve yarıçapları.
final _sorgular = <LatLng>[];
final _yaricaplar = <num>[];

/// Yakındaki istasyonlar; boşsa istek düşer.
List<Object>? _istasyonlar;

Future<http.Response> _sunucu(http.Request istek) async {
  final yakindakiler = istek.url.path.endsWith('get_nearby_stations');
  if (yakindakiler) {
    final {
      'lat': num enlem,
      'lng': num boylam,
      'max_dist_meters': num yaricap
    } = jsonDecode(istek.body) as Map;
    _sorgular.add(LatLng(enlem.toDouble(), boylam.toDouble()));
    _yaricaplar.add(yaricap);
    if (_istasyonlar == null) throw http.ClientException('ağ yok');
  }
  return http.Response(
      jsonEncode(yakindakiler ? _istasyonlar : <Object>[]), 200,
      request: istek,
      headers: {'content-type': 'application/json; charset=utf-8'});
}

/// Haritayı kurar. [gorunur] kapanınca başka sekme açılmış gibi gizlenir.
Future<SahteDokunarakGezinme> _kur(
  WidgetTester tester, {
  SahteKonumServisi? telefon,
  HaritaBagi? geri,
  ValueNotifier<bool>? gorunur,
  DateTime Function() saat = DateTime.now,
}) async {
  _sorgular.clear();
  _yaricaplar.clear();
  _istasyonlar = [_istasyon];
  if (telefon == null) SahteKonumServisi.kur();
  final okuyucu = SahteDokunarakGezinme.kur(tester);
  final kanallar = tester.binding.defaultBinaryMessenger;
  // Haritanın yerel görünümü testte yok: kuruluşu sürüyor görünür.
  kanallar.setMockMethodCallHandler(
      SystemChannels.platform_views, (_) => Completer<Object?>().future);
  SharedPreferences.setMockInitialValues({});
  // İstemcinin JSON çözen isolate'ı sahte saatte başlayamaz.
  await tester.runAsync(() async => SupabaseIstemcisi.testIcin(SupabaseClient(
      'https://ornek.supabase.co', 'anahtar',
      httpClient: MockClient(_sunucu))));
  await tester.pumpWidget(await saglayicilarla(
    Provider.value(
      value: geri ?? HaritaBagi(),
      child: MaterialApp(
        theme: PanoTema.acik(),
        home: ValueListenableBuilder(
          valueListenable: gorunur ?? ValueNotifier(true),
          builder: (_, acik, harita) => IndexedStack(
              index: acik ? 0 : 1, children: [harita!, const SizedBox()]),
          child: HaritaEkrani(saat: saat),
        ),
      ),
    ),
    istemci: SahteSunucu({}).istemci,
  ));
  return okuyucu;
}

/// Ağ yanıtı ve işaretçi resimleri gerçek zamanda gelir: [oldu] doğru olana
/// ya da süre bitene kadar ikisi de ilerletilir.
Future<void> _bekle(WidgetTester tester, bool Function() oldu) async {
  for (var i = 0; i < 40 && !oldu(); i++) {
    await tester
        .runAsync(() => Future<void>.delayed(const Duration(milliseconds: 15)));
    await tester.pump(const Duration(milliseconds: 100));
  }
}

/// Olmaması gereken bir istek için yeterince bekler.
Future<void> _biraz(WidgetTester tester) async {
  var tur = 0;
  await _bekle(tester, () => tur++ == 12);
}

Future<void> _isaretcileriBekle(WidgetTester tester) =>
    _bekle(tester, () => _harita(tester).markers.isNotEmpty);

void main() {
  testWidgets(
      'GPS yalnızca harita görünürken açık; geri tuşu istasyon panelini kapatır',
      (tester) async {
    final geri = HaritaBagi();
    final gorunur = ValueNotifier(true);
    await _kur(tester, geri: geri, gorunur: gorunur);
    await _isaretcileriBekle(tester);

    expect(_harita(tester).myLocationEnabled, isTrue);
    gorunur.value = false;
    await tester.pump();
    expect(_harita(tester).myLocationEnabled, isFalse);
    gorunur.value = true;
    await tester.pump();
    expect(_harita(tester).myLocationEnabled, isTrue);

    expect(geri.geri!(), isFalse);
    _harita(tester).markers.single.onTap!();
    await tester.pump();
    expect(find.byType(IstasyonPaneli), findsOneWidget);
    expect(geri.geri!(), isTrue);
    await tester.pump();
    expect(find.byType(IstasyonPaneli), findsNothing);

    // Harita, konum bulunduktan sonra hazır oldu: kamera yine oraya gider.
    final harita = _SahteHarita();
    _harita(tester).onMapCreated!(harita);
    expect(harita.hareket, 1);
  });

  testWidgets('konum aranırken haritayı kaydıran orada kalır', (tester) async {
    final son = Completer<Position?>();
    final telefon = SahteKonumServisi.kur()..son = son.future;
    await _kur(tester, telefon: telefon);
    await tester.pump();
    final harita = _SahteHarita();
    _harita(tester).onMapCreated!(harita);
    // Yerel görünüm kurulmadığı için dokunuş ona ulaşmaz; dinleyici çağrılır.
    tester
        .widget<Listener>(find
            .ancestor(
                of: find.byType(GoogleMap), matching: find.byType(Listener))
            .first)
        .onPointerDown!(const PointerDownEvent());
    _harita(tester).onCameraMove!(const CameraPosition(target: _izmir));
    son.complete(konumu(_ankara));
    await _isaretcileriBekle(tester);

    expect(_sorgular, [_izmir]);
    expect(harita.hareket, 0);
  });

  testWidgets('konum aranırken istasyona giden orada kalır', (tester) async {
    final son = Completer<Position?>();
    final telefon = SahteKonumServisi.kur()..son = son.future;
    await _kur(tester, telefon: telefon);
    await tester.pump();
    final harita = _SahteHarita();
    _harita(tester).onMapCreated!(harita);
    await tester.tap(find.byType(HaritaAramaAlani));
    await tester.pump();
    tester
        .widget<IstasyonAramaSayfasi>(find.byType(IstasyonAramaSayfasi))
        .onStationSelected(Station.fromJson(_istasyon));
    expect(harita.hareket, 1);
    son.complete(konumu(_ankara));
    await _isaretcileriBekle(tester);

    expect(harita.hareket, 1);
  });

  late SahteDokunarakGezinme okuyucu;

  /// Haritayı kurar, Ankara'daki istasyon çizilene kadar bekler.
  Future<_SahteHarita> hazir(WidgetTester tester,
      {SahteKonumServisi? telefon,
      ValueNotifier<bool>? gorunur,
      DateTime Function() saat = DateTime.now}) async {
    okuyucu =
        await _kur(tester, telefon: telefon, gorunur: gorunur, saat: saat);
    await _isaretcileriBekle(tester);
    final harita = _SahteHarita();
    _harita(tester).onMapCreated!(harita);
    return harita;
  }

  /// Kamera durur; bekleyen istek varsa gider.
  Future<void> kameraDursun(WidgetTester tester) async {
    _harita(tester).onCameraIdle!();
    await _biraz(tester);
  }

  Future<void> oneGel(WidgetTester tester) async {
    for (final durum in const [
      AppLifecycleState.inactive,
      AppLifecycleState.hidden,
      AppLifecycleState.inactive,
      AppLifecycleState.resumed,
    ]) {
      tester.binding.handleAppLifecycleStateChanged(durum);
    }
    await _biraz(tester);
  }

  testWidgets('sürüş takibi 30 km çeker; dar görünen alan onu ezmez',
      (tester) async {
    final akis = StreamController<Position>();
    addTearDown(akis.close);
    final telefon = SahteKonumServisi.kur()..akis = akis.stream;
    await hazir(tester, telefon: telefon);
    // Sürüşten hemen önceki kaydırmanın isteği daha gitmemiş olabilir.
    _harita(tester).onCameraIdle!();
    await tester.pump();
    await tester.tap(find.byTooltip('Sürüş takibini aç'));
    await _biraz(tester);
    expect(_yaricaplar.last, 30000);
    final onceki = _yaricaplar.length;

    await kameraDursun(tester);
    expect(_yaricaplar, hasLength(onceki));
    expect(find.text('Sürüş takibi açık'), findsOneWidget);

    await tester.tap(find.byTooltip('Sürüş takibini kapat').first);
    await tester.pump();
    await kameraDursun(tester);
    expect(_yaricaplar.last, lessThan(30000), reason: 'takip kapandı');
  });

  testWidgets('sürüş takibi arka planda konumu, başka sekmede ekranı bırakır',
      (tester) async {
    final akis = StreamController<Position>.broadcast();
    addTearDown(akis.close);
    final ekran = <Object?>[];
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
        SurusModuDenetleyicisi.ekranKanali,
        (cagri) async => ekran.add(cagri.arguments));
    final bag = HaritaBagi();
    final gorunur = ValueNotifier(true);
    await _kur(tester,
        telefon: SahteKonumServisi.kur()..akis = akis.stream,
        geri: bag,
        gorunur: gorunur);
    await _isaretcileriBekle(tester);
    await tester.tap(find.byTooltip('Sürüş takibini aç'));
    await _biraz(tester);
    expect((bag.surusAcik.value, akis.hasListener), (true, true));

    for (final durum in [
      AppLifecycleState.inactive,
      AppLifecycleState.hidden
    ]) {
      tester.binding.handleAppLifecycleStateChanged(durum);
    }
    expect(akis.hasListener, isFalse);
    for (final durum in [
      AppLifecycleState.inactive,
      AppLifecycleState.resumed
    ]) {
      tester.binding.handleAppLifecycleStateChanged(durum);
    }
    expect(akis.hasListener, isTrue);

    gorunur.value = false;
    await tester.pump();
    expect((bag.surusAcik.value, akis.hasListener), (true, true));
    gorunur.value = true;
    await tester.pump();
    await tester.tap(find.byTooltip('Sürüş takibini kapat').first);
    await _biraz(tester);
    expect(bag.surusAcik.value, isFalse);
    expect(ekran, [true, false, true, false]);
  });

  testWidgets('istek düşünce istasyonlar kalır, şerit yeniden dener',
      (tester) async {
    await hazir(tester);
    _istasyonlar = null;
    await kameraDursun(tester);
    expect(find.text('İstasyonlar yenilenemedi.'), findsOneWidget);
    expect(find.text('İstasyonlar okunamadı'), findsNothing);
    expect(_harita(tester).markers, isNotEmpty);

    _istasyonlar = [_istasyon];
    await tester.tap(find.text('Yeniden dene'));
    await _biraz(tester);
    expect(find.text('İstasyonlar yenilenemedi.'), findsNothing);
  });

  testWidgets('hiç istasyon yokken hata tek yerde yazar', (tester) async {
    await _kur(tester);
    _istasyonlar = null;
    await _biraz(tester);
    expect(find.text('İstasyonlar okunamadı'), findsOneWidget);
    expect(find.text('Yeniden dene'), findsOneWidget);

    _istasyonlar = [_istasyon];
    await oneGel(tester);
    await _biraz(tester);
    expect(find.text('İstasyonlar okunamadı'), findsNothing);
  });

  testWidgets('eskiyen fiyatlar öne gelince ve sekmeye dönünce tazelenir',
      (tester) async {
    var simdi = DateTime(2026, 12, 23, 22);
    final gorunur = ValueNotifier(true);
    await hazir(tester, gorunur: gorunur, saat: () => simdi);
    final ilk = _sorgular.length;
    await oneGel(tester);
    expect(_sorgular, hasLength(ilk), reason: 'fiyatlar taze');

    simdi = simdi.add(const Duration(hours: 9));
    await oneGel(tester);
    expect(_sorgular, hasLength(ilk + 1));
    expect(_sorgular.last, _sorgular.first, reason: 'aynı bölge');

    simdi = simdi.add(const Duration(minutes: 10));
    gorunur.value = false;
    await tester.pump();
    await oneGel(tester);
    expect(_sorgular, hasLength(ilk + 1), reason: 'başka sekme açık');
    gorunur.value = true;
    await _biraz(tester);
    expect(_sorgular, hasLength(ilk + 2));
  });

  testWidgets('kalıcı rette ayarlara gider, izin verilince şerit kalkar',
      (tester) async {
    final telefon = SahteKonumServisi.kur()
      ..izin = LocationPermission.denied
      ..yanit = LocationPermission.deniedForever;
    await _kur(tester, telefon: telefon);
    await _isaretcileriBekle(tester);
    await tester.tap(find.byTooltip('Sürüş takibini aç'));
    await tester.pump();
    await tester.pump();
    expect(find.text('Sürüş takibi için konum iznini ayarlardan aç.'),
        findsOneWidget);
    await tester.tap(find.text('Ayarlar'));
    expect(telefon.acilanlar, ['uygulama']);

    telefon.izin = LocationPermission.whileInUse;
    await oneGel(tester);
    expect(find.textContaining('Sürüş takibi için'), findsNothing);
    expect(_harita(tester).myLocationEnabled, isTrue);
  });

  testWidgets('fiyatı bilinmeyen marka seçilince "kaydır" denmez',
      (tester) async {
    await _kur(tester);
    _istasyonlar = [
      {
        ..._istasyon,
        'fiyatlar': [
          {'yakit_tipi': 'Motorin', 'fiyat': '75,04', 'price_status': 'fresh'},
        ],
      }
    ];
    await _isaretcileriBekle(tester);
    await tester.tap(find.widgetWithText(FilterChip, 'Opet'));
    await _biraz(tester);
    expect(find.text('Opet istasyonlarının benzin fiyatını bilmiyoruz'),
        findsOneWidget);
  });

  testWidgets('süzgeç dışındaki istasyon aranıp seçilince süzgeç kalkar',
      (tester) async {
    await hazir(tester);
    await tester.tap(find.widgetWithText(FilterChip, 'Shell'));
    await tester.pump();
    await tester.tap(find.byType(HaritaAramaAlani));
    await tester.pump();
    tester
        .widget<IstasyonAramaSayfasi>(find.byType(IstasyonAramaSayfasi))
        .onStationSelected(Station.fromJson(_istasyon));
    await tester.pump();
    expect(
        tester
            .widgetList<FilterChip>(find.byType(FilterChip))
            .any((c) => c.selected && (c.label as Text).data == 'Shell'),
        isFalse);
    expect(find.byType(IstasyonPaneli), findsOneWidget);
    await _biraz(tester);
  });

  testWidgets('aramadan seçilen istasyon seçili yakıtı satmasa da işaretlenir',
      (tester) async {
    await _kur(tester);
    // Kalabalık bölge: seyreltme fiyatsız istasyonu komşularına yeğlemez.
    _istasyonlar = [
      for (var i = 100; i < 140; i++)
        {
          ..._istasyon,
          'id': i,
          'enlem': 39.931 + (i - 100) * 0.0001,
          'fiyatlar': [
            {'yakit_tipi': 'Motorin', 'fiyat': '80', 'price_status': 'fresh'},
            {
              'yakit_tipi': 'Kursunsuz 95',
              'fiyat': '77',
              'price_status': 'fresh'
            },
          ],
        },
    ];
    await _isaretcileriBekle(tester);
    Set<String> isaretler() =>
        {for (final m in _harita(tester).markers) m.markerId.value};
    expect(isaretler(), isNot(contains('9')));
    await tester.tap(find.byType(HaritaAramaAlani));
    await tester.pump();
    tester
        .widget<IstasyonAramaSayfasi>(find.byType(IstasyonAramaSayfasi))
        .onStationSelected(Station.fromJson({
          ..._istasyon,
          'id': 9,
          'fiyatlar': [
            {'yakit_tipi': 'LPG', 'fiyat': '35', 'price_status': 'fresh'},
          ],
        }));
    await tester.runAsync(
        () => Future<void>.delayed(const Duration(milliseconds: 300)));
    await _biraz(tester);
    expect(isaretler(), contains('9'));
  });

  /// Telefonun ekran okuyucusunu açar ya da kapatır.
  Future<void> ekranOkuyucu(WidgetTester tester, bool acik) async {
    okuyucu.bildir(acik);
    await tester.pump();
    await tester.pump();
  }

  testWidgets('başka bir erişilebilirlik hizmeti haritayı kaldırmaz',
      (tester) async {
    await hazir(tester);
    tester.platformDispatcher.accessibilityFeaturesTestValue =
        const FakeAccessibilityFeatures(accessibleNavigation: true);
    addTearDown(tester.platformDispatcher.clearAccessibilityFeaturesTestValue);
    await tester.pump();
    expect(find.byType(GoogleMap), findsOneWidget);
    expect(okuyucu.dinleniyor, isTrue);
    await tester.pumpWidget(const SizedBox());
    await tester.pump();
    expect(okuyucu.dinleniyor, isFalse, reason: 'ekran kapandı');
  });

  testWidgets('ekran okuyucu açılınca harita kalkar, arama ve panel çalışır',
      (tester) async {
    final telefon = SahteKonumServisi.kur()
      ..izin = LocationPermission.denied
      ..yanit = LocationPermission.denied;
    final harita = await hazir(tester, telefon: telefon);
    expect(find.textContaining('Haritayı kaydırarak'), findsOneWidget);

    await ekranOkuyucu(tester, true);
    expect(find.byType(GoogleMap), findsNothing);
    expect(find.byType(HaritaYerineArama), findsOneWidget);
    expect(find.text('Konum izni yok.'), findsOneWidget,
        reason: 'kaydırılacak harita yok');

    // Kalkan haritanın kamerasına dokunulmaz.
    final hareket = harita.hareket;
    await tester.tap(find.byType(HaritaAramaAlani));
    await tester.pump();
    tester
        .widget<IstasyonAramaSayfasi>(find.byType(IstasyonAramaSayfasi))
        .onStationSelected(Station.fromJson(_istasyon));
    await tester.pump();
    Navigator.of(tester.element(find.byType(IstasyonAramaSayfasi))).pop();
    await tester.pump();
    await tester.pump(const Duration(seconds: 1));
    expect(find.byType(IstasyonPaneli), findsOneWidget);
    expect(find.byType(HaritaYerineArama), findsNothing,
        reason: 'panelin arkasında kalmasın');
    final arama = find.semantics.byLabel('İstasyon, marka ya da yer ara');
    expect(arama, findsNothing, reason: 'odak panele gitsin');
    expect(find.semantics.byLabel('Yol tarifi'), findsOne);
    await tester.tap(find.byTooltip('Kapat'));
    await tester.pump();
    expect(arama, findsOne);
    expect(harita.hareket, hareket);

    await ekranOkuyucu(tester, false);
    expect(find.byType(GoogleMap), findsOneWidget);
    expect(find.byType(HaritaYerineArama), findsNothing);
    await _biraz(tester);
  });

  testWidgets('ekran okuyucu arka planda açılıp kapanınca harita bağlı kalır',
      (tester) async {
    final harita = await hazir(tester);
    // Arka planda kare çizilmez, harita da sökülmez.
    okuyucu
      ..bildir(true)
      ..bildir(false);
    await tester.pump();
    await tester.pump();
    expect(find.byType(GoogleMap), findsOneWidget);
    final hareket = harita.hareket;
    await tester.tap(find.byTooltip('Konumuma git'));
    await _biraz(tester);
    expect(harita.hareket, greaterThan(hareket));
  });

  testWidgets('harita kaldığı yerden yeniden kurulur', (tester) async {
    await hazir(tester);
    _harita(tester)
        .onCameraMove!(const CameraPosition(target: _izmir, zoom: 15));
    await ekranOkuyucu(tester, true);
    await ekranOkuyucu(tester, false);
    expect(_harita(tester).initialCameraPosition,
        const CameraPosition(target: _izmir, zoom: 15));
    await _biraz(tester);
  });

  for (final yazi in [1.0, 2.0]) {
    testWidgets('yatayda şeridin düğmeleri örtülmez, yazı ×$yazi',
        (tester) async {
      tester.view
        ..physicalSize = const Size(891, 411)
        ..devicePixelRatio = 1;
      tester.platformDispatcher.textScaleFactorTestValue = yazi;
      addTearDown(tester.view.reset);
      addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
      final telefon = SahteKonumServisi.kur()
        ..izin = LocationPermission.denied
        ..yanit = LocationPermission.denied;
      await hazir(tester, telefon: telefon);
      final konumum = tester.getRect(find.byTooltip('Konumuma git'));
      // Kartın kendisi; çevresindeki boşluk değil.
      double sagi(Type serit) => tester
          .getRect(find
              .descendant(
                  of: find.byType(serit), matching: find.byType(Material))
              .first)
          .right;
      expect(sagi(HaritaDurumSeridi), lessThan(konumum.left));

      telefon.izin = LocationPermission.whileInUse;
      await tester.tap(find.byTooltip('Sürüş takibini aç'));
      await _biraz(tester);
      expect(sagi(SurusSeridi), lessThan(konumum.left));
      // Kullanıcının yeri, dolgunun altında kalan alanın ortasındadır.
      final dolgu = _harita(tester).padding.top;
      if (yazi == 1) {
        expect((dolgu + tester.getSize(find.byType(GoogleMap)).height) / 2,
            greaterThan(tester.getRect(find.byType(SurusSeridi)).bottom + 24),
            reason: 'konum noktası şeridin arkasında kalmasın');
      }
      await tester.tap(find.descendant(
          of: find.byType(SurusSeridi),
          matching: find.byTooltip('Sürüş takibini kapat')));
      await tester.pump();
      expect(find.byType(SurusSeridi), findsNothing);
      expect(_harita(tester).padding.top, 0);
      expect(tester.takeException(), isNull);
    });
  }

  testWidgets('konum aranırken düğmede bekleme görünür', (tester) async {
    final son = Completer<Position?>();
    await _kur(tester, telefon: SahteKonumServisi.kur()..son = son.future);
    await tester.pump();
    expect(find.byTooltip('Konumun aranıyor'), findsOneWidget);
    son.complete(konumu(_ankara));
    await _isaretcileriBekle(tester);
    expect(find.byTooltip('Konumun aranıyor'), findsNothing);
    expect(find.byTooltip('Konumuma git'), findsOneWidget);
  });
}
