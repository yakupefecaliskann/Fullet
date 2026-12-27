import 'dart:convert';
import 'dart:typed_data';

import '../../utils/turkce_bicim.dart';
import 'dolum.dart';

/// Dosyanın bütünü okunamadı; deftere hiçbir şey eklenmez.
class CsvHatasi implements Exception {
  const CsvHatasi(this.neden);
  final String neden;

  @override
  String toString() => 'CsvHatasi: $neden';
}

const _basliklar = [
  'Tarih', 'Yakıt', 'Litre', 'Tutar (TL)', 'Km', 'Marka', 'Kimlik', //
];

/// Türkçe Excel'in çift tıklamayla doğru açtığı CSV: UTF-8 BOM, noktalı
/// virgül, ondalık virgül, `3.12.2026` tarihi.
Uint8List csvYaz(Iterable<Dolum> dolumlar) {
  final satirlar = [
    _basliklar,
    for (final d in dolumlar)
      [
        '${d.tarih.day}.${d.tarih.month}.${d.tarih.year}',
        yakitAdi(d.yakit),
        tlMetni(d.litre),
        tlMetni(d.tutar),
        '${d.km ?? ''}',
        _formulsuz(d.marka ?? ''),
        _formulsuz(d.kimlik),
      ],
  ];
  return utf8.encode([
    '\uFEFF',
    for (final satir in satirlar) '${satir.map(_tirnakla).join(';')}\r\n',
  ].join());
}

/// [csvYaz]'ın yazdığı ya da Excel'de düzenlenmiş dosya. Sütunlar başlık
/// adıyla bulunur. Geçersiz ve [bugun]den sonraki tarihli satırlar atlanır,
/// sayıları döner.
({List<Dolum> dolumlar, int okunamayan}) csvOku(Uint8List icerik,
    {required DateTime bugun}) {
  final String metin;
  try {
    // utf8.decode baştaki BOM'u kendisi atar.
    metin = utf8.decode(icerik);
  } on FormatException {
    throw const CsvHatasi('UTF-8 değil');
  }
  final satirlar = _ayir(metin);
  if (satirlar.isEmpty) throw const CsvHatasi('boş');
  final sutunlar = [for (final baslik in satirlar.first) baslik.trim()];
  final yerler = {for (final b in _basliklar) b: sutunlar.indexOf(b)};
  if (yerler.containsValue(-1)) throw const CsvHatasi('başlık satırı yok');

  final dolumlar = <Dolum>[];
  var okunamayan = 0;
  for (final satir in satirlar.skip(1)) {
    try {
      dolumlar.add(_dolum(
        (baslik) => satir.elementAtOrNull(yerler[baslik]!)?.trim() ?? '',
        bugun,
      ));
    } on DolumHatasi {
      okunamayan++;
    }
  }
  return (dolumlar: dolumlar, okunamayan: okunamayan);
}

Dolum _dolum(String Function(String baslik) alan, DateTime bugun) {
  final tarih = gunOku(alan('Tarih'));
  if (tarih == null || tarih.isAfter(bugun)) {
    throw const DolumHatasi('tarih');
  }
  double sayi(String baslik) =>
      sayiOku(alan(baslik)) ?? (throw DolumHatasi(baslik));
  return Dolum(
    kimlik: _kesmesiz(alan('Kimlik')),
    tarih: tarih,
    yakit: yakitKodu(alan('Yakıt')),
    litre: sayi('Litre'),
    tutar: sayi('Tutar (TL)'),
    km: alan('Km').isEmpty
        ? null
        : Dolum.gecerliKm(sayi('Km')) ?? (throw const DolumHatasi('Km')),
    marka: _kesmesiz(alan('Marka')),
  );
}

final _formulBasi = RegExp(r"^[=+\-@']");

/// Excel `=`, `+`, `-`, `@` ile başlayan hücreyi formül sayıp çalıştırır;
/// başındaki kesme işareti onu yazı yapar. Kesmeyle başlayan da kaçırılır ki
/// geri okurken baştaki kesmenin hep bizim eklediğimiz olduğu bilinsin.
String _formulsuz(String alan) => _formulBasi.hasMatch(alan) ? "'$alan" : alan;

String _kesmesiz(String alan) =>
    alan.startsWith("'") ? alan.substring(1) : alan;

String _tirnakla(String alan) => alan.contains(RegExp(r'[;"\r\n]'))
    ? '"${alan.replaceAll('"', '""')}"'
    : alan;

/// Tırnaklı alanları da okuyan satır ayırıcı; boş satırlar atlanır.
List<List<String>> _ayir(String metin) {
  final satirlar = <List<String>>[];
  var satir = <String>[];
  final alan = StringBuffer();
  var tirnakta = false;

  void alaniBitir() {
    satir.add(alan.toString());
    alan.clear();
  }

  void satiriBitir() {
    alaniBitir();
    if (satir.any((a) => a.trim().isNotEmpty)) satirlar.add(satir);
    satir = [];
  }

  for (var i = 0; i < metin.length; i++) {
    final harf = metin[i];
    if (tirnakta) {
      if (harf != '"') {
        alan.write(harf);
      } else if (i + 1 < metin.length && metin[i + 1] == '"') {
        alan.write('"');
        i++;
      } else {
        tirnakta = false;
      }
    } else if (harf == '"' && alan.isEmpty) {
      tirnakta = true;
    } else if (harf == ';') {
      alaniBitir();
    } else if (harf == '\n') {
      satiriBitir();
    } else if (harf != '\r') {
      alan.write(harf);
    }
  }
  // Kapanmayan tırnak ardındaki bütün satırları yutar; "1 satır okunamadı"
  // demek kaybı gizlerdi.
  if (tirnakta) throw const CsvHatasi('kapanmayan tırnak');
  satiriBitir();
  return satirlar;
}
