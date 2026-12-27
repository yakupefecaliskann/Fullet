import 'dart:async';

import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/harita/harita_konumu.dart';
import 'package:geolocator/geolocator.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

import '../../destek/sahte_konum_servisi.dart';

Position _konum(double lat, double lng) => Position(
      latitude: lat,
      longitude: lng,
      timestamp: DateTime(2026, 12, 22),
      accuracy: 5000,
      altitude: 0,
      altitudeAccuracy: 0,
      heading: 0,
      headingAccuracy: 0,
      speed: 0,
      speedAccuracy: 0,
    );

const _ankara = LatLng(39.93, 32.85);
const _izmir = LatLng(38.42, 27.14);
const _trabzon = LatLng(41.0, 39.72);
final _paris = _konum(48.85, 2.35);

Position _yer(LatLng y) => _konum(y.latitude, y.longitude);

/// Kademelere ayrı yanıt veren sahte GPS; hangi doğrulukla sorulduğunu
/// kaydeder. Yanıtı verilmeyen doğruluk hata döner.
class _SahteGps {
  _SahteGps({this.orta, this.dusuk, this.sonBilinen});

  final Future<Position> Function()? orta;
  final Future<Position> Function()? dusuk;
  final Future<Position?> Function()? sonBilinen;
  final sorulan = <Object>[];

  Future<BulunanKonum?> bul() => konumuBul(
        anlikKonum: (dogruluk, _) {
          sorulan.add(dogruluk);
          final yanit = switch (dogruluk) {
            LocationAccuracy.medium => orta,
            LocationAccuracy.low => dusuk,
            _ => null,
          };
          return yanit?.call() ?? Future.error(Exception('konum yok'));
        },
        sonBilinenKonum: () {
          sorulan.add('son bilinen');
          return sonBilinen?.call() ?? Future.value(null);
        },
      );
}

/// Hiç konum vermeyen cihaz; isteklerin Google servisini atlayıp atlamadığını
/// kaydeder.
class _KonumServisi extends GeolocatorPlatform {
  final googlesiz = <bool>[];
  final sureler = <Duration?>[];

  @override
  Future<Position> getCurrentPosition(
      {LocationSettings? locationSettings, String? requestId}) {
    sureler.add(locationSettings?.timeLimit);
    googlesiz.add((locationSettings! as AndroidSettings).forceLocationManager);
    return Future.error(const LocationServiceDisabledException());
  }

  @override
  Future<Position?> getLastKnownPosition(
          {bool forceLocationManager = false}) async =>
      null;
}

void _bulunanOlmali(
  BulunanKonum? bulunan,
  LatLng yer,
  KonumDurumu durum,
  double yakinlik,
) {
  expect(bulunan?.location, yer);
  expect(bulunan?.state, durum);
  expect(bulunan?.zoom, yakinlik);
}

