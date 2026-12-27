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
      izinEngeli: ({bool iste = true}) async {
        if (iste) izinIstegi++;
        return bozuk ? throw Exception('etkinlik yok') : engel;
      },
      yaklasikMi: () async => yaklasik,
      kesinIste: () async => yaklasik = !kesinVerir,
      sonBilinen: () async => son,
      konumAra: ara ?? () async => _kesin,
    );
    if (haritaHazir) konum.haritaHazir(harita);
  }

  KonumDurumu? engel;
  bool bozuk = false;
  int izinIstegi = 0;
  bool yaklasik = false;

  /// Kullanıcı "kesin konum" penceresinde evet der mi?
  bool kesinVerir = true;
  final harita = _SahteHarita();
  late final HaritaKonumDenetleyicisi konum;
}

const _kesin = BulunanKonum(_ankaraKesin, KonumDurumu.precise, 13);

void main() {
  test('önce son bilinen konuma, sonra kesin konuma gider; il sorulmaz',
      () async {
    final d = _Duzenek(son: _ankara, il: () async => fail('il soruldu'));
    late (LatLng, LatLng, KonumDurumu) arada;

    await d.konum.konumaGit(
        bilinenYerde: () =>
            arada = (d.konum.kameraMerkezi, d.konum.yer, d.konum.durum));

    expect(arada, (_ankara, _ankara, KonumDurumu.fallback));
    expect((d.konum.yer, d.konum.durum), (_ankaraKesin, KonumDurumu.precise));
    expect(d.konum.kameraMerkezi, _ankaraKesin);
    expect(d.harita.hareketler, [_kay(_ankara, 12), _kay(_ankaraKesin, 13)]);
  });

  test('izin yoksa seçili ile gider, konum aranmaz', () async {
    final d = _Duzenek(
        engel: KonumDurumu.denied,
        son: _ankara,
        il: () async => _izmir,
        ara: () async => fail('konum arandı'));

    await d.konum.konumaGit();
    expect((d.konum.yer, d.konum.durum), (_izmir, KonumDurumu.denied));
    expect(d.harita.hareketler, [_kay(_izmir, 11)]);
  });

  test('ret geldikten sonra il beklenirken "aranıyor" denmez', () async {
    final il = Completer<LatLng?>();
    final d = _Duzenek(engel: KonumDurumu.denied, il: () => il.future);
    final arama = d.konum.konumaGit();
    expect(d.konum.araniyor, isTrue);
    await pumpEventQueue();
    expect((d.konum.durum, d.konum.araniyor), (KonumDurumu.denied, false));
    il.complete(_izmir);
    await arama;
  });

  test('ne konum ne il varsa İstanbul\'da kalır ve konumun olmadığı söylenir',
      () async {
    final d = _Duzenek(ara: () async => null);

    await d.konum.konumaGit();
    expect(d.konum.durum, KonumDurumu.bulunamadi);
    expect(d.konum.kameraMerkezi, _istanbul);
    expect(d.harita.hareketler, isEmpty);
  });

  test('kesin konum bulunamazsa bilinen konum kalır', () async {
    final d = _Duzenek(son: _ankara, ara: () async => null);
    await d.konum.konumaGit();
    expect((d.konum.yer, d.konum.durum), (_ankara, KonumDurumu.fallback));
  });

  test('harita hazır değilken istenen kamera hazır olunca bir kez uygulanır',
      () async {
    final d = _Duzenek(son: _ankara, haritaHazir: false);

    await d.konum.konumaGit();
    expect(d.harita.hareketler, isEmpty);

    d.konum.haritaHazir(d.harita);
    d.konum.haritaHazir(d.harita);
    expect(d.harita.hareketler, [_kay(_ankaraKesin, 13, 'taşı')]);
  });

  test('il aranırken haritayı kaydıranı kesin konum da geri çekmez', () async {
    final il = Completer<LatLng?>();
    final d = _Duzenek(il: () => il.future);
    late LatLng istasyonMerkezi;

    final gidis = d.konum
        .konumaGit(bilinenYerde: () => istasyonMerkezi = d.konum.kameraMerkezi);
    await pumpEventQueue();
    d.konum
      ..kullaniciYonetiyor()
      ..kameraKaydi(_ankara);
    il.complete(_izmir);
    await gidis;

    expect(d.harita.hareketler, isEmpty);
    // İstasyonlar kullanıcının baktığı yer için çekilir.
    expect(istasyonMerkezi, _ankara);
    expect((d.konum.yer, d.konum.durum), (_ankaraKesin, KonumDurumu.precise));
  });

  test('sürüş başladıktan sonra dönen eski arama yok sayılır', () async {
    final arama = Completer<BulunanKonum?>();
    final d = _Duzenek(ara: () => arama.future);
    final gidis = d.konum.konumaGit();
    await pumpEventQueue();
    d.konum.surusKonumuGeldi(_ankara);
    arama.complete(const BulunanKonum(_izmir, KonumDurumu.fallback, 12));
    await gidis;

    expect((d.konum.yer, d.konum.durum), (_ankara, KonumDurumu.precise));
    expect(d.harita.hareketler, isEmpty);
  });

  test('il merkezi sürüş konumunun yerine geçmez', () async {
    final il = Completer<LatLng?>();
    final d = _Duzenek(il: () => il.future, ara: () async => null);
    final gidis = d.konum.konumaGit();
    await pumpEventQueue();
    d.konum.surusKonumuGeldi(_ankara);
    il.complete(_izmir);
    await gidis;

    expect(d.konum.yer, _ankara);
    expect(d.harita.hareketler, isEmpty);
  });

  test('"Konumuma git" bilinen konuma hemen gider, sonra tazesine', () async {
    var arama = Completer<BulunanKonum?>()..complete(null);
    final d = _Duzenek(son: _ankara, ara: () => arama.future);
    await d.konum.konumaGit();
    d.harita.hareketler.clear();
    // Eski dokunuşlar yeni isteği engellemez.
    d.konum.kullaniciYonetiyor();

    arama = Completer();
    final gidis = d.konum.konumumaGit();
    expect(d.harita.hareketler, [_kay(_ankara, 14)]);
    arama.complete(_kesin);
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

  test('konum telefondan kapatıldıysa "Konumuma git" bunu söyler', () async {
    final d = _Duzenek();
    await d.konum.konumaGit();
    d.engel = KonumDurumu.serviceOff;
    await d.konum.konumumaGit();
    expect(d.konum.durum, KonumDurumu.serviceOff);
  });

  test('kesin izin yalnızca yaklaşık konumda istenir; verilmezse sürer',
      () async {
    final d = _Duzenek()..yaklasik = true;
    await d.konum.izniSagla();
    expect(d.konum.yaklasik, isTrue);
    expect(await d.konum.kesinIzniSagla(), isTrue);
    expect(d.konum.yaklasik, isFalse);

    d
      ..yaklasik = true
      ..kesinVerir = false;
    expect(await d.konum.kesinIzniSagla(), isTrue);
    expect(d.konum.yaklasik, isTrue);
  });

  group('öne gelince', () {
    test('izin ayarlardan verildiyse konuma gider', () async {
      final d = _Duzenek(engel: KonumDurumu.kaliciRed);
      await d.konum.konumaGit();
      d.engel = null;
      await d.konum.engeliYenidenOku();
      expect(d.konum.durum, KonumDurumu.precise);
    });

    test('izin verildi ama konum bulunamadı: "izin yok" denmez', () async {
      final d =
          _Duzenek(engel: KonumDurumu.kaliciRed, ara: () => Future.value(null));
      await d.konum.konumaGit();
      d.engel = null;
      await d.konum.engeliYenidenOku();
      expect(d.konum.durum, KonumDurumu.bulunamadi);
    });

    test('engel sürüyorsa ne sorar ne de söylediğini değiştirir', () async {
      final d = _Duzenek(engel: KonumDurumu.kaliciRed);
      await d.konum.konumaGit();
      d.engel = KonumDurumu.denied; // istemeden okununca böyle görünür
      await d.konum.engeliYenidenOku();
      expect(d.konum.durum, KonumDurumu.kaliciRed);
      expect(d.izinIstegi, 1);
    });

    test('izin okunamazsa söylediğini değiştirmez', () async {
      final d = _Duzenek(engel: KonumDurumu.kaliciRed);
      await d.konum.konumaGit();
      d.bozuk = true;
      await d.konum.engeliYenidenOku();
      expect(d.konum.durum, KonumDurumu.kaliciRed);
    });

    test('konum açıldıysa izin sorulur; bilinen konumda hiç bakılmaz',
        () async {
      final d = _Duzenek(engel: KonumDurumu.serviceOff);
      await d.konum.konumaGit();
      d.engel = KonumDurumu.denied;
      await d.konum.engeliYenidenOku();
      expect((d.konum.durum, d.izinIstegi), (KonumDurumu.denied, 2));

      d.engel = null;
      await d.konum.engeliYenidenOku();
      d.engel = KonumDurumu.serviceOff;
      await d.konum.engeliYenidenOku();
      expect(d.konum.durum, KonumDurumu.precise);
    });
  });

  test('izin okunamazsa istasyonlar yine istenir', () async {
    final d = _Duzenek()..bozuk = true;
    var istendi = false;
    await d.konum.konumaGit(bilinenYerde: () => istendi = true);
    expect((istendi, d.konum.durum), (true, KonumDurumu.bulunamadi));
  });

  test('ekran kapandıktan sonra gelen konum yok sayılır', () async {
    final arama = Completer<BulunanKonum?>();
    final d = _Duzenek(son: _ankara, ara: () => arama.future);
    final gidis = d.konum.konumaGit();
    await pumpEventQueue();
    d.harita.hareketler.clear();
    d.konum.dispose();
    arama.complete(_kesin);
    await gidis;
    expect(d.harita.hareketler, isEmpty);
  });
}
