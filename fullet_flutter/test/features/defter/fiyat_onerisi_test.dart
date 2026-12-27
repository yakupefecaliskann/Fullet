import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/data/yayin/yayin_modelleri.dart';
import 'package:fullet_flutter/features/defter/fiyat_onerisi.dart';

IlFiyatlari _il(Map<String, double> fiyatlar,
        {Map<String, DateTime> degisim = const {}}) =>
    IlFiyatlari(
      olusturma: DateTime.utc(2026, 12, 22),
      il: 'ISTANBUL',
      ad: 'İstanbul',
      yakitlar: {
        'Motorin': [
          for (final MapEntry(key: marka, value: fiyat) in fiyatlar.entries)
            MarkaFiyati(
              marka: marka,
              fiyat: fiyat,
              istasyon: 1,
              sonDegisim: switch (degisim[marka]) {
                null => null,
                final tarih => SonDegisim(fark: 1, tarih: tarih),
              },
            ),
        ],
      },
    );

void main() {
  // Yayının günü.
  final gun = DateTime.utc(2026, 12, 22);

  double? oneri(IlFiyatlari? il,
          {String yakit = 'Motorin', String? marka, DateTime? tarih}) =>
      fiyatOnerisi(il, yakit: yakit, marka: marka, gun: tarih ?? gun)?.fiyat;

  test('marka seçilmediyse medyan; çift sayıda alttaki', () {
    expect(oneri(_il({'Opet': 63, 'Aytemiz': 60, 'Petrol Ofisi': 61})), 61);
    expect(oneri(_il({'Opet': 63, 'Aytemiz': 60})), 60);
  });

  test('seçilen markanın fiyatı; yoksa başkasınınki önerilmez', () {
    final il = _il({'Opet': 63, 'Aytemiz': 60, 'Petrol Ofisi': 61});
    expect(oneri(il, marka: 'Opet'), 63);
    expect(oneri(il, marka: 'Shell'), isNull);
    expect(fiyatOnerisi(il, yakit: 'Motorin', marka: 'Opet', gun: gun)?.kaynak,
        'Opet İstanbul fiyatı');
    expect(fiyatOnerisi(il, yakit: 'Motorin', marka: null, gun: gun)?.kaynak,
        'İstanbul orta fiyatı');
    final tek = _il({'Opet': 63});
    expect(fiyatOnerisi(tek, yakit: 'Motorin', marka: null, gun: gun)?.kaynak,
        'Opet İstanbul fiyatı');
  });

  test('fiyat yoksa öneri yok', () {
    expect(oneri(null), isNull);
    expect(oneri(_il({})), isNull);
    expect(oneri(_il({'Opet': 0})), isNull);
    expect(oneri(_il({'Opet': 63}), yakit: 'LPG'), isNull);
  });

  test('dolum gününden sonra değişmiş fiyat önerilmez', () {
    // Türkiye saatiyle 21 Aralık 00.00.
    final il = _il({
      'Opet': 63,
      'Aytemiz': 60
    }, degisim: {
      'Opet': DateTime.utc(2026, 12, 20, 21),
      'Aytemiz': DateTime.utc(2026, 12, 11),
    });
    expect(oneri(il, marka: 'Opet', tarih: DateTime.utc(2026, 12, 21)), 63);
    expect(oneri(il, marka: 'Opet', tarih: DateTime.utc(2026, 12, 20)), isNull);
    expect(oneri(il, tarih: DateTime.utc(2026, 12, 20)), 60);
  });

  test('değişimi bilinmeyen fiyat yayının gününden öncesine önerilmez', () {
    // Yayın Türkiye saatiyle 22 Aralık'ta oluştu.
    final il = _il({'Opet': 63});
    expect(oneri(il, tarih: DateTime.utc(2026, 12, 23)), 63);
    expect(oneri(il, tarih: DateTime.utc(2026, 12, 22)), 63);
    expect(oneri(il, tarih: DateTime.utc(2026, 12, 21)), isNull);
    expect(oneri(il, tarih: DateTime.utc(2025, 6)), isNull);
  });
}
