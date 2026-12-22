import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/harita/harita_konum_denetleyicisi.dart';
import 'package:fullet_flutter/features/harita/harita_konumu.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

const _istanbul = LatLng(41.0082, 28.9784);
const _ankara = LatLng(39.93, 32.85);
const _ankaraKesin = LatLng(39.92, 32.86);
const _izmir = LatLng(38.42, 27.14);

/// Kamerayı kaydeden sahte harita: `taşı` ilk yerleşim, `kay` canlandırmalı.
class _SahteHarita implements GoogleMapController {
  final hareketler = <(String, String)>[];

  @override
  Future<void> animateCamera(CameraUpdate cameraUpdate,
          {Duration? duration}) async =>
      hareketler.add(('kay', '${cameraUpdate.toJson()}'));

  @override
  Future<void> moveCamera(CameraUpdate cameraUpdate) async =>
      hareketler.add(('taşı', '${cameraUpdate.toJson()}'));

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

(String, String) _kay(LatLng yer, double yakinlik, [String nasil = 'kay']) => (
      nasil,
      '${CameraUpdate.newCameraPosition(CameraPosition(target: yer, zoom: yakinlik)).toJson()}',
    );

class _Duzenek {
  _Duzenek({
    this.engel,
    LatLng? son,
    Future<LatLng?> Function()? il,
    Future<BulunanKonum?> Function()? ara,
    bool haritaHazir = true,
  }) {
    konum = HaritaKonumDenetleyicisi(
      ilMerkezi: il ?? () async => null,
      izinEngeli: () async => engel,
      sonBilinen: () async => son,
      konumAra: ara ??
          () async => const BulunanKonum(_ankaraKesin, KonumDurumu.precise, 13),
    );
    if (haritaHazir) konum.haritaHazir(harita);
  }

  KonumDurumu? engel;
  final harita = _SahteHarita();
  late final HaritaKonumDenetleyicisi konum;
}

void main() {
  test('son bilinen konuma gider; il sorulmaz', () async {
    final d = _Duzenek(son: _ankara, il: () async => fail('il soruldu'));

    expect(await d.konum.bilinenYereGit(), isTrue);
    expect((d.konum.yer, d.konum.durum), (_ankara, KonumDurumu.fallback));
    expect(d.konum.kameraMerkezi, _ankara);
    expect(d.harita.hareketler, [_kay(_ankara, 12)]);
  });

  test('izin yoksa seçili ile gider, konum bilinmiyor kalır', () async {
    final d = _Duzenek(
        engel: KonumDurumu.denied, son: _ankara, il: () async => _izmir);

    expect(await d.konum.bilinenYereGit(), isFalse);
    expect((d.konum.yer, d.konum.durum), (_izmir, KonumDurumu.denied));
    expect(d.harita.hareketler, [_kay(_izmir, 11)]);
  });

  test('ne konum ne il varsa İstanbul\'da kalır', () async {
    final d = _Duzenek();

    await d.konum.bilinenYereGit();
    expect(d.konum.kameraMerkezi, _istanbul);
    expect(d.harita.hareketler, isEmpty);
  });

  test('harita hazır değilken istenen kamera hazır olunca bir kez uygulanır',
      () async {
    final d = _Duzenek(son: _ankara, haritaHazir: false);

    await d.konum.bilinenYereGit();
    await d.konum.kesinKonumaGit();
    expect(d.harita.hareketler, isEmpty);

    d.konum.haritaHazir(d.harita);
    d.konum.haritaHazir(d.harita);
    expect(d.harita.hareketler, [_kay(_ankaraKesin, 13, 'taşı')]);
  });

  test('il aranırken haritayı kaydıranın kamerası geri çekilmez', () async {
    final il = Completer<LatLng?>();
    final d = _Duzenek(engel: KonumDurumu.denied, il: () => il.future);

    final gidis = d.konum.bilinenYereGit();
    await pumpEventQueue();
    d.konum
      ..kullaniciYonetiyor()
      ..kameraKaydi(_ankara);
    il.complete(_izmir);
    await gidis;

    expect(d.harita.hareketler, isEmpty);
    // İstasyonlar kullanıcının baktığı yer için çekilir.
    expect(d.konum.kameraMerkezi, _ankara);
  });

  test('kesin konum aranırken dokunana konumu işlenir, kamera kımıldamaz',
      () async {
    final arama = Completer<BulunanKonum?>();
    final d = _Duzenek(ara: () => arama.future);

    final gidis = d.konum.kesinKonumaGit();
    d.konum.kullaniciYonetiyor();
    arama.complete(const BulunanKonum(_ankaraKesin, KonumDurumu.precise, 13));
    await gidis;

    expect((d.konum.yer, d.konum.durum), (_ankaraKesin, KonumDurumu.precise));
    expect(d.harita.hareketler, isEmpty);
  });

  test('kesin konum bulunamazsa bilinen konum silinmez, bilinmiyorsa söylenir',
      () async {
    final bilinen = _Duzenek(son: _ankara, ara: () async => null);
    await bilinen.konum.bilinenYereGit();
    await bilinen.konum.kesinKonumaGit();
    expect(bilinen.konum.durum, KonumDurumu.fallback);

    final bilinmeyen = _Duzenek(ara: () async => null);
    await bilinmeyen.konum.kesinKonumaGit();
    expect(bilinmeyen.konum.durum, KonumDurumu.bulunamadi);
  });

  test('"Konumuma git" bilinen konuma hemen gider, sonra tazesine', () async {
    final arama = Completer<BulunanKonum?>();
    final d = _Duzenek(son: _ankara, ara: () => arama.future);
    await d.konum.bilinenYereGit();
    d.harita.hareketler.clear();
    // Eski dokunuşlar yeni isteği engellemez.
    d.konum.kullaniciYonetiyor();

    final gidis = d.konum.konumumaGit();
    expect(d.harita.hareketler, [_kay(_ankara, 14)]);
    arama.complete(const BulunanKonum(_ankaraKesin, KonumDurumu.precise, 13));
    await gidis;
    expect(d.harita.hareketler.last, _kay(_ankaraKesin, 14));
  });

  test('"Konumuma git" konum bilinmiyorsa izni yeniden ister', () async {
    final d = _Duzenek(engel: KonumDurumu.denied);
    await d.konum.konumumaGit();
    expect(d.konum.durum, KonumDurumu.denied);
    expect(d.harita.hareketler, isEmpty);

    d.engel = null;
    await d.konum.konumumaGit();
    expect(d.konum.durum, KonumDurumu.precise);
    expect(d.harita.hareketler, [_kay(_ankaraKesin, 13)]);
  });

  test('ekran kapandıktan sonra gelen konum yok sayılır', () async {
    final arama = Completer<BulunanKonum?>();
    final d = _Duzenek(ara: () => arama.future);
    final gidis = d.konum.kesinKonumaGit();
    d.konum.dispose();
    arama.complete(const BulunanKonum(_ankaraKesin, KonumDurumu.precise, 13));
    await gidis;

    expect(d.harita.hareketler, isEmpty);
  });
}
