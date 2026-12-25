import 'dart:async';
import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/services/supabase_istemcisi.dart';
import 'package:fullet_flutter/services/supabase_service.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:supabase/supabase.dart';

Map<String, Object> _istasyon(int id) => {
      'id': id,
      'marka': 'Opet',
      'il': 'ANKARA',
      'enlem': 39.93,
      'boylam': 32.85,
      'visibility_status': 'visible',
      'fiyatlar': <Object>[],
    };

final _istekler = <http.Request>[];

void _kur(Future<Object> Function(http.Request) yanitla) {
  _istekler.clear();
  SupabaseIstemcisi.testIcin(
      SupabaseClient('https://ornek.supabase.co', 'anahtar',
          httpClient: MockClient((istek) async {
    _istekler.add(istek);
    return http.Response(jsonEncode(await yanitla(istek)), 200,
        request: istek,
        headers: {'content-type': 'application/json; charset=utf-8'});
  })));
}

Future<int> _cek({Set<String> markalar = const {}}) async =>
    (await SupabaseService.fetchStations(
            latitude: 39.93, longitude: 32.85, brandKeys: markalar))
        .length;

void main() {
  test('markalar sunucudaki yazılışıyla istenir; boş sonuç yanıttır', () async {
    _kur((_) async => <Object>[]);
    expect(await _cek(markalar: {'tp', 'total'}), 0);
    expect(_istekler, hasLength(1), reason: 'bütün ülke indirilmez');
    expect((jsonDecode(_istekler.single.body) as Map)['brand_filter'],
        ['TotalEnergies', 'Türkiye Petrolleri']);
  });

  test('kopan bağlantı bir kez daha denenir, yine koparsa hata atılır',
      () async {
    var dusecek = 1;
    _kur((_) async =>
        dusecek-- > 0 ? throw http.ClientException('koptu') : [_istasyon(1)]);
    expect(await _cek(), 1);

    dusecek = 9;
    await expectLater(_cek(), throwsA(isA<http.ClientException>()));
    expect(_istekler, hasLength(4));
  });

  test('sunucunun yanıtladığı hata yinelenmez', () async {
    var istek = 0;
    SupabaseIstemcisi.testIcin(
        SupabaseClient('https://ornek.supabase.co', 'anahtar',
            httpClient: MockClient((gelen) async {
      istek++;
      return http.Response('{"message":"süre doldu","code":"57014"}', 500,
          request: gelen,
          headers: {'content-type': 'application/json; charset=utf-8'});
    })));
    await expectLater(_cek(), throwsA(isA<PostgrestException>()));
    expect(istek, 1);
  });

  testWidgets('yanıt gelmezse 10 saniyede vazgeçilir', (tester) async {
    // İstemcinin zamanlayıcısı sahte saatte kalmasın.
    await tester.runAsync(() async => _kur((_) => Completer<Object>().future));
    Object? hata;
    unawaited(_cek().then((_) {}, onError: (Object h) => hata = h));
    await tester.pump(const Duration(milliseconds: 9900));
    expect(hata, isNull);
    await tester.pump(const Duration(milliseconds: 200));
    expect(hata, isA<TimeoutException>());
  });

  test('bütün istasyonlar sıralı sayfalarla, bir kez indirilir', () async {
    _kur((istek) async {
      final bas = int.parse(istek.url.queryParameters['offset']!);
      return [for (var i = bas; i < 1500 && i < bas + 1000; i++) _istasyon(i)];
    });
    final [ilk, ikinci] = await Future.wait([
      SupabaseService.fetchAllActiveStations(),
      SupabaseService.fetchAllActiveStations(),
    ]);
    expect(ilk.map((s) => s.id).toSet(), hasLength(1500));
    expect(identical(ilk, ikinci), isTrue);
    expect(_istekler.map((i) => i.url.queryParameters['order']),
        ['id.asc.nullslast', 'id.asc.nullslast']);
  });
}
