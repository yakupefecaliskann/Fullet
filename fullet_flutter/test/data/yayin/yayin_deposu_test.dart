import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/data/yayin/yayin_deposu.dart';
import 'package:fullet_flutter/data/yayin/yayin_modelleri.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'ornek_yayin.dart';

final _kok = Uri.parse('https://ornek.test/Fullet/veri/v1/');

/// Dosya → yanıt. Değer Map ise Content-Type'sız JSON gövde (http paketi onu
/// latin1 sayar),
/// int ise o HTTP durumu, Exception ise atılır. Listede olmayan dosya 404.
class _SahteSunucu {
  _SahteSunucu(this.dosyalar);
  final Map<String, Object> dosyalar;
  final istekler = <Uri>[];

  late final istemci = MockClient((istek) async {
    istekler.add(istek.url);
    final ad = istek.url.path.split('/veri/v1/').last;
    return switch (dosyalar[ad]) {
      final Map<String, Object?> json =>
        http.Response.bytes(utf8.encode(jsonEncode(json)), 200),
      final int durum => http.Response('', durum),
      final Exception hata => throw hata,
      _ => http.Response('', 404),
    };
  });
}

Future<YayinDeposu> _depo(_SahteSunucu sunucu,
    {Map<String, Object> onbellek = const {}}) async {
  SharedPreferences.setMockInitialValues(onbellek);
  return YayinDeposu(
      istemci: sunucu.istemci,
      tercihler: await SharedPreferences.getInstance(),
      kok: _kok);
}

