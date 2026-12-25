import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/data/defter/dolum_deposu.dart';
import 'package:fullet_flutter/features/defter/defter_denetleyicisi.dart';

import '../../data/defter/ornek_dolum.dart';

void main() {
  final a = ornekDolum('a', '2026-12-03');
  final b = ornekDolum('b', '2026-12-10');
  final c = ornekDolum('c', '2026-11-20');

  late DolabilenTercihler tercihler;
  DefterDenetleyicisi kur() =>
      DefterDenetleyicisi(depo: DolumDeposu(tercihler));
  setUp(() => tercihler = DolabilenTercihler());

  List<String> kimlikler(DefterDenetleyicisi d) =>
      [for (final dolum in d.dolumlar) dolum.kimlik];

  test('eklenenler yeniden eskiye durur ve cihazda kalır', () async {
    final d = kur();
    for (final dolum in [a, b, c]) {
      expect(await d.ekle(dolum), isTrue);
    }
    expect(kimlikler(d), ['b', 'a', 'c']);
    final yeni = kur();
    expect(yeni.okundu, isFalse);
    await pumpEventQueue();
    expect(yeni.okundu, isTrue);
    expect(kimlikler(yeni), ['b', 'a', 'c']);
  });

  test('aynı gün son eklenen üstte, km varsa büyük olan', () async {
    final d = kur();
    await d.ekle(ornekDolum('ilk', '2026-12-03'));
    await d.ekle(ornekDolum('son', '2026-12-03'));
    expect(kimlikler(d), ['son', 'ilk']);
    await d.ekle(ornekDolum('km2', '2026-12-03', km: 2000));
    await d.ekle(ornekDolum('km1', '2026-12-03', km: 1000));
    expect(kimlikler(d), ['km2', 'km1', 'son', 'ilk']);
  });

  test('aynı anda gelen değişiklikler birbirini ezmez', () async {
    final d = kur();
    await Future.wait([d.ekle(a), d.ekle(b), d.sil(a), d.ekle(c)]);
    expect(kimlikler(d), ['b', 'c']);
    final yeni = kur();
    await pumpEventQueue();
    expect(kimlikler(yeni), ['b', 'c']);
  });

  test('düzenleme yerini alır ve sırayı yeniler', () async {
    final d = kur();
    await d.ekle(a);
    await d.ekle(b);
    await d.duzenle(ornekDolum('a', '2026-12-20', tutar: 1000));
    expect(kimlikler(d), ['a', 'b']);
    expect(d.dolumlar.first.tutar, 1000);
  });

  test('silinen, yeniden eklenince eski yerine döner', () async {
    final d = kur();
    for (final dolum in [a, b, c]) {
      await d.ekle(dolum);
    }
    await d.sil(a);
    expect(kimlikler(d), ['b', 'c']);
    await d.ekle(a);
    expect(kimlikler(d), ['b', 'a', 'c']);
  });

  test('yazılamayan değişiklik ekrana yansımaz ve söylenir', () async {
    final d = kur();
    await d.ekle(a);
    var bildirim = 0;
    d.addListener(() => bildirim++);
    tercihler.dolu = true;
    expect(await d.ekle(b), isFalse);
    expect(await d.sil(a), isFalse);
    expect(await d.geriYukle([c]), isNull);
    expect(kimlikler(d), ['a']);
    expect(bildirim, 0);
    tercihler.dolu = false;
    expect(await d.ekle(b), isTrue);
    expect(kimlikler(d), ['b', 'a']);
  });

  test('geri yükleme birleştirir: olan değişmez, yinelenen eklenmez', () async {
    final d = kur();
    await d.ekle(ornekDolum('a', '2026-12-03', tutar: 999));
    expect(await d.geriYukle([a, b, b, c]), 2);
    expect(kimlikler(d), ['b', 'a', 'c']);
    expect(d.dolumlar[1].tutar, 999);
    expect(await d.geriYukle([a, b, c]), 0);
  });

  test('okunamayan kayıt söylenir, "Tamam" kapatır', () async {
    tercihler = DolabilenTercihler({DolumDeposu.anahtar: 'bozuk'});
    final d = kur();
    await pumpEventQueue();
    expect(d.okunamayanVar, isTrue);
    expect(d.okunamayanMetni, 'bozuk');
    await d.okunamayanlarGoruldu();
    expect(d.okunamayanVar, isFalse);
  });

  test('kapatılan denetleyici süren okumadan etkilenmez', () async {
    kur().dispose();
    await pumpEventQueue();
  });
}