void main() {
  test('Türkiye kutusundaki konum doğruluğu kötü olsa da kabul edilir', () {
    expect(turkiyeKonumu(_konum(39.93, 32.85)), const LatLng(39.93, 32.85));
    expect(turkiyeKonumu(_konum(35.5, 25.5)), const LatLng(35.5, 25.5));
    expect(turkiyeKonumu(_konum(42.5, 45.0)), const LatLng(42.5, 45.0));
  });

  test('kutunun dışındaki konum yok sayılır', () {
    expect(turkiyeKonumu(_konum(35.49, 32.0)), isNull);
    expect(turkiyeKonumu(_konum(42.51, 32.0)), isNull);
    expect(turkiyeKonumu(_konum(39.0, 25.49)), isNull);
    expect(turkiyeKonumu(_konum(39.0, 45.01)), isNull);
  });

  test('uzaklık yalnızca kesin ya da yaklaşık konumdan ölçülür', () {
    expect(KonumDurumu.values.where((d) => d.biliniyor),
        [KonumDurumu.precise, KonumDurumu.fallback]);
  });

  test('son bilinen yer: yoksa, okunamazsa ya da yurt dışındaysa null',
      () async {
    expect(await sonBilinenYer(() async => _yer(_ankara)), _ankara);
    expect(await sonBilinenYer(() async => null), isNull);
    expect(await sonBilinenYer(() async => _paris), isNull);
    expect(await sonBilinenYer(() => Future.error(Exception('yok'))), isNull);
    // `_yer` 22 Aralık 2026'dan: bir saatten eski.
    expect(
        await sonBilinenYer(() async => _yer(_ankara), Duration.zero), isNull);
  });

  group('izin', () {
    testWidgets('ret, kalıcı ret ve kapalı servis ayrılır', (tester) async {
      final telefon = SahteKonumServisi.kur();
      expect(await konumIzniEngeli(), isNull);
      expect(telefon.izinIstegi, 0, reason: 'izin varken sorulmaz');

      telefon.izin = telefon.yanit = LocationPermission.denied;
      expect(await konumIzniEngeli(iste: false), KonumDurumu.denied);
      expect(telefon.izinIstegi, 0);
      expect(await konumIzniEngeli(), KonumDurumu.denied);
      telefon.yanit = LocationPermission.deniedForever;
      expect(await konumIzniEngeli(), KonumDurumu.kaliciRed);
      telefon.servisAcik = false;
      expect(await konumIzniEngeli(), KonumDurumu.serviceOff);
    });

    testWidgets('seçim yapılmadan kapatılan ilk pencere kalıcı ret sayılmaz',
        (tester) async {
      izinGecmisiniSil();
      final telefon = SahteKonumServisi.kur()..izin = LocationPermission.denied;
      Future<KonumDurumu?> sor(Duration pencere) async {
        final yanit = telefon.bekleyenYanit = Completer();
        KonumDurumu? engel;
        unawaited(konumIzniEngeli().then((e) => engel = e));
        await tester.pump(pencere);
        yanit.complete(LocationPermission.deniedForever);
        await tester.pump();
        return engel;
      }

      expect(await sor(const Duration(seconds: 3)), KonumDurumu.denied);
      expect(await sor(const Duration(seconds: 3)), KonumDurumu.kaliciRed,
          reason: 'ikinci kez hoş görülmez');

      izinGecmisiniSil();
      expect(
          await sor(const Duration(milliseconds: 300)), KonumDurumu.kaliciRed,
          reason: 'pencere hiç görünmedi');
    });

    testWidgets('üst üste iki istek tek pencere açar', (tester) async {
      final telefon = SahteKonumServisi.kur()..izin = LocationPermission.denied;
      expect(await Future.wait([konumIzniEngeli(), konumIzniEngeli()]),
          [null, null]);
      expect(telefon.izinIstegi, 1);
    });

    testWidgets('pencere yanıtsız kapanırsa öne dönünce izin okunur',
        (tester) async {
      final telefon = SahteKonumServisi.kur()
        ..izin = LocationPermission.denied
        ..yanit = null;
      KonumDurumu? engel;
      unawaited(konumIzniEngeli().then((e) => engel = e));
      await tester.pump(const Duration(minutes: 1));
      expect(engel, isNull, reason: 'pencere hâlâ açık');

      tester.binding
        ..handleAppLifecycleStateChanged(AppLifecycleState.inactive)
        ..handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      await tester.pump(const Duration(seconds: 1));
      await tester.pump();
      expect(engel, KonumDurumu.denied);

      // Sonraki istek eskisini beklemez.
      telefon.yanit = LocationPermission.whileInUse;
      expect(await konumIzniEngeli(), isNull);
    });
  });

  group('konumuBul kademeleri', () {
    test('1: orta doğruluk yanıt verirse kesin konum, yakınlık 13', () async {
      final gps = _SahteGps(orta: () async => _yer(_ankara));

      _bulunanOlmali(await gps.bul(), _ankara, KonumDurumu.precise, 13);
      expect(gps.sorulan, [LocationAccuracy.medium]);
    });

    test('2: orta doğruluk alınamazsa düşük doğruluk, yaklaşık ve 12',
        () async {
      final gps = _SahteGps(dusuk: () async => _yer(_izmir));

      _bulunanOlmali(await gps.bul(), _izmir, KonumDurumu.fallback, 12);
      expect(gps.sorulan, [LocationAccuracy.medium, LocationAccuracy.low]);
    });

    test('ikinci kademe Google servisini atlar: pencere yinelenmez', () async {
      final servis = _KonumServisi();
      final asil = GeolocatorPlatform.instance;
      GeolocatorPlatform.instance = servis;
      addTearDown(() => GeolocatorPlatform.instance = asil);

      expect(await konumuBul(), isNull);
      expect(servis.googlesiz, [false, true]);
      // Eklenti de vazgeçsin; yoksa GPS açık kalır.
      expect(
          servis.sureler, const [Duration(seconds: 5), Duration(seconds: 4)]);
    });

    test('3: anlık konum yoksa son bilinen konum, yaklaşık ve 12', () async {
      final gps = _SahteGps(sonBilinen: () async => _yer(_trabzon));

      _bulunanOlmali(await gps.bul(), _trabzon, KonumDurumu.fallback, 12);
      expect(gps.sorulan,
          [LocationAccuracy.medium, LocationAccuracy.low, 'son bilinen']);
    });

    test('hiçbiri yoksa null', () async {
      final gps = _SahteGps(sonBilinen: () => Future.error(Exception('yok')));
      expect(await gps.bul(), isNull);
    });

    test('Türkiye dışı yanıt kademeyi geçersiz kılar, sonrakine inilir',
        () async {
      final gps = _SahteGps(
        orta: () async => _paris,
        dusuk: () async => _paris,
        sonBilinen: () async => _paris,
      );

      expect(await gps.bul(), isNull);
      expect(gps.sorulan, hasLength(3));
    });

    testWidgets('yanıt vermeyen kademe 5 ve 4 saniyede bırakılır',
        (tester) async {
      final gps = _SahteGps(
        orta: () => Completer<Position>().future,
        dusuk: () => Completer<Position>().future,
        sonBilinen: () async => _yer(_trabzon),
      );
      BulunanKonum? bulunan;
      unawaited(gps.bul().then((b) => bulunan = b));

      await tester.pump(const Duration(milliseconds: 4999));
      expect(gps.sorulan, [LocationAccuracy.medium]);
      await tester.pump(const Duration(milliseconds: 1));
      expect(gps.sorulan, [LocationAccuracy.medium, LocationAccuracy.low]);

      await tester.pump(const Duration(milliseconds: 3999));
      expect(bulunan, isNull);
      await tester.pump(const Duration(milliseconds: 1));
      _bulunanOlmali(bulunan, _trabzon, KonumDurumu.fallback, 12);
    });
  });
}
