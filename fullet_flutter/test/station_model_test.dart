import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/models/station.dart';

void main() {
  test('Station parses nested Supabase fuel prices safely', () {
    final station = Station.fromJson({
      'id': 'station-1',
      'marka': 'Opet',
      'isim': 'Opet Test',
      'il': 'ISTANBUL',
      'ilce': 'KADIKOY',
      'enlem': '40.99',
      'boylam': '29.03',
      'visibility_status': 'low_priority',
      'veri_kaynagi': 'api.opet.com.tr/api/fuelprices/allprices',
      'guncellenme_tarihi': '2026-05-07T07:30:00Z',
      'fiyatlar': [
        {
          'yakit_tipi': 'Kursunsuz 95',
          'fiyat': '63,50 TL',
          'price_status': 'fresh',
          'son_guncelleme': '2026-05-07T07:31:00Z',
        },
        {'yakit_tipi': 'Motorin', 'fiyat': '71.20', 'price_status': 'stale'},
        {'yakit_tipi': 'LPG', 'fiyat': '-'},
      ],
    });

    expect(station.hasLocation, isTrue);
    expect(station.visibilityStatus, 'low_priority');
    expect(station.isLowPriority, isTrue);
    expect(station.isVisibleInApp, isTrue);
    expect(station.priceValueFor('Kursunsuz 95'), 63.50);
    expect(station.priceValueFor('Motorin'), 71.20);
    expect(station.priceStatusFor('Motorin'), 'stale');
    expect(station.priceValueFor('LPG'), isNull);
    expect(station.dataSource, 'api.opet.com.tr/api/fuelprices/allprices');
  });

  test('unknown prices are displayed as unavailable', () {
    final station = Station.fromJson({
      'id': 'station-unknown',
      'marka': 'Shell',
      'isim': 'Shell Test',
      'il': 'ISTANBUL',
      'ilce': 'KADIKOY',
      'enlem': '40.99',
      'boylam': '29.03',
      'fiyatlar': [
        {
          'yakit_tipi': 'Kursunsuz 95',
          'fiyat': '63,50',
          'price_status': 'unknown',
        },
      ],
    });

    expect(station.priceStatusFor('Kursunsuz 95'), 'unknown');
    expect(station.priceValueFor('Kursunsuz 95'), isNull);
    expect(station.priceValueFor('Kursunsuz 95'), isNull);
  });

  test('S2-1: yakit filtresi gercekten suzuyor', () {
    // `_stationsWithFuel` icindeki kosulun ta kendisi. Eskiden `||` oldugu ve
    // liste zaten isVisibleInApp suzgecinden gectigi icin her istasyon geciyordu.
    final withLpg = Station.fromJson({
      'id': 'lpg-var',
      'marka': 'Opet',
      'isim': 'Opet LPG',
      'il': 'ISTANBUL',
      'ilce': 'KADIKOY',
      'enlem': '41.00',
      'boylam': '29.00',
      'visibility_status': 'visible',
      'fiyatlar': [
        {'yakit_tipi': 'LPG', 'fiyat': '32,10', 'price_status': 'fresh'},
      ],
    });
    final withoutLpg = Station.fromJson({
      'id': 'lpg-yok',
      'marka': 'Shell',
      'isim': 'Shell Motorin',
      'il': 'ISTANBUL',
      'ilce': 'KADIKOY',
      'enlem': '41.01',
      'boylam': '29.01',
      'visibility_status': 'visible',
      'fiyatlar': [
        {'yakit_tipi': 'Motorin', 'fiyat': '71,20', 'price_status': 'fresh'},
      ],
    });

    final stations = [withLpg, withoutLpg];
    final lpgOnly = stations
        .where((s) => s.hasDisplayablePriceFor('LPG') && s.isVisibleInApp)
        .map((s) => s.id)
        .toList();

    expect(lpgOnly, ['lpg-var']);
    expect(withoutLpg.isVisibleInApp, isTrue,
        reason: 'gorunur ama LPG satmiyor — filtre yine de elemeli');
  });
}
