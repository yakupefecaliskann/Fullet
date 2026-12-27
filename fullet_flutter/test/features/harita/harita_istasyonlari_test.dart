import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/harita/harita_istasyonlari.dart';
import 'package:fullet_flutter/models/station.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

Station _istasyon(
  String id, {
  String marka = 'Opet',
  String gorunurluk = 'visible',
  double? lat = 41.0,
  double? lng = 29.0,
  Map<String, String> fiyatlar = const {'Motorin': 'fresh'},
}) {
  return Station.fromJson({
    'id': id,
    'marka': marka,
    'enlem': lat,
    'boylam': lng,
    'visibility_status': gorunurluk,
    'fiyatlar': [
      for (final MapEntry(key: yakit, value: durum) in fiyatlar.entries)
        {'yakit_tipi': yakit, 'fiyat': 70.0, 'price_status': durum},
    ],
  });
}

List<String> _kimlikler(List<Station> istasyonlar) =>
    istasyonlar.map((s) => s.id).toList();

void main() {
  final fiyatli = _istasyon('fiyatli');
  final bayat = _istasyon('bayat', fiyatlar: {'Motorin': 'stale'});
  final lpgSatan = _istasyon('lpg', fiyatlar: {'LPG': 'fresh'});
  final konum = _istasyon('konum', marka: 'Shell', fiyatlar: {});
  final gizli = _istasyon('gizli', gorunurluk: 'hidden');
  final dusukOncelik = _istasyon('dusuk', gorunurluk: 'low_priority');
  final po = _istasyon('po', marka: 'Petrol Ofisi');
  final hepsi = [fiyatli, bayat, lpgSatan, konum, gizli, dusukOncelik, po];

  test('fiyatlı havuz: yakıtı gösterilebilir fiyatla satan görünür istasyon',
      () {
    expect(_kimlikler(fiyatliIstasyonlar(hepsi, 'Motorin')),
        ['fiyatli', 'bayat', 'dusuk', 'po']);
  });

  test('marka filtresi kanonik anahtarla uygulanır', () {
    expect(
      _kimlikler(haritaIstasyonlari(hepsi,
          fuelType: 'Motorin', selectedBrands: {'petrol_ofisi'})),
      ['po'],
    );
  });

  test('çizim havuzu konum istasyonunu da içerir, gizliyi içermez', () {
    expect(
      _kimlikler(haritaIstasyonlari(hepsi,
          fuelType: 'Motorin', selectedBrands: const {})),
      ['fiyatli', 'bayat', 'konum', 'dusuk', 'po'],
    );
    expect(
      _kimlikler(haritaIstasyonlari(hepsi,
          fuelType: 'Motorin', selectedBrands: {'shell'})),
      ['konum'],
    );
  });

  test('paneli açık istasyon süzgece takılsa da bir kez çizilir', () {
    for (final (liste, secili) in [
      (hepsi, lpgSatan), // seçili yakıtı satmıyor
      (hepsi, po),
      ([po], lpgSatan), // bölgesi henüz inmedi
    ]) {
      final cizilen = _kimlikler(haritaIstasyonlari(liste,
          fuelType: 'Motorin', selectedBrands: const {}, secili: secili));
      expect(cizilen.where((id) => id == secili.id), hasLength(1));
    }
    expect(
        haritaIstasyonlari(const [],
            fuelType: 'Motorin',
            selectedBrands: const {},
            secili: _istasyon('yok', lat: null, lng: null)),
        isEmpty);
  });

  test('en yakın istasyon koordinatsızı atlar, boş listede null', () {
    const kullanici = LatLng(41.0, 29.0);
    final uzak = _istasyon('uzak', lat: 41.2, lng: 29.2);
    final yakin = _istasyon('yakin', lat: 41.01, lng: 29.01);
    final koordinatsiz = _istasyon('yok', lat: null, lng: null);
    expect(
        enYakinIstasyon([uzak, koordinatsiz, yakin], kullanici)?.id, 'yakin');
    expect(enYakinIstasyon([koordinatsiz], kullanici), isNull);
    expect(enYakinIstasyon(const [], kullanici), isNull);
  });
}
