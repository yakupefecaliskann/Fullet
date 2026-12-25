import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/utils/distance_calculator.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

void main() {
  test('orta nokta: yanlış tek koordinat sonucu kaydırmaz', () {
    expect(ortaNokta(const [LatLng(41, 29), LatLng(0, 0), LatLng(41.2, 29.4)]),
        const LatLng(41, 29));
    expect(ortaNokta(const []), isNull);
  });
}
