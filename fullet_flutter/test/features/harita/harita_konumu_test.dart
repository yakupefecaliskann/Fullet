import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/harita/harita_konumu.dart';
import 'package:geolocator/geolocator.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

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
}
