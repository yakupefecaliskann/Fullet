import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/utils/ilceler.dart';

void main() {
  test('veritabanındaki yazım Türkçeye çevrilir', () {
    expect(ilceAdi('KADIKOY'), 'Kadıköy');
    expect(ilceAdi('GÖLBAŞI'), 'Gölbaşı');
    expect(ilceAdi('GOLBASI'), 'Gölbaşı');
    expect(ilceAdi('MERKEZ'), 'Merkez');
  });

  test('ilçe olmayan değer yazılmaz, il kalır', () {
    expect(yerMetni(il: 'ISTANBUL', ilce: 'KADIKOY'), 'Kadıköy, İstanbul');
    for (final ilce in ['', 'A 495 PAF PAR 154 NO 23', 'ISTANBUL']) {
      expect(yerMetni(il: 'ISTANBUL', ilce: ilce), 'İstanbul');
    }
  });
}
