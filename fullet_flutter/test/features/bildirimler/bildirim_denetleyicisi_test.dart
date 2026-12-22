import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/data/yayin/yayin_deposu.dart';
import 'package:fullet_flutter/features/acilis/ilk_acilis.dart';
import 'package:fullet_flutter/features/bildirimler/bildirim_denetleyicisi.dart';
import 'package:fullet_flutter/features/fiyatlar/fiyatlar_denetleyicisi.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../data/yayin/ornek_yayin.dart';
import '../../data/yayin/sahte_sunucu.dart';
import 'sahte_abonelik.dart';

void main() {
  late SahteAbonelik abonelik;
  late FiyatlarDenetleyicisi fiyatlar;
  late bool izin;

  BildirimDenetleyicisi denetleyici(SharedPreferences prefs) =>
      BildirimDenetleyicisi(
        tercihler: prefs,
        fiyatlar: fiyatlar,
        abonelik: abonelik,
        izinVarMi: () async => izin,
        izinSor: () async => izin = true,
      );

  Future<BildirimDenetleyicisi> kur(
      [Map<String, Object> tercihler = const {
        'seciliIl': 'ISTANBUL',
        'defaultFuel': 'LPG',
      }]) async {
    SharedPreferences.setMockInitialValues(
        {ilkAcilisAnahtari: true, ...tercihler});
    final prefs = await SharedPreferences.getInstance();
    fiyatlar = FiyatlarDenetleyicisi(
      depo: YayinDeposu(
          istemci: SahteSunucu({
            'ozet.json': ornekOzet(),
            'il/ankara.json': {...ornekIl(), 'il': 'ANKARA', 'ad': 'Ankara'},
          }).istemci,
          tercihler: prefs,
          kok: ornekKok),
      tercihler: prefs,
    );
    return denetleyici(prefs);
  }

  setUp(() {
    abonelik = SahteAbonelik();
    izin = true;
  });

  test('varsayılan: seçili il ve yakıtta iki tür de açık', () async {
    final d = await kur();
    await d.yenile();
    expect(abonelik.aboneler, {'il_istanbul_lpg', 'beklenti_lpg'});
    expect((d.izinli, d.esitlenemedi), (true, false));

    abonelik.istekler.clear();
    await d.yenile();
    expect(abonelik.istekler, isEmpty, reason: 'uyuşan abonelik yinelenmez');
  });

  test('izin yokken abone olunmaz; izin verilince olunur, alınınca bırakılır',
      () async {
    izin = false;
    final d = await kur();
    await d.yenile();
    expect(abonelik.istekler, isEmpty);
    expect(d.davetGoster, isTrue);

    expect(await d.izinIste(), isTrue);
    await pumpEventQueue();
    expect(abonelik.aboneler, hasLength(2));
    expect(d.davetGoster, isFalse);

    izin = false;
    await d.yenile();
    expect(abonelik.aboneler, isEmpty);
  });

  test('izin baştan verili olsa da ilk açılış bitmeden abone olunmaz',
      () async {
    final d = await kur(const {ilkAcilisAnahtari: false});
    await d.yenile();
    expect(abonelik.istekler, isEmpty);
  });

  test('izin, aboneliğin ağ yanıtını beklemeden döner', () async {
    izin = false;
    final d = await kur();
    abonelik.bekle = Completer();
    expect(await d.izinIste(), isTrue);
    expect(d.izinli, isTrue);
    abonelik.bekle!.complete();
  });

  test('tür ve yakıt seçimi abonelikleri değiştirir', () async {
    final d = await kur();
    await d.yenile();
    await d.beklenenSec(false);
    expect(abonelik.aboneler, {'il_istanbul_lpg'});
    await d.yakitlariSec({'Motorin', 'Kursunsuz 95'});
    expect(abonelik.aboneler, {'il_istanbul_motorin', 'il_istanbul_benzin'});
    await d.gerceklesenSec(false);
    expect(abonelik.aboneler, isEmpty);
    await d.beklenenSec(true);
    expect(abonelik.aboneler, {'beklenti_motorin', 'beklenti_benzin'});
  });

  test('il değişince yeni ilin konusuna geçilir', () async {
    final d = await kur();
    await d.yenile();
    await fiyatlar.ilSec('ANKARA');
    await pumpEventQueue();
    expect(abonelik.aboneler, {'il_ankara_lpg', 'beklenti_lpg'});
  });

  test('il seçilmemişse yalnızca ülke geneli beklenti konusu', () async {
    final d = await kur(const {});
    await d.yenile();
    expect(abonelik.aboneler, {'beklenti_benzin'});
  });

  test("Fiyatlar'da başka yakıta bakmak bildirimi değiştirmez", () async {
    final d = await kur();
    await d.yenile();
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('defaultFuel', 'Motorin');
    await d.yenile();
    expect(abonelik.aboneler, {'il_istanbul_lpg', 'beklenti_lpg'});
  });

  test('ağ yokken söylenir, sonraki yenileme tamamlar', () async {
    final d = await kur();
    abonelik.hata = TimeoutException('ağ yok');
    await d.yenile();
    expect(abonelik.aboneler, isEmpty);
    expect(d.esitlenemedi, isTrue);
    abonelik.hata = null;
    await d.yenile();
    expect(abonelik.aboneler, hasLength(2));
    expect(d.esitlenemedi, isFalse);
  });

  test('yanıtı gelmeyen ama gerçekleşen abonelik sonradan bırakılabilir',
      () async {
    final d = await kur();
    abonelik
      ..hata = TimeoutException('yanıt yok')
      ..gecikmeli = true;
    await d.yenile();
    expect(abonelik.aboneler, isNotEmpty);
    abonelik.hata = null;
    await d.gerceklesenSec(false);
    await d.beklenenSec(false);
    expect(abonelik.aboneler, isEmpty);
  });

  test('yeni kurulumda (yedekten dönen tercihler) yeniden abone olunur',
      () async {
    final d = await kur();
    await d.yenile();
    abonelik
      ..kurulum = 'kurulum-2'
      ..aboneler.clear();
    await d.yenile();
    expect(abonelik.aboneler, hasLength(2));
  });

  test('eşitleme sürerken gelen değişiklik kaybolmaz', () async {
    final d = await kur();
    abonelik.bekle = Completer();
    final ilk = d.yenile();
    await pumpEventQueue();
    final secim = d.yakitlariSec({'Motorin'});
    await pumpEventQueue();
    abonelik.bekle!.complete();
    await Future.wait([ilk, secim]);
    expect(abonelik.aboneler, {'il_istanbul_motorin', 'beklenti_motorin'});
  });

  test('davet kapatılınca bir daha gösterilmez', () async {
    izin = false;
    final d = await kur();
    expect(d.davetGoster, isFalse, reason: 'izin henüz sorulmadı');
    await d.yenile();
    expect(d.davetGoster, isTrue);
    await d.davetiKapat();
    expect(d.davetGoster, isFalse);
    final yeni = denetleyici(await SharedPreferences.getInstance());
    await yeni.yenile();
    expect(yeni.davetGoster, isFalse);
  });
}
