// Harita seyreltme ve kümeleme hesaplarının F3'teki taşımadan önceki
// davranışını sabitler. Beklenen değerler modern_map_screen.dart'taki eski
// koddan (6a3f74e) okundu; burada bir sayı değişiyorsa haritanın görünümü de
// değişiyor demektir.
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/harita/harita_kumeleme.dart';
import 'package:fullet_flutter/models/map_focus_mode.dart';
import 'package:fullet_flutter/models/station.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

const _yakit = 'Motorin';
const _konum = LatLng(41.0, 29.0);

Station _istasyon(String id, {double? lat, double? lng, double? fiyat}) {
  return Station.fromJson({
    'id': id,
    'marka': 'Opet',
    'enlem': lat,
    'boylam': lng,
    'fiyatlar': [
      if (fiyat != null)
        {'yakit_tipi': _yakit, 'fiyat': fiyat, 'price_status': 'fresh'},
    ],
  });
}

List<String> _kimlikler(List<Station> istasyonlar) =>
    istasyonlar.map((s) => s.id).toList();

List<Station> _seyrelt(
  List<Station> istasyonlar, {
  double zoom = 12,
  MapFocusMode odak = MapFocusMode.smart,
  Set<String> favoriler = const {},
  Set<String> markalar = const {},
}) {
  return seyreltilmisIstasyonlar(
    stations: istasyonlar,
    fuelType: _yakit,
    zoom: zoom,
    favoriteStationIds: favoriler,
    selectedBrands: markalar,
    currentLocation: _konum,
    focusMode: odak,
  );
}

/// Her biri ayrı bir hücrede (7'den küçük yakınlaştırmada hücre 0,55°;
/// adım 1,1° iki hücre atlar), fiyatı sırayla artan istasyonlar.
List<Station> _ayriHucrelerde(int adet) => [
      for (var i = 0; i < adet; i++)
        _istasyon('h$i', lat: 36.0 + 1.1 * i, lng: 30.0, fiyat: 70.0 + i),
    ];

