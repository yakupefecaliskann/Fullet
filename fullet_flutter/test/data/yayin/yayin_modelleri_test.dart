import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/data/yayin/yayin_modelleri.dart';

import 'ornek_yayin.dart';

/// JSON'a çevirip geri okur: testler gerçek jsonDecode türleriyle
/// (`Map<String, dynamic>`, `List<dynamic>`, int ya da double) çalışsın.
Map<String, Object?> _jsonDan(Map<String, Object?> m) =>
    jsonDecode(jsonEncode(m)) as Map<String, Object?>;

void main() {
  group('YayinOzeti', () {
    test('akışlar ve il listesi okunur; şüpheli olay gösterilmez', () {
      final ozet = YayinOzeti.fromJson(_jsonDan(ornekOzet()));
      expect(ozet.olusturma, DateTime.utc(2026, 12, 22, 3, 31, 5));
      expect(ozet.iller, {'ANKARA': 'Ankara', 'ISTANBUL': 'İstanbul'});

      final [zam, duzeltme] = ozet.zamAkisi;
      expect((zam.yakit, zam.yon, zam.fark, zam.teyitli),
          ('Motorin', Yon.zam, 1.2, true));
      expect(zam.markalar, {'Opet': 1.2, 'Petrol Ofisi': 1.19});
      // Tam sayı farkı (JSON'da -3) da double okunur.
      expect((duzeltme.fark, duzeltme.supheli, duzeltme.supheliNeden),
          (-3.0, true, 'duzeltme'));
      expect(ozet.gosterilecekOlaylar, [zam]);

      final [gerceklesen, beklenen] = ozet.beklentiler;
      expect(gerceklesen.durum, BeklentiDurumu.gerceklesti);
      expect(gerceklesen.gerceklesme, zam.zaman);
      expect((beklenen.durum, beklenen.tutar, beklenen.gerceklesme),
          (BeklentiDurumu.beklenen, null, null));
      expect((beklenen.kaynakSayisi, beklenen.karsiKaynakSayisi), (2, 1));
    });

    test('bilinmeyen alan yok sayılır (alan eklemek sürüm değiştirmez)', () {
      final ozet = YayinOzeti.fromJson(
          _jsonDan({...ornekOzet(), 'yeni_alan': 1, 'beklentiler': []}));
      expect(ozet.beklentiler, isEmpty);
    });
  });

  test('IlFiyatlari: marka kayıtları, isteğe bağlı alanlar boş kalabilir', () {
    final il = IlFiyatlari.fromJson(_jsonDan(ornekIl()));
    expect((il.il, il.ad), ('ISTANBUL', 'İstanbul'));
    expect(il.yakitlar.keys, ['Motorin', 'LPG']);

    final [opet, tp] = il.yakitlar['Motorin']!;
    expect((opet.marka, opet.fiyat, opet.istasyon), ('Opet', 61.89, 412));
    expect(opet.sonDogrulama, DateTime.utc(2026, 12, 22, 3, 24, 41));
    expect((opet.sonDegisim!.fark, opet.sonDegisim!.tarih),
        (1.2, DateTime.utc(2026, 12, 20, 21)));
    expect((opet.enDusuk, opet.enYuksek), (61.79, 61.89));

    expect((tp.sonDogrulama, tp.sonDegisim, tp.enDusuk), (null, null, null));
  });

  test('BildirimAkisi: kayıtlar kimlik ve karar anıyla okunur', () {
    final akis = BildirimAkisi.fromJson(_jsonDan(ornekAkis()));
    expect(akis.guncelleme, DateTime.utc(2026, 12, 22, 3, 32));
    final [gerceklesen, beklenen] = akis.bildirimler;
    expect(gerceklesen.kimlik, 'gerceklesti:Motorin:zam:2026-12-20T21:00:00Z');
    expect((gerceklesen.tur, gerceklesen.tutar), (AkisTuru.gerceklesti, 1.2));
    expect(gerceklesen.karar.difference(gerceklesen.olayZamani),
        const Duration(minutes: 41));
    expect((beklenen.tur, beklenen.yon, beklenen.tutar),
        (AkisTuru.beklenen, Yon.indirim, null));
    expect(BildirimAkisi.bos.bildirimler, isEmpty);
  });

  test('bu sürümün bilmediği değeri taşıyan kayıt atlanır, gerisi okunur', () {
    Map<String, Object?> degisik(
            Map<String, Object?> dosya, String liste, String alan) =>
        _jsonDan({
          ...dosya,
          liste: [
            {...(dosya[liste]! as List).first as Map, alan: 'yeni_deger'},
            (dosya[liste]! as List).last,
          ],
        });
    final olaylar =
        YayinOzeti.fromJson(degisik(ornekOzet(), 'zam_akisi', 'yon')).zamAkisi;
    expect(olaylar.map((o) => o.yakit), ['Kursunsuz 95']);
    for (final alan in ['yon', 'durum']) {
      final ozet =
          YayinOzeti.fromJson(degisik(ornekOzet(), 'beklentiler', alan));
      expect(ozet.beklentiler.map((b) => b.yakit), ['LPG'], reason: alan);
    }
    for (final alan in ['yon', 'tur']) {
      final akis =
          BildirimAkisi.fromJson(degisik(ornekAkis(), 'bildirimler', alan));
      expect(akis.bildirimler.map((k) => k.yakit), ['LPG'], reason: alan);
    }
  });

  group('bozuk yayın YayinBicimHatasi verir', () {
    void hatali(String ad, Map<String, Object?> json, String mesajParcasi,
        Object Function(Map<String, Object?>) coz) {
      test(ad, () {
        expect(
          () => coz(_jsonDan(json)),
          throwsA(isA<YayinBicimHatasi>()
              .having((h) => h.mesaj, 'mesaj', contains(mesajParcasi))),
        );
      });
    }

    hatali('başka sürüm', {...ornekOzet(), 'surum': 2}, 'sürüm 2',
        YayinOzeti.fromJson);
    hatali('sürüm yok', {...ornekAkis()}..remove('surum'), 'sürüm null',
        BildirimAkisi.fromJson);
    hatali('zorunlu alan yok', {...ornekIl()}..remove('ad'),
        'ad: String bekleniyordu, alan boş ya da yok', IlFiyatlari.fromJson);
    hatali('saat dilimsiz tarih', ornekOzet(olusturma: '2026-12-22T03:31:05'),
        'saat dilimli ISO-8601 değil', YayinOzeti.fromJson);
    hatali(
        'bozuk kayıt sırasıyla söylenir',
        {
          ...ornekOzet(),
          'zam_akisi': [
            (ornekOzet()['zam_akisi']! as List).first,
            {...(ornekOzet()['zam_akisi']! as List).last as Map}
              ..remove('fark'),
          ],
        },
        'zam_akisi[1]: fark: num bekleniyordu',
        YayinOzeti.fromJson);
    hatali('liste yerine nesne', {...ornekAkis(), 'bildirimler': {}},
        'bildirimler: List<Object?> bekleniyordu', BildirimAkisi.fromJson);
    hatali(
        'listede nesne olmayan öğe',
        {
          ...ornekAkis(),
          'bildirimler': [1]
        },
        'bildirimler[0]',
        BildirimAkisi.fromJson);
  });
}
