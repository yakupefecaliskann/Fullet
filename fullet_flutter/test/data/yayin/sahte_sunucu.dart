import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

final ornekKok = Uri.parse('https://ornek.test/Fullet/veri/v1/');

/// Dosya → yanıt. Değer Map ise JSON gövde (Content-Type'sız: http paketi onu
/// latin1 sayar), int ise o HTTP durumu. Listede olmayan dosya 404.
class SahteSunucu {
  SahteSunucu(this.dosyalar);
  final Map<String, Object> dosyalar;
  final istekler = <Uri>[];

  late final istemci = MockClient((istek) async {
    istekler.add(istek.url);
    final ad = istek.url.path.split('/veri/v1/').last;
    return switch (dosyalar[ad]) {
      final Map<String, Object?> json =>
        http.Response.bytes(utf8.encode(jsonEncode(json)), 200),
      final int durum => http.Response('', durum),
      _ => http.Response('', 404),
    };
  });
}
