import 'dart:async';
import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/data/yayin/yayin_deposu.dart';
import 'package:fullet_flutter/features/fiyatlar/fiyatlar_denetleyicisi.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../data/yayin/ornek_yayin.dart';
import '../../data/yayin/sahte_sunucu.dart';

Map<String, Object?> _ankara() =>
    {...ornekIl(), 'il': 'ANKARA', 'ad': 'Ankara'};

Map<String, Object> _yayin() => {
      'ozet.json': ornekOzet(),
      'il/istanbul.json': ornekIl(),
      'il/ankara.json': _ankara(),
    };

Future<FiyatlarDenetleyicisi> _kur(http.Client istemci,
    {Map<String, Object> tercihler = const {'seciliIl': 'ISTANBUL'},
    DateTime Function()? saat}) async {
  SharedPreferences.setMockInitialValues(tercihler);
  final prefs = await SharedPreferences.getInstance();
  return FiyatlarDenetleyicisi(
    depo: YayinDeposu(istemci: istemci, tercihler: prefs, kok: ornekKok),
    tercihler: prefs,
    saat: saat ?? DateTime.now,
  );
}

void main() {
  test('ilk açılış: özet ve seçili il okunur, dinleyici okundukça çağrılır',
      () async {
    final d = await _kur(SahteSunucu(_yayin()).istemci);
    final gorulen = <(bool, bool)>[];
    d.addListener(() => gorulen.add((d.yenileniyor, d.fiyatlar != null)));
    expect((d.ozet, d.fiyatlar, d.ilAdi), (null, null, 'İstanbul'));

    await d.gerekirseYenile();
    expect(gorulen.first, (true, false));
    expect(gorulen, contains((true, true)));
    expect(gorulen.last, (false, true));
    expect(d.ozet, isNotNull);
    expect(d.yenilenemedi, isFalse);
  });

  test('zam akışı gecikse de ilin fiyatı beklemez', () async {
    final ozet = Completer<void>();
    final d = await _kur(MockClient((istek) async {
      final dosya = istek.url.path.split('/veri/v1/').last;
      if (dosya == 'ozet.json') await ozet.future;
      return http.Response.bytes(utf8.encode(jsonEncode(_yayin()[dosya])), 200);
    }));
    String? gorulen;
    d.addListener(() => gorulen = d.fiyatlar?.ad);
    final yenileme = d.yenile();
    await pumpEventQueue();
    expect((gorulen, d.ozet), ('İstanbul', null));
    ozet.complete();
    await yenileme;
  });

  test('sonraki açılışta ağ beklenmeden son kopya gösterilir', () async {
    final d = await _kur(SahteSunucu(_yayin()).istemci);
    await d.yenile();
    final prefs = await SharedPreferences.getInstance();
    final yeni = FiyatlarDenetleyicisi(
      depo: YayinDeposu(
          istemci: MockClient((_) => throw http.ClientException('ağ yok')),
          tercihler: prefs,
          kok: ornekKok),
      tercihler: prefs,
    );
    expect(yeni.fiyatlar?.ad, 'İstanbul');
    expect(yeni.ozet, isNotNull);

    await yeni.yenile();
    expect(yeni.yenilenemedi, isTrue);
    expect(yeni.yenileniyor, isFalse);
    expect(yeni.fiyatlar?.ad, 'İstanbul', reason: 'eldeki veri kalır');
  });

  test('il seçilmemişken yalnızca özet okunur', () async {
    final sunucu = SahteSunucu(_yayin());
    final d = await _kur(sunucu.istemci, tercihler: const {});
    await d.yenile();
    expect(sunucu.istekler.map((u) => u.pathSegments.last), ['ozet.json']);
    expect((d.il, d.yenilenemedi), (null, false));
  });

  test('il seçimi kaydedilir ve ilin fiyatlarını getirir', () async {
    final d = await _kur(SahteSunucu(_yayin()).istemci, tercihler: const {});
    await d.yenile();
    await d.ilSec('ANKARA');
    expect((d.il, d.fiyatlar?.ad), ('ANKARA', 'Ankara'));
    expect((await SharedPreferences.getInstance()).getString('seciliIl'),
        'ANKARA');
  });

  test('okuma sürerken il değişirse eski ilin yanıtı yeni ilin yerine geçmez',
      () async {
    final istanbul = Completer<void>();
    final d = await _kur(MockClient((istek) async {
      final dosya = istek.url.path.split('/veri/v1/').last;
      if (dosya == 'il/istanbul.json') await istanbul.future;
      return http.Response.bytes(utf8.encode(jsonEncode(_yayin()[dosya])), 200);
    }));
    final ilk = d.yenile();
    await pumpEventQueue();
    final secim = d.ilSec('ANKARA');
    final gorulen = <String?>{};
    d.addListener(() => gorulen.add(d.fiyatlar?.ad));
    istanbul.complete();
    await Future.wait([ilk, secim]);
    expect(d.fiyatlar?.ad, 'Ankara');
    expect(gorulen, {null, 'Ankara'});
  });

  test(
      'son başarılı yenileme tazeyken yeniden sorulmaz, düşen yenileme sorulur',
      () async {
    var simdi = DateTime.utc(2026, 12, 22, 4);
    final sunucu = SahteSunucu({..._yayin(), 'il/istanbul.json': 503});
    final d = await _kur(sunucu.istemci, saat: () => simdi);
    await d.gerekirseYenile();
    expect(d.yenilenemedi, isTrue);

    sunucu.dosyalar.addAll(_yayin());
    await d.gerekirseYenile();
    expect((d.yenilenemedi, sunucu.istekler.length), (false, 4));

    simdi = simdi.add(const Duration(minutes: 9));
    await d.gerekirseYenile();
    expect(sunucu.istekler.length, 4);
    simdi = simdi.add(const Duration(minutes: 1));
    await d.gerekirseYenile();
    expect(sunucu.istekler.length, 6);
  });

  test('il değişince düşen okuma sonraki denetimde yinelenir', () async {
    final sunucu = SahteSunucu({..._yayin(), 'il/ankara.json': 503});
    final simdi = DateTime.utc(2026, 12, 22, 4);
    final d = await _kur(sunucu.istemci, saat: () => simdi);
    await d.yenile();
    await d.ilSec('ANKARA');
    expect(
        (d.yenilenemedi, d.akisYenilenemedi, d.fiyatlar), (true, false, null));
    sunucu.dosyalar['il/ankara.json'] = _ankara();
    await d.gerekirseYenile();
    expect(d.fiyatlar?.ad, 'Ankara');
  });

  test('zam akışı düşerse yalnızca o söylenir', () async {
    final sunucu = SahteSunucu({..._yayin(), 'ozet.json': 503});
    final d = await _kur(sunucu.istemci);
    await d.yenile();
    expect((d.yenilenemedi, d.akisYenilenemedi), (false, true));
    expect(d.fiyatlar, isNotNull);
  });

  test('yeni il okunamayınca eskisine dönmek ağ beklemeden gösterir', () async {
    final d =
        await _kur(SahteSunucu({..._yayin(), 'il/ankara.json': 503}).istemci);
    await d.yenile();
    await d.ilSec('ANKARA');
    final secim = d.ilSec('ISTANBUL');
    expect(d.fiyatlar?.ad, 'İstanbul');
    await secim;
  });

  test('beklenmeyen hata sonraki yenilemeyi kilitlemez', () async {
    var bozuk = true;
    final saglam = SahteSunucu(_yayin()).istemci;
    final d = await _kur(MockClient((istek) async {
      if (bozuk) throw StateError('beklenmedik');
      return http.Response.fromStream(
          await saglam.send(http.Request(istek.method, istek.url)));
    }));
    await expectLater(d.yenile(), throwsStateError);
    expect(d.yenileniyor, isFalse);
    bozuk = false;
    await d.yenile();
    expect(d.fiyatlar, isNotNull);
  });

  test('aynı anda istenen iki yenileme tek okumadır', () async {
    final sunucu = SahteSunucu(_yayin());
    final d = await _kur(sunucu.istemci);
    await Future.wait([d.yenile(), d.yenile()]);
    expect(sunucu.istekler.length, 2);
  });

  test('ekran kapandıktan sonra biten okuma dinleyici çağırmaz', () async {
    final d = await _kur(SahteSunucu(_yayin()).istemci);
    final okuma = d.yenile();
    d.dispose();
    await expectLater(okuma, completes);
  });
}