void main() {
  group('isaretciKovasi', () {
    test('eşiklerde bir üst kovaya geçer', () {
      const beklenen = [
        (5.0, 0),
        (7.79, 0),
        (7.8, 1),
        (8.49, 1),
        (8.5, 2),
        (9.5, 3),
        (10.5, 4),
        (11.49, 4),
        (11.5, 5),
        (12.2, 6),
        (13.19, 6),
        (13.2, 7),
        (18.0, 7),
      ];
      for (final (zoom, kova) in beklenen) {
        expect(isaretciKovasi(zoom), kova, reason: 'zoom $zoom');
      }
    });
  });

  group('seyreltmeAyari', () {
    test('yakınlaştıkça hücre küçülür, işaretçi sınırı büyür', () {
      const beklenen = [
        (7.0, 0.55, 8),
        (7.8, 0.38, 12),
        (8.5, 0.24, 20),
        (9.5, 0.14, 35),
        (10.5, 0.075, 65),
        (11.5, 0.04, 110),
        (16.0, 0.04, 110),
      ];
      for (final (zoom, hucre, sinir) in beklenen) {
        expect(seyreltmeAyari(zoom).cellDegrees, hucre, reason: 'zoom $zoom');
        expect(seyreltmeAyari(zoom).maxMarkers, sinir, reason: 'zoom $zoom');
      }
    });
  });

  group('cekilecekEnFazlaIstasyon', () {
    test('düzeye göre sunucudan istenen istasyon sayısı', () {
      const beklenen = [
        (6.0, 120),
        (8.49, 120),
        (8.5, 180),
        (10.49, 180),
        (10.5, 240),
        (12.19, 240),
        (12.2, 260),
        (13.49, 260),
        // Bugünkü davranış: en yakın düzeyde sayı yeniden 180'e iner.
        (13.5, 180),
        (17.0, 180),
      ];
      for (final (zoom, sayi) in beklenen) {
        expect(cekilecekEnFazlaIstasyon(zoom), sayi, reason: 'zoom $zoom');
      }
    });
  });

  group('isaretciOnceligi (düşük puan önce)', () {
    test('en yakın kipinde fiyat sayılmaz', () {
      expect(isaretciOnceligi(80, 3, focusMode: MapFocusMode.nearest), 3);
      expect(isaretciOnceligi(null, 3, focusMode: MapFocusMode.nearest), 3);
    });

    test('en ucuz kipinde yalnızca fiyat sayılır', () {
      expect(isaretciOnceligi(80, 3, focusMode: MapFocusMode.cheapest), 80);
    });

    test('akıllı kipte fiyata km başına 0,03 eklenir', () {
      expect(isaretciOnceligi(80, 10, focusMode: MapFocusMode.smart),
          closeTo(80.3, 1e-9));
    });

    test('fiyatsız istasyon fiyat sayılan kiplerde 10000 arkadan gelir', () {
      expect(isaretciOnceligi(null, 3, focusMode: MapFocusMode.smart), 10003);
      expect(
          isaretciOnceligi(null, 3, focusMode: MapFocusMode.cheapest), 10003);
    });
  });

  group('bolgeYenidenCekilmeli', () {
    const merkez = LatLng(41.0, 29.0);

    bool cekilmeli(LatLng yeni, double yaricap,
            {LatLng? onceki = merkez, double? oncekiYaricap = 10000}) =>
        bolgeYenidenCekilmeli(yeni, yaricap,
            lastFetchCenter: onceki, lastFetchRadiusMeters: oncekiYaricap);

    test('hiç çekilmemişse çekilir', () {
      expect(cekilmeli(merkez, 10000, onceki: null), isTrue);
      expect(cekilmeli(merkez, 10000, oncekiYaricap: null), isTrue);
    });

    test('aynı bölge yeniden çekilmez', () {
      expect(cekilmeli(merkez, 10000), isFalse);
    });

    test('merkez yeni yarıçapın %35inden fazla kayınca çekilir', () {
      // 10 km yarıçapta eşik 3,5 km. 0,03° enlem ≈ 3,34 km, 0,04° ≈ 4,45 km.
      expect(cekilmeli(const LatLng(41.03, 29.0), 10000), isFalse);
      expect(cekilmeli(const LatLng(41.04, 29.0), 10000), isTrue);
    });

    test('yarıçap %35ten fazla değişince çekilir', () {
      expect(cekilmeli(merkez, 13400), isFalse);
      expect(cekilmeli(merkez, 13600), isTrue);
      expect(cekilmeli(merkez, 6600), isFalse);
      expect(cekilmeli(merkez, 6400), isTrue);
    });
  });

  group('seyreltilmisIstasyonlar', () {
    // Yakınlaştırma 12'de hücre 0,04°. X hücresi: a1-a3, Y hücresi: b1-b2,
    // Z hücresi: fiyatsız (konum) istasyonlar c1-c5. Toplam 10 istasyon.
    final a1 = _istasyon('a1', lat: 41.01, lng: 29.01, fiyat: 80);
    final a2 = _istasyon('a2', lat: 41.02, lng: 29.01, fiyat: 79);
    final a3 = _istasyon('a3', lat: 41.03, lng: 29.01, fiyat: 81);
    final b1 = _istasyon('b1', lat: 41.05, lng: 29.05, fiyat: 78);
    final b2 = _istasyon('b2', lat: 41.06, lng: 29.06, fiyat: 77.5);
    final konumlar = [
      for (var i = 1; i <= 5; i++)
        _istasyon('c$i', lat: 41.10 + i * 0.002, lng: 29.10 + i * 0.002),
    ];
    final hepsi = [a1, a2, a3, b1, b2, ...konumlar];

    test('13,2 ve üstünde ya da en fazla 8 istasyonda seyreltme yok', () {
      expect(_seyrelt(hepsi, zoom: 13.2), same(hepsi));
      final sekiz = hepsi.take(8).toList();
      expect(_seyrelt(sekiz, zoom: 7), same(sekiz));
    });

    test('marka filtresi varken 50 istasyona kadar seyreltme yok', () {
      expect(_seyrelt(hepsi, markalar: {'opet'}), same(hepsi));
      // 51 istasyonun hepsi tek hücrede: seyreltme tek istasyon bırakır.
      final elliBir = [
        for (var i = 0; i < 51; i++)
          _istasyon('m$i', lat: 41.01 + i * 0.0001, lng: 29.01, fiyat: 70),
      ];
      expect(_seyrelt(elliBir, markalar: {'opet'}).length, 1);
    });

    test('akıllı kip: her hücreden en iyi puanlı, puana göre sıralı', () {
      // b2 77,5 + ~0,3; a2 79 + ~0,1; c1 (en yakın konum istasyonu) 10000+.
      expect(_kimlikler(_seyrelt(hepsi)), ['b2', 'a2', 'c1']);
    });

    test('favori 12 puan öne geçer', () {
      expect(
          _kimlikler(_seyrelt(hepsi, favoriler: {'a3'})), ['a3', 'b2', 'c1']);
    });

    test('en yakın kipinde her hücreden en yakın istasyon', () {
      expect(_kimlikler(_seyrelt(hepsi, odak: MapFocusMode.nearest)),
          ['a1', 'b1', 'c1']);
    });

    test('en ucuz kipinde her hücreden en ucuz istasyon', () {
      expect(_kimlikler(_seyrelt(hepsi, odak: MapFocusMode.cheapest)),
          ['b2', 'a2', 'c1']);
    });

    test('işaretçi sınırında keser: düşük yakınlaştırmada en fazla 8', () {
      final sonuc =
          _seyrelt(_ayriHucrelerde(10), zoom: 7, odak: MapFocusMode.cheapest);
      expect(_kimlikler(sonuc), [for (var i = 0; i < 8; i++) 'h$i']);
    });

    test('koordinatı olmayan istasyon seyreltmede düşer', () {
      final koordinatsiz = _istasyon('yok', fiyat: 1);
      expect(_kimlikler(_seyrelt([...hepsi, koordinatsiz])),
          isNot(contains('yok')));
    });
  });

  group('istasyonKumeleri', () {
    // Yakınlaştırma 10'da hücre 0,14°: P hücresi (293:207) iki istasyon,
    // Q hücresi (294:208) tek istasyon.
    final p1 = _istasyon('p1', lat: 41.05, lng: 29.03, fiyat: 80);
    final p2 = _istasyon('p2', lat: 41.09, lng: 29.07, fiyat: 78);
    final q1 = _istasyon('q1', lat: 41.25, lng: 29.20, fiyat: 76);

    List<IstasyonKumesi> kumele(List<Station> istasyonlar,
            {double zoom = 10, MapFocusMode odak = MapFocusMode.cheapest}) =>
        istasyonKumeleri(
          stations: istasyonlar,
          fuelType: _yakit,
          zoom: zoom,
          currentLocation: _konum,
          focusMode: odak,
        );

    test('aynı hücredekiler tek küme; merkez üyelerin ortalaması', () {
      final kumeler = kumele([p1, p2, q1, _istasyon('yok', fiyat: 1)]);
      final p = kumeler.singleWhere((k) => k.id == '293:207');
      expect(_kimlikler(p.stations), ['p1', 'p2']);
      expect(p.center.latitude, closeTo(41.07, 1e-9));
      expect(p.center.longitude, closeTo(29.05, 1e-9));
      expect(kumeler.map((k) => k.id), unorderedEquals(['293:207', '294:208']));
    });

    test('en ucuz kipte en düşük fiyatlı küme önce', () {
      // P: 78 - 2 × 0,01; Q: 76 - 0,01.
      expect(kumele([p1, p2, q1]).map((k) => k.id), ['294:208', '293:207']);
    });

    test('en yakın kipte merkezi yakın olan küme önce', () {
      expect(
        kumele([p1, p2, q1], odak: MapFocusMode.nearest).map((k) => k.id),
        ['293:207', '294:208'],
      );
    });

    test('işaretçi sınırında keser', () {
      expect(kumele(_ayriHucrelerde(10), zoom: 7).length, 8);
    });
  });

  group('IstasyonKumesi', () {
    test('en düşük fiyat fiyatsız üyeleri atlar; hiç yoksa null', () {
      final kume = IstasyonKumesi.fromStations('k', [
        _istasyon('1', lat: 41, lng: 29, fiyat: 81),
        _istasyon('2', lat: 41, lng: 29),
        _istasyon('3', lat: 41, lng: 29, fiyat: 79.5),
      ]);
      expect(kume.minPriceFor(_yakit), 79.5);
      expect(kume.minPriceFor('LPG'), isNull);
    });

    test('merkez koordinatı olmayan üyeyi saymaz', () {
      final kume = IstasyonKumesi.fromStations('k', [
        _istasyon('1', lat: 41, lng: 29),
        _istasyon('2'),
        _istasyon('3', lat: 42, lng: 30),
      ]);
      expect(kume.center.latitude, closeTo(41.5, 1e-9));
      expect(kume.center.longitude, closeTo(29.5, 1e-9));
      expect(kume.stations.length, 3);
    });
  });
}
