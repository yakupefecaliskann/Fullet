import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/data/defter/dolum_deposu.dart';

import 'ornek_dolum.dart';

String _kayit(List<Object?> dolumlar, {Object? surum = 1}) =>
    jsonEncode({'surum': surum, 'dolumlar': dolumlar});

void main() {
  final a = ornekDolum('a', '2026-12-03', km: 84250, marka: 'Opet');
  final b = ornekDolum('b', '2026-12-10');

  Future<List<String>> kimlikler(DolumDeposu depo) async =>
      [for (final d in await depo.oku()) d.kimlik];

  test('kayıt yokken boş; yazılan geri okunur', () async {
    final tercihler = DolabilenTercihler();
    expect(await DolumDeposu(tercihler).oku(), isEmpty);
    await DolumDeposu(tercihler).yaz([a, b]);
    final okunan = await DolumDeposu(tercihler).oku();
    expect(okunan.map((d) => d.toJson()), [a.toJson(), b.toJson()]);
    expect(DolumDeposu(tercihler).gorulmemisOkunamayanVar, isFalse);
  });

  group('bozuk kayıt silinmez', () {
    for (final (ad, ham) in [
      ('yarım JSON', '{"surum":1,"dolumlar":[{"kiml'),
      ('kökü liste', '[]'),
      ('yeni sürüm', _kayit([a.toJson()], surum: 2)),
      ('listesi yok', '{"surum":1}'),
    ]) {
      test(ad, () async {
        final tercihler = DolabilenTercihler({DolumDeposu.anahtar: ham});
        final depo = DolumDeposu(tercihler);
        expect(await depo.oku(), isEmpty);
        expect(tercihler.disk[DolumDeposu.okunamayanAnahtari], [ham]);
        expect(depo.gorulmemisOkunamayanVar, isTrue);
        await depo.yaz([b]);
        expect(tercihler.disk[DolumDeposu.okunamayanAnahtari], [ham]);
        expect(await kimlikler(DolumDeposu(tercihler)), ['b']);
      });
    }

    test('sağlam dolumlar okunur, ham metnin bütünü kenara alınır', () async {
      final ham = _kayit([
        a.toJson(),
        {...b.toJson(), 'litre': -1},
      ]);
      final tercihler = DolabilenTercihler({DolumDeposu.anahtar: ham});
      expect(await kimlikler(DolumDeposu(tercihler)), ['a']);
      expect(tercihler.disk[DolumDeposu.okunamayanAnahtari], [ham]);
    });

    test('aynı kimlik ikinci kez gelirse sessizce atılmaz', () async {
      final tercihler = DolabilenTercihler({
        DolumDeposu.anahtar: _kayit([a.toJson(), a.toJson()]),
      });
      final depo = DolumDeposu(tercihler);
      expect(await kimlikler(depo), ['a']);
      expect(depo.gorulmemisOkunamayanVar, isTrue);
    });

    test('her açılışta yeniden eklenmez, eski kenardakiler korunur', () async {
      final tercihler = DolabilenTercihler({
        DolumDeposu.anahtar: 'bozuk',
        DolumDeposu.okunamayanAnahtari: ['eski'],
      });
      await DolumDeposu(tercihler).oku();
      await DolumDeposu(tercihler).oku();
      expect(tercihler.disk[DolumDeposu.okunamayanAnahtari], ['eski', 'bozuk']);
    });

    test('"Tamam" denince uyarı kapanır, yeni bozulmada yeniden açılır',
        () async {
      final tercihler = DolabilenTercihler({DolumDeposu.anahtar: 'bozuk'});
      final depo = DolumDeposu(tercihler);
      await depo.oku();
      await depo.okunamayanlarGoruldu();
      expect(depo.gorulmemisOkunamayanVar, isFalse);
      await tercihler.setString(DolumDeposu.anahtar, 'yine bozuk');
      final yeni = DolumDeposu(tercihler);
      await yeni.oku();
      expect(yeni.gorulmemisOkunamayanVar, isTrue);
    });
  });

  test('yazılamazsa hata verir', () async {
    final tercihler = DolabilenTercihler()..dolu = true;
    await expectLater(
        DolumDeposu(tercihler).yaz([a]), throwsA(isA<DefterYazmaHatasi>()));
    expect(tercihler.disk, isEmpty);
  });

  test('bozuk kayıt kenara alınamadıysa üstüne yazılmaz', () async {
    final tercihler = DolabilenTercihler({DolumDeposu.anahtar: 'bozuk'})
      ..dolu = true;
    final depo = DolumDeposu(tercihler);
    expect(await depo.oku(), isEmpty);
    expect(depo.okunamayanlar, {'bozuk'});
    await expectLater(depo.yaz([a]), throwsA(isA<DefterYazmaHatasi>()));

    // Yer açılınca önce ham metin, sonra defter yazılır.
    tercihler.dolu = false;
    await depo.yaz([a]);
    expect(tercihler.disk[DolumDeposu.okunamayanAnahtari], ['bozuk']);
    expect(await kimlikler(DolumDeposu(tercihler)), ['a']);
  });
}
