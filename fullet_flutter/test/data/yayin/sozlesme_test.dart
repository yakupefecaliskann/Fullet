import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/data/yayin/yayin_modelleri.dart';
import 'package:fullet_flutter/features/bildirimler/bildirim_konulari.dart';
import 'package:fullet_flutter/providers/user_preferences_provider.dart';
import 'package:fullet_flutter/utils/iller.dart';

/// Üreticinin (scraper) gerçekten yazdığı dosyalar; içerikleri
/// scraper/test_yayin_sozlesmesi.py ile üretilir ve orada denetlenir. Bu test
/// uygulamanın onları eksiksiz okuduğunu gösterir: bir kayıt atlanırsa ya da
/// alan adı değişirse düşer.
Map<String, Object?> _oku(String ad) =>
    jsonDecode(File('test/data/yayin/sozlesme/$ad').readAsStringSync())
        as Map<String, Object?>;

/// Kayıtlardaki alanlar tam olarak [okunan] ve [yokSayilan] olmalı. İsteğe
/// bağlı bir alanın adı değişirse model onu sessizce boş okur; bu denetim düşer.
void _alanlar(Object? kayitlar, Set<String> okunan,
    {Set<String> yokSayilan = const {}}) {
  expect({for (final k in kayitlar! as List) ...(k as Map).keys},
      {...okunan, ...yokSayilan});
}

void main() {
  test('ozet.json', () {
    final json = _oku('ozet.json');
    final ozet = YayinOzeti.fromJson(json);
    expect(ozet.zamAkisi, hasLength((json['zam_akisi']! as List).length));
    expect(ozet.beklentiler, hasLength((json['beklentiler']! as List).length));
    expect(ozet.iller, iller);
    _alanlar(json['zam_akisi'], {
      'yakit', 'yon', 'fark', 'zaman', 'markalar', //
      'teyitli', 'supheli', 'supheli_neden',
    });
    _alanlar(json['beklentiler'], {
      'yakit', 'yon', 'tutar', 'kaynak_sayisi', 'karsi_kaynak_sayisi', //
      'bildirime_uygun', 'ilk_haber', 'son_haber', 'durum',
      'gerceklesen_fark', 'gerceklesme',
      'beklenen_gun',
    });
    _alanlar(json['haberler'],
        {'baslik', 'kaynak', 'link', 'tarih', 'yon', 'yakitlar'});
    expect(ozet.haberler, hasLength((json['haberler']! as List).length));
    expect(ozet.beklentiler.first.beklenenGun, DateTime.utc(2027));

    final [motorin] = ozet.gosterilecekOlaylar.toList();
    expect((motorin.yakit, motorin.yon, motorin.fark, motorin.teyitli),
        ('Motorin', Yon.zam, 2.1, true));
    expect(ozet.beklentiler.map((b) => (b.yakit, b.tutar, b.kaynakSayisi)),
        [('Kursunsuz 95', 1.5, 3), ('LPG', null, 2)]);
  });

  test('il/istanbul.json', () {
    final json = _oku('istanbul.json');
    final il = IlFiyatlari.fromJson(json);
    final motorin = (json['yakitlar']! as Map)['Motorin'] as List;
    _alanlar(
      motorin,
      {
        'marka', 'fiyat', 'istasyon', 'son_dogrulama', 'son_degisim', //
        'en_dusuk', 'en_yuksek',
      },
      // Tazelik son_dogrulama'dan hesaplanır (MarkaFiyati.sonDogrulama).
      yokSayilan: {'durum'},
    );
    expect((il.il, il.ad), ('ISTANBUL', 'İstanbul'));
    final [aytemiz, opet, po] = il.yakitlar['Motorin']!;
    expect((aytemiz.fiyat, aytemiz.sonDogrulama), (87.0, null));
    expect((opet.enDusuk, opet.enYuksek), (87.81, 87.95));
    expect((po.fiyat, po.sonDegisim!.fark), (87.9, 2.1));
    expect(il.yakitlar['LPG']!.single.marka, 'Petrol Ofisi');
  });

  test('bildirim konuları ve kanal gönderenle aynı', () {
    final json = _oku('konular.json');
    expect(json['kanal'], zamKanali);
    const yakitlar = UserPreferencesProvider.supportedFuels;
    expect(json['il'], {for (final y in yakitlar) y: ilKonusu('ISTANBUL', y)});
    expect(json['beklenti'], {for (final y in yakitlar) y: beklentiKonusu(y)});
  });

  test('bildirimler.json', () {
    final json = _oku('bildirimler.json');
    final akis = BildirimAkisi.fromJson(json);
    expect(akis.bildirimler, hasLength((json['bildirimler']! as List).length));
    _alanlar(
      json['bildirimler'],
      {
        'kimlik', 'tur', 'yakit', 'yon', 'tutar', 'baslik', 'metin', //
        'olay_zamani', 'karar', 'gonderim', 'konu_sayisi',
      },
    );
    expect(akis.bildirimler.map((k) => k.tur),
        [AkisTuru.beklenen, AkisTuru.gerceklesti]);
    expect(akis.bildirimler.map((k) => k.planlandi), [true, true]);
  });
}