void main() {
  test('özet ve il getirilir, önbelleğe yazılır, sonraki açılışta ağsız okunur',
      () async {
    final sunucu =
        _SahteSunucu({'ozet.json': ornekOzet(), 'il/istanbul.json': ornekIl()});
    final depo = await _depo(sunucu);
    expect(depo.onbellektekiOzet(), isNull);

    final ozet = await depo.ozetiGetir();
    final il = await depo.iliGetir('ISTANBUL');
    expect(sunucu.istekler.map((u) => u.toString()), [
      'https://ornek.test/Fullet/veri/v1/ozet.json',
      'https://ornek.test/Fullet/veri/v1/il/istanbul.json',
    ]);
    // Content-Type'sız yanıtta da Türkçe harfler bozulmaz.
    expect(ozet.iller['ISTANBUL'], 'İstanbul');
    expect(il.yakitlar['Motorin']!.last.marka, 'Türkiye Petrolleri');

    final yeniAcilis = YayinDeposu(
        istemci: MockClient((_) => fail('ağa gidilmemeli')),
        tercihler: await SharedPreferences.getInstance(),
        kok: _kok);
    expect(yeniAcilis.onbellektekiOzet()!.olusturma, ozet.olusturma);
    expect(yeniAcilis.onbellektekiIl('ISTANBUL')!.ad, 'İstanbul');
    expect(yeniAcilis.onbellektekiIl('ANKARA'), isNull);
  });

  test('önbellekte yalnızca son getirilen il kalır; özet ve akış silinmez',
      () async {
    final depo = await _depo(_SahteSunucu({
      'ozet.json': ornekOzet(),
      'bildirimler.json': ornekAkis(),
      'il/istanbul.json': ornekIl(),
      'il/ankara.json': {...ornekIl(), 'il': 'ANKARA', 'ad': 'Ankara'},
    }));
    await depo.ozetiGetir();
    await depo.akisiGetir();
    await depo.iliGetir('ISTANBUL');
    await depo.iliGetir('ANKARA');
    expect(depo.onbellektekiIl('ISTANBUL'), isNull);
    expect(depo.onbellektekiIl('ANKARA')!.ad, 'Ankara');
    expect(depo.onbellektekiOzet(), isNotNull);
    expect(depo.onbellektekiAkis(), isNotNull);
  });

  test('CDN eski kopya verirse eldeki yeni veri kalır', () async {
    final yeniDepo = await _depo(_SahteSunucu({'ozet.json': ornekOzet()}));
    await yeniDepo.ozetiGetir();
    final onbellek = {
      for (final k in (await SharedPreferences.getInstance()).getKeys())
        k: (await SharedPreferences.getInstance()).getString(k)!,
    };

    final eskiKopya = _SahteSunucu(
        {'ozet.json': ornekOzet(olusturma: '2026-12-21T21:30:00Z')});
    final depo = await _depo(eskiKopya, onbellek: onbellek);
    expect((await depo.ozetiGetir()).olusturma,
        DateTime.utc(2026, 12, 22, 3, 31, 5));
    expect(depo.onbellektekiOzet()!.olusturma,
        DateTime.utc(2026, 12, 22, 3, 31, 5));
  });

  group('hatalar', () {
    test('özet 404: veri yayında değil', () async {
      final depo = await _depo(_SahteSunucu({}));
      await expectLater(
          depo.ozetiGetir(),
          throwsA(isA<YayinOkumaHatasi>()
              .having((h) => h.yayinYok, 'yayinYok', isTrue)));
    });

    test('5xx, ağ hatası ve zaman aşımı okuma hatasıdır; önbellek korunur',
        () async {
      final ilk = await _depo(_SahteSunucu({'ozet.json': ornekOzet()}));
      await ilk.ozetiGetir();
      final tercihler = await SharedPreferences.getInstance();

      for (final (ad, istemci) in [
        ('503', MockClient((_) async => http.Response('', 503))),
        ('ağ', MockClient((_) => throw http.ClientException('bağlantı yok'))),
        (
          'TLS',
          MockClient(
              (_) => throw const HandshakeException('sertifika geçersiz'))
        ),
        ('zaman aşımı', MockClient((_) => Completer<http.Response>().future)),
      ]) {
        final depo = YayinDeposu(
            istemci: istemci,
            tercihler: tercihler,
            kok: _kok,
            zamanAsimi: const Duration(milliseconds: 50));
        await expectLater(
            depo.ozetiGetir(),
            throwsA(isA<YayinOkumaHatasi>()
                .having((h) => h.yayinYok, 'yayinYok', isFalse)),
            reason: ad);
        expect(depo.onbellektekiOzet(), isNotNull, reason: ad);
      }
    });

    test('bozuk yanıt önbelleğe yazılmaz', () async {
      for (final govde in [
        '<html>404</html>',
        jsonEncode([1]),
        jsonEncode({...ornekOzet(), 'surum': 2})
      ]) {
        SharedPreferences.setMockInitialValues({});
        final depo = YayinDeposu(
            istemci: MockClient(
                (_) async => http.Response.bytes(utf8.encode(govde), 200)),
            tercihler: await SharedPreferences.getInstance(),
            kok: _kok);
        await expectLater(depo.ozetiGetir(), throwsA(isA<YayinBicimHatasi>()),
            reason: govde);
        expect(depo.onbellektekiOzet(), isNull, reason: govde);
      }
    });

    test('UTF-8 olmayan yanıt da biçim hatasıdır', () async {
      SharedPreferences.setMockInitialValues({});
      final depo = YayinDeposu(
          istemci: MockClient(
              (_) async => http.Response.bytes([0x7b, 0xff, 0x7d], 200)),
          tercihler: await SharedPreferences.getInstance(),
          kok: _kok);
      await expectLater(depo.ozetiGetir(), throwsA(isA<YayinBicimHatasi>()));
    });

    test('önbellekteki bozuk kayıt yok sayılır ve silinir', () async {
      final depo = await _depo(_SahteSunucu({}),
          onbellek: {'yayin_v1:ozet.json': '{"surum": 1}'});
      expect(depo.onbellektekiOzet(), isNull);
      expect((await SharedPreferences.getInstance()).getKeys(), isEmpty);
    });

    test('il kimliği yola girmeden doğrulanır', () {
      expect(YayinDeposu.ilDosyasi('ISTANBUL'), 'il/istanbul.json');
      for (final kotu in ['istanbul', '../ozet', 'İSTANBUL', '']) {
        expect(() => YayinDeposu.ilDosyasi(kotu), throwsArgumentError,
            reason: kotu);
      }
    });
  });

  group('bildirim akışı', () {
    test('okunur ve önbelleğe yazılır', () async {
      final depo = await _depo(_SahteSunucu({'bildirimler.json': ornekAkis()}));
      expect((await depo.akisiGetir()).bildirimler, hasLength(2));
      expect(depo.onbellektekiAkis()!.bildirimler, hasLength(2));
    });

    test('404: eldeki akış silinmez, yoksa boş akış', () async {
      final bos = await _depo(_SahteSunucu({}));
      expect(await bos.akisiGetir(), same(BildirimAkisi.bos));

      await (await _depo(_SahteSunucu({'bildirimler.json': ornekAkis()})))
          .akisiGetir();
      final tercihler = await SharedPreferences.getInstance();
      final depo = YayinDeposu(
          istemci: _SahteSunucu({}).istemci, tercihler: tercihler, kok: _kok);
      expect((await depo.akisiGetir()).bildirimler, hasLength(2));
      expect(depo.onbellektekiAkis(), isNotNull);
    });

    test('404 dışındaki hata yutulmaz', () async {
      final depo = await _depo(_SahteSunucu({'bildirimler.json': 500}));
      await expectLater(depo.akisiGetir(), throwsA(isA<YayinOkumaHatasi>()));
    });
  });
}
