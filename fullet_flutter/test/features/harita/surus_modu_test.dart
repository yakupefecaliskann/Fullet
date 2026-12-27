import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/harita/surus_modu.dart';
import 'package:geolocator/geolocator.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

import '../../destek/sahte_konum_servisi.dart';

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

// İstanbul'da başlangıç noktası ve ona göre ölçülü uzaklıklar (enlemde
// 0,001 derece yaklaşık 111 metre).
const _baslangic = LatLng(41.0, 29.0);
const _ikiKmKuzey = LatLng(41.018, 29.0); // ~2,0 km
const _yarimKmKuzey = LatLng(41.0045, 29.0); // ~0,5 km

/// Kamerayı kaydeden sahte harita. Denetleyici haritadan yalnızca
/// `animateCamera` kullanıyor; başka bir çağrı testi düşürür.
class _SahteHarita implements GoogleMapController {
  final hareketler = <CameraUpdate>[];

  @override
  Future<void> animateCamera(CameraUpdate cameraUpdate,
      {Duration? duration}) async {
    hareketler.add(cameraUpdate);
  }

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

/// Sahte GPS, saat ve harita ile kurulmuş denetleyici; ekrana giden her
/// çağrıyı kaydeder.
class _Duzenek {
  _Duzenek({
    Future<bool>? izin,
    bool izinVar = true,
    Future<Position> Function()? anlik,
    bool tekrarDinlenir = false,
  }) {
    void dinle() => dinleniyor = true;
    void birak() => dinleniyor = false;
    akis = tekrarDinlenir
        ? StreamController.broadcast(onListen: dinle, onCancel: birak)
        : StreamController(onListen: dinle, onCancel: birak);
    denetleyici = SurusModuDenetleyicisi(
      konumIzniniSagla: () => izin ?? Future.value(izinVar),
      konumDegisti: konumlar.add,
      bolgeyiCek: (center,
          {required maxDistMeters, required maxResults}) async {
        cekimler.add((center, maxDistMeters, maxResults));
      },
      haritaDenetleyicisi: () => harita,
      yakinlastirma: () => yakinlik,
      anlikKonum: () {
        anlikSorgu++;
        return anlik?.call() ??
            Future.value(_konum(_baslangic.latitude, _baslangic.longitude));
      },
      konumAkisi: (_) => akis.stream,
      saat: () => simdi,
      ekraniAcikTut: (acik) async => ekran.add(acik),
    )..addListener(() => bildirimler.add((
          denetleyici.acik,
          denetleyici.basliyor,
          denetleyici.hata,
        )));
  }

  late final StreamController<Position> akis;
  late final SurusModuDenetleyicisi denetleyici;
  final harita = _SahteHarita();
  bool dinleniyor = false;
  int anlikSorgu = 0;
  double yakinlik = 12;
  DateTime simdi = DateTime(2026, 12, 22, 9);
  final konumlar = <LatLng>[];

  /// Telefon ekranına verilen "açık kal" istekleri.
  final ekran = <bool>[];
  final cekimler = <(LatLng, double, int)>[];

  /// Her bildirimde dinleyicinin gördüğü (acik, basliyor, hata).
  final bildirimler = <(bool, bool, String?)>[];

