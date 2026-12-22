import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/harita/harita_durumlari.dart';
import 'package:fullet_flutter/features/harita/harita_konumu.dart';

void main() {
  String? mesaj({String? veri, String? surus, required KonumDurumu konum}) =>
      haritaDurumMesaji(
          stationLoadError: veri, drivingError: surus, locationState: konum);

  test('öncelik: veri hatası, sürüş hatası, sonra konum', () {
    expect(mesaj(veri: 'v', surus: 's', konum: KonumDurumu.denied), 'v');
    expect(mesaj(surus: 's', konum: KonumDurumu.denied), 's');
    expect(mesaj(konum: KonumDurumu.denied),
        'Konum izni verilmedi — haritayı kaydırarak istasyon ara.');
    expect(mesaj(konum: KonumDurumu.serviceOff),
        'Konum servisi kapalı — haritayı kaydırarak istasyon ara.');
  });

  test('yaklaşık, kesin ya da aranan konumda şerit yok', () {
    for (final konum in [
      KonumDurumu.fallback,
      KonumDurumu.precise,
      KonumDurumu.checking,
    ]) {
      expect(mesaj(konum: konum), isNull, reason: '$konum');
    }
  });
}
