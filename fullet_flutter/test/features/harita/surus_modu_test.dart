import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/harita/surus_modu.dart';
import 'package:geolocator/geolocator.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

Position _konum(double lat, double lng) => Position(
      latitude: lat,
      longitude: lng,
      timestamp: DateTime(2026, 12, 22),
      accuracy: 5,
      altitude: 0,
      altitudeAccuracy: 0,
      heading: 0,
      headingAccuracy: 0,
      speed: 0,
      speedAccuracy: 0,
    );

/// Sahte GPS ve sahte harita ile kurulmuş denetleyici; ekrana giden her
/// çağrıyı kaydeder.
class _Duzenek {
  _Duzenek({bool izinVar = true, Future<Position>? anlik}) {
    akis = StreamController<Position>(
      onListen: () => dinleniyor = true,
      onCancel: () => dinleniyor = false,
    );
    denetleyici = SurusModuDenetleyicisi(
      konumIzniniSagla: () async => izinVar,
      // Ekrandaki kuralın sadeleştirilmişi: 30. enlemin altı Türkiye değil.
      turkiyeKonumu: (p) =>
          p.latitude < 30 ? null : LatLng(p.latitude, p.longitude),
      konumDegisti: konumlar.add,
      bolgeyiCek: (center,
          {required maxDistMeters, required maxResults}) async {
        cekimler.add((center, maxDistMeters, maxResults));
      },
      haritaDenetleyicisi: () => null,
      yakinlastirma: () => 12,
      anlikKonum: () => anlik ?? Future.value(_konum(41.0, 29.0)),
      konumAkisi: (_) => akis.stream,
    );
  }

  late final StreamController<Position> akis;
  late final SurusModuDenetleyicisi denetleyici;
  bool dinleniyor = false;
  final konumlar = <LatLng>[];
  final cekimler = <(LatLng, double, int)>[];
}

void main() {
  test('başlayınca konumu uygular, 30 km bölge çeker ve akışı dinler',
      () async {
    final d = _Duzenek();
    await d.denetleyici.baslat();

    expect(d.denetleyici.acik, isTrue);
    expect(d.denetleyici.basliyor, isFalse);
    expect(d.denetleyici.hata, isNull);
    expect(d.konumlar, [const LatLng(41.0, 29.0)]);
    expect(d.cekimler, [(const LatLng(41.0, 29.0), 30000.0, 300)]);
    expect(d.dinleniyor, isTrue);
    d.denetleyici.dispose();
  });

  test('dispose konum akışı aboneliğini kapatır', () async {
    final d = _Duzenek();
    await d.denetleyici.baslat();
    expect(d.dinleniyor, isTrue);

    d.denetleyici.dispose();
    expect(d.dinleniyor, isFalse);
  });

  test('durdur aboneliği kapatır ve durumu sıfırlar', () async {
    final d = _Duzenek();
    await d.denetleyici.baslat();
    var bildirim = 0;
    d.denetleyici.addListener(() => bildirim++);

    d.denetleyici.durdur();
    expect(d.dinleniyor, isFalse);
    expect(d.denetleyici.acik, isFalse);
    expect(bildirim, 1);
    d.denetleyici.dispose();
  });

  test('izin yoksa açılmaz ve nedenini söyler', () async {
    final d = _Duzenek(izinVar: false);
    await d.denetleyici.baslat();

    expect(d.denetleyici.acik, isFalse);
    expect(d.denetleyici.basliyor, isFalse);
    expect(d.denetleyici.hata, 'Konum izni olmadan sürüş takibi açılamaz.');
    expect(d.dinleniyor, isFalse);
    d.denetleyici.dispose();
  });

  test('akıştan gelen konum uygulanır; Türkiye dışı konum yok sayılır',
      () async {
    final d = _Duzenek();
    await d.denetleyici.baslat();

    d.akis.add(_konum(41.05, 29.05));
    d.akis.add(_konum(10.0, 10.0));
    await pumpEventQueue();

    expect(d.konumlar, [const LatLng(41.0, 29.0), const LatLng(41.05, 29.05)]);
    // 45 saniye dolmadan bölge yeniden çekilmez.
    expect(d.cekimler, hasLength(1));
    d.denetleyici.dispose();
  });

  test('ekran kapandıktan sonra dönen konum ekrana dokunmaz', () async {
    final anlik = Completer<Position>();
    final d = _Duzenek(anlik: anlik.future);
    final baslama = d.denetleyici.baslat();
    await pumpEventQueue();

    d.denetleyici.dispose();
    anlik.complete(_konum(41.0, 29.0));
    await baslama;

    expect(d.konumlar, isEmpty);
    expect(d.cekimler, isEmpty);
    expect(d.dinleniyor, isFalse);
  });
}