  Future<void> konumGelsin(LatLng konum) async {
    akis.add(_konum(konum.latitude, konum.longitude));
    await pumpEventQueue();
  }
}

/// `animateCamera`'ya giden hareketin karşılaştırılabilir hâli.
Object? _kameraHedefi(LatLng hedef, double yakinlik) =>
    CameraUpdate.newCameraPosition(
            CameraPosition(target: hedef, zoom: yakinlik))
        .toJson();

void main() {
  test('başlayınca konumu uygular, 30 km bölge çeker ve akışı dinler',
      () async {
    final d = _Duzenek();
    await d.denetleyici.baslat();

    expect(d.denetleyici.acik, isTrue);
    expect(d.denetleyici.basliyor, isFalse);
    expect(d.denetleyici.hata, isNull);
    expect(d.konumlar, [_baslangic]);
    expect(d.cekimler, [(_baslangic, 30000.0, 300)]);
    expect(d.dinleniyor, isTrue);
    d.denetleyici.dispose();
  });

  test('dispose konum akışı aboneliğini kapatır', () async {
    final d = _Duzenek();
    await d.denetleyici.baslat();
    expect(d.dinleniyor, isTrue);

    d.denetleyici.dispose();
    expect(d.dinleniyor, isFalse);
    expect(d.ekran, [true, false]);
  });

  test('durdur aboneliği kapatır ve durumu sıfırlar', () async {
    final d = _Duzenek();
    await d.denetleyici.baslat();
    d.bildirimler.clear();

    d.denetleyici.durdur();
    expect(d.dinleniyor, isFalse);
    expect(d.denetleyici.acik, isFalse);
    expect(d.bildirimler, [(false, false, null)]);
    d.denetleyici.dispose();
    expect(d.ekran, [true, false], reason: 'takip yalnızca açıkken');
  });

  test('arka planda konum dinlenmez, dönünce sürer', () async {
    final d = _Duzenek(tekrarDinlenir: true);
    await d.denetleyici.baslat();
    d.denetleyici.duraklat();
    expect((d.dinleniyor, d.denetleyici.acik), (false, true));
    d.denetleyici.surdur();
    expect(d.dinleniyor, isTrue);

    d.denetleyici.durdur();
    d.denetleyici.surdur();
    expect(d.dinleniyor, isFalse, reason: 'kapatılan takip dönünce açılmaz');
    d.denetleyici.dispose();
  });

  test('konum beklenirken arka plana geçilirse dönünce dinlenir', () async {
    final konum = Completer<Position>();
    final d = _Duzenek(anlik: () => konum.future);
    final baslama = d.denetleyici.baslat();
    await pumpEventQueue();
    d.denetleyici.duraklat();
    konum.complete(_konum(_baslangic.latitude, _baslangic.longitude));
    await baslama;
    expect((d.dinleniyor, d.denetleyici.acik), (false, true));
    d.denetleyici.surdur();
    expect(d.dinleniyor, isTrue);
    d.denetleyici.dispose();
  });

  test('GPS bulunamazsa az önceki konumla başlar, eskisiyle başlamaz',
      () async {
    TestWidgetsFlutterBinding.ensureInitialized();
    for (final (yas, acilir) in [(30, true), (90, false)]) {
      final an = DateTime.now().subtract(Duration(seconds: yas));
      SahteKonumServisi.kur()
        ..zamanAsimi = true
        ..son = Future.value(konumu(_baslangic, an: an));
      final d = SurusModuDenetleyicisi(
        konumIzniniSagla: () async => true,
        konumDegisti: (_) {},
        bolgeyiCek: (_, {required maxDistMeters, required maxResults}) async {},
        haritaDenetleyicisi: () => null,
        yakinlastirma: () => 14,
      );
      await d.baslat();
      expect(d.acik, acilir, reason: '$yas sn önceki konum');
      d.dispose();
    }
  });

  test('başka sekmedeyken telefonun ekranı açık tutulmaz', () async {
    final d = _Duzenek();
    await d.denetleyici.baslat();
    d.denetleyici.haritaGorunurlugu(false);
    d.denetleyici.haritaGorunurlugu(true);
    d.denetleyici.durdur();
    expect(d.ekran, [true, false, true, false]);
    d.denetleyici.dispose();
  });

  test('konum beklenirken kapatılan takip kendiliğinden açılmaz', () async {
    final gps = Completer<Position>();
    final d = _Duzenek(anlik: () => gps.future);
    final baslama = d.denetleyici.baslat();
    await pumpEventQueue();
    d.denetleyici.durdur();
    gps.complete(_konum(_baslangic.latitude, _baslangic.longitude));
    await baslama;

    expect(d.denetleyici.acik, isFalse);
    expect(d.dinleniyor, isFalse);
    expect(d.ekran, isEmpty);
    d.denetleyici.dispose();
  });

  test('akıştan gelen konum uygulanır; Türkiye dışı konum yok sayılır',
      () async {
    final d = _Duzenek();
    await d.denetleyici.baslat();

    await d.konumGelsin(const LatLng(41.05, 29.05));
    await d.konumGelsin(const LatLng(10.0, 10.0));

    expect(d.konumlar, [_baslangic, const LatLng(41.05, 29.05)]);
    // Saat ilerlemedi: 45 saniye dolmadan bölge yeniden çekilmez.
    expect(d.cekimler, hasLength(1));
    d.denetleyici.dispose();
  });

  group('dinleyicinin gördüğü durum', () {
    test('başlarken "başlıyor", başlayınca "açık"', () async {
      final d = _Duzenek();
      await d.denetleyici.baslat();

      expect(d.bildirimler, [(false, true, null), (true, false, null)]);
      d.denetleyici.dispose();
    });

    test('izin yoksa açılmaz ve nedenini söyler', () async {
      final d = _Duzenek(izinVar: false);
      await d.denetleyici.baslat();

      expect(d.bildirimler, [
        (false, true, null),
        (false, false, 'Sürüş takibi için konumun gerekli.'),
      ]);
      expect(d.dinleniyor, isFalse);
      d.denetleyici.dispose();
    });

    test('izin sorulurken hata olursa düğme takılı kalmaz', () async {
      final d = _Duzenek(izin: Future.error(Exception('etkinlik yok')));
      await d.denetleyici.baslat();

      expect(d.bildirimler.last, (false, false, 'Konumun alınamadı.'));
      d.denetleyici.dispose();
    });

    test('anlık konum alınamazsa başlatma hatası', () async {
      final d = _Duzenek(anlik: () => Future.error(Exception('GPS yok')));
      await d.denetleyici.baslat();

      expect(d.bildirimler, [
        (false, true, null),
        (false, false, 'Konumun alınamadı.'),
      ]);
      expect(d.dinleniyor, isFalse);
      d.denetleyici.dispose();
    });

    test('anlık konum Türkiye dışındaysa açılmaz', () async {
      final d = _Duzenek(anlik: () => Future.value(_konum(48.85, 2.35)));
      await d.denetleyici.baslat();

      expect(d.bildirimler.last,
          (false, false, 'Türkiye içinde bir konum bulunamadı.'));
      expect(d.konumlar, isEmpty);
      d.denetleyici.dispose();
    });

    test('akış hata verince hata görünür, sonraki konum onu siler', () async {
      final d = _Duzenek();
      await d.denetleyici.baslat();

      d.akis.addError(Exception('GPS kesildi'));
      await pumpEventQueue();
      expect(d.bildirimler.last, (true, false, 'Konumun şu an alınamıyor.'));

      await d.konumGelsin(_yarimKmKuzey);
      expect(d.bildirimler.last, (true, false, null));
      d.denetleyici.dispose();
    });
  });

  group('bölge yenileme', () {
    test('1,2 km yol alınıp 45 saniye geçince yeniden çeker', () async {
      final d = _Duzenek();
      await d.denetleyici.baslat();

      d.simdi = d.simdi.add(const Duration(seconds: 46));
      await d.konumGelsin(_ikiKmKuzey);
      expect(d.cekimler.last, (_ikiKmKuzey, 30000.0, 300));
      expect(d.cekimler, hasLength(2));

      // Ölçü artık son çekimin yerinden ve saatinden alınır.
      d.simdi = d.simdi.add(const Duration(seconds: 46));
      await d.konumGelsin(const LatLng(41.0225, 29.0)); // ~0,5 km öte
      expect(d.cekimler, hasLength(2));
      d.denetleyici.dispose();
    });

    test('süre dolsa da 1,2 km yol alınmadan çekmez', () async {
      final d = _Duzenek();
      await d.denetleyici.baslat();

      d.simdi = d.simdi.add(const Duration(minutes: 5));
      await d.konumGelsin(_yarimKmKuzey);
      expect(d.konumlar.last, _yarimKmKuzey);
      expect(d.cekimler, hasLength(1));
      d.denetleyici.dispose();
    });

    test('yol alınsa da 45 saniye dolmadan çekmez', () async {
      final d = _Duzenek();
      await d.denetleyici.baslat();

      d.simdi = d.simdi.add(const Duration(seconds: 44));
      await d.konumGelsin(_ikiKmKuzey);
      expect(d.konumlar.last, _ikiKmKuzey);
      expect(d.cekimler, hasLength(1));
      d.denetleyici.dispose();
    });
  });

  test('kamera her konumda kullanıcıya gider, en az 14 yakınlıkla', () async {
    final d = _Duzenek();
    await d.denetleyici.baslat();
    expect(d.harita.hareketler.map((h) => h.toJson()),
        [_kameraHedefi(_baslangic, 14)]);

    d.yakinlik = 16;
    await d.konumGelsin(_yarimKmKuzey);
    expect(d.harita.hareketler, hasLength(2));
    expect(d.harita.hareketler.last.toJson(), _kameraHedefi(_yarimKmKuzey, 16));

    // Türkiye dışı konumda kamera kıpırdamaz.
    await d.konumGelsin(const LatLng(10.0, 10.0));
    expect(d.harita.hareketler, hasLength(2));
    d.denetleyici.dispose();
  });

  group('ekran kapandıktan sonra', () {
    test('izin yanıtı gelirse konum istenmez', () async {
      final izin = Completer<bool>();
      final d = _Duzenek(izin: izin.future);
      final baslama = d.denetleyici.baslat();
      await pumpEventQueue();

      d.denetleyici.dispose();
      izin.complete(true);
      await baslama;

      expect(d.anlikSorgu, 0);
      expect(d.denetleyici.acik, isFalse);
      expect(d.dinleniyor, isFalse);
    });

    test('dönen konum ekrana dokunmaz', () async {
      final anlik = Completer<Position>();
      final d = _Duzenek(anlik: () => anlik.future);
      final baslama = d.denetleyici.baslat();
      await pumpEventQueue();

      d.denetleyici.dispose();
      anlik.complete(_konum(_baslangic.latitude, _baslangic.longitude));
      await baslama;

      expect(d.denetleyici.acik, isFalse);
      expect(d.konumlar, isEmpty);
      expect(d.cekimler, isEmpty);
      expect(d.dinleniyor, isFalse);
    });
  });
}
