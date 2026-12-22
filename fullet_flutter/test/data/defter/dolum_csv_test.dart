import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/data/defter/dolum.dart';
import 'package:fullet_flutter/data/defter/dolum_csv.dart';

import 'ornek_dolum.dart';

final _bugun = DateTime.utc(2026, 12, 22);
const _baslik = 'Tarih;Yakıt;Litre;Tutar (TL);Km;Marka;Kimlik';

({List<Dolum> dolumlar, int okunamayan}) _oku(String metin) =>
    csvOku(utf8.encode(metin), bugun: _bugun);

void main() {
  test('Türkçe Excel biçimi: BOM, noktalı virgül, ondalık virgül', () {
    final icerik = csvYaz([
      ornekDolum('d1', '2026-12-03',
          yakit: 'Kursunsuz 95', litre: 45.5, km: 84250, marka: 'Opet'),
      ornekDolum('d2', '2026-11-20', tutar: 12345.6),
    ]);
    expect(icerik.take(3), [0xEF, 0xBB, 0xBF]);
    expect(
        utf8.decode(icerik),
        '$_baslik\r\n'
        '3.12.2026;Benzin;45,50;2400,00;84250;Opet;d1\r\n'
        '20.11.2026;Motorin;40,00;12345,60;;;d2\r\n');
  });

  test('yazılan aynen geri okunur; ayraç, tırnak ve satır sonu bozmaz', () {
    final dolumlar = [
      for (final (i, marka) in [
        'Opet', 'Öz; "Şık" Petrol', 'iki\nsatır', '=1+1', '+90', '-5', //
        '@x', "'kesme", "'=x", null,
      ].indexed)
        ornekDolum('d$i', '2026-12-03',
            litre: 40.07 + i, km: 84250 + i, marka: marka),
    ];
    final sonuc = csvOku(csvYaz(dolumlar), bugun: _bugun);
    expect(sonuc.okunamayan, 0);
    expect(
        sonuc.dolumlar.map((d) => d.toJson()), dolumlar.map((d) => d.toJson()));
  });

  test('formül başlatan hücre yazı olarak yazılır', () {
    for (final marka in ['=HYPERLINK("x")', '+1', '-1', '@SUM(A1)']) {
      final metin = utf8.decode(csvYaz([
        ornekDolum('=kimlik', '2026-12-03', marka: marka),
      ]));
      final hucreler = metin.split('\r\n')[1].split(';');
      expect(hucreler[5].replaceFirst('"', ''), startsWith("'"), reason: marka);
      expect(hucreler[6], "'=kimlik");
    }
  });

  test('sütun sırası değişmiş ve BOM\'suz dosya da okunur', () {
    final sonuc = _oku('Kimlik;Marka;Km;Tutar (TL);Litre;Yakıt;Tarih;Not\n'
        'd1;Opet;84.250;2.400,50;45,5;Benzin;03.12.2026;bir şey\n'
        '\n;;;;;;;\n');
    expect(sonuc.okunamayan, 0);
    expect(sonuc.dolumlar.single.toJson(), {
      'kimlik': 'd1',
      'tarih': '2026-12-03',
      'yakit': 'Kursunsuz 95',
      'litre': 45.5,
      'tutar': 2400.5,
      'km': 84250,
      'marka': 'Opet',
    });
  });

  test('bozuk satırlar sayılır, sağlamlar okunur', () {
    final bozuklar = [
      '31.2.2026;Benzin;40;2400;;;d1', // takvimde yok
      '23.12.2026;Benzin;40;2400;;;d2', // yarın
      '3.12.2026;Elektrik;40;2400;;;d3',
      '3.12.2026;Benzin;0;2400;;;d4',
      '3.12.2026;Benzin;40;çok;;;d5',
      '3.12.2026;Benzin;40;2400;12,5;;d6',
      '3.12.2026;Benzin;40;2400;;;', // kimliksiz
      '3.12.2026;Benzin',
    ];
    final sonuc = _oku([
      _baslik,
      ...bozuklar,
      '22.12.2026;LPG;30;900;;;saglam',
    ].join('\r\n'));
    expect(sonuc.dolumlar.map((d) => d.kimlik), ['saglam']);
    expect(sonuc.okunamayan, bozuklar.length);
  });

  test('dosyanın bütünü okunamıyorsa hata', () {
    final hata = throwsA(isA<CsvHatasi>());
    expect(() => _oku(''), hata);
    expect(() => _oku('\n\n'), hata);
    expect(() => _oku('ad;soyad\na;b'), hata);
    expect(() => _oku('3.12.2026;Benzin;40;2400;;;d1'), hata);
    expect(() => csvOku(Uint8List.fromList([0xFF, 0xFE, 0x41]), bugun: _bugun),
        hata);
    // Kapanmayan tırnak sonraki satırları yutar: "1 satır okunamadı" değil.
    expect(
        () => _oku('$_baslik\n3.12.2026;Benzin;40;2400;;"Opet;d1\n'
            '3.12.2026;Benzin;40;2400;;;d2'),
        hata);
  });

  test('yalnızca başlık: boş yedek', () {
    expect(_oku(_baslik).dolumlar, isEmpty);
    expect(csvOku(csvYaz([]), bugun: _bugun).okunamayan, 0);
  });
}
