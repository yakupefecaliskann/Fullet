import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/data/yayin/yayin_modelleri.dart';

/// Üreticinin (scraper) gerçekten yazdığı dosyalar; içerikleri
/// scraper/test_yayin_sozlesmesi.py ile üretilir ve orada denetlenir. Bu test
/// uygulamanın onları eksiksiz okuduğunu gösterir: bir kayıt atlanırsa ya da
/// alan adı değişirse düşer.
Map<String, Object?> _oku(String ad) =>
    jsonDecode(File('test/data/yayin/sozlesme/$ad').readAsStringSync())
        as Map<String, Object?>;

void main() {
  test('ozet.json', () {
    final json = _oku('ozet.json');
    final ozet = YayinOzeti.fromJson(json);
    expect(ozet.zamAkisi, hasLength((json['zam_akisi']! as List).length));
    expect(ozet.beklentiler, hasLength((json['beklentiler']! as List).length));
    expect(ozet.iller, hasLength(81));

    final [motorin] = ozet.gosterilecekOlaylar.toList();
    expect((motorin.yakit, motorin.yon, motorin.fark, motorin.teyitli),
        ('Motorin', Yon.zam, 2.1, true));
    expect(ozet.beklentiler.map((b) => (b.yakit, b.tutar, b.kaynakSayisi)),
        [('Kursunsuz 95', 1.5, 3), ('LPG', null, 2)]);
  });

  test('il/istanbul.json', () {
    final il = IlFiyatlari.fromJson(_oku('istanbul.json'));
    expect((il.il, il.ad), ('ISTANBUL', 'İstanbul'));
    final [aytemiz, opet, po] = il.yakitlar['Motorin']!;
    expect((aytemiz.fiyat, aytemiz.sonDogrulama), (87.0, null));
    expect((opet.enDusuk, opet.enYuksek), (87.81, 87.95));
    expect((po.fiyat, po.sonDegisim!.fark), (87.9, 2.1));
    expect(il.yakitlar['LPG']!.single.marka, 'Petrol Ofisi');
  });

  test('bildirimler.json', () {
    final json = _oku('bildirimler.json');
    final akis = BildirimAkisi.fromJson(json);
    expect(akis.bildirimler, hasLength((json['bildirimler']! as List).length));
    expect(akis.bildirimler.map((k) => k.tur),
        [AkisTuru.beklenen, AkisTuru.gerceklesti]);
  });
}
