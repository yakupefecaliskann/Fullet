import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/data/yayin/yayin_deposu.dart';
import 'package:fullet_flutter/features/bildirimler/bildirim_denetleyicisi.dart';
import 'package:fullet_flutter/features/fiyatlar/fiyatlar_denetleyicisi.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../data/yayin/ornek_yayin.dart';
import '../../data/yayin/sahte_sunucu.dart';
import '../../destek/olaylar.dart';
import '../../destek/saglayicilar.dart';
import 'sahte_abonelik.dart';

void main() {
  late SahteAbonelik abonelik;
  late FiyatlarDenetleyicisi fiyatlar;
  late bool izin;
  late bool pencereCikar;
  var kanalKapali = false;
  var sorulan = 0;

  BildirimDenetleyicisi denetleyici(SharedPreferences prefs) =>
      BildirimDenetleyicisi(
        tercihler: prefs,
        fiyatlar: fiyatlar,
        abonelik: abonelik,
        izinVarMi: () async => izin,
        izinSor: () async {
          sorulan++;
          return pencereCikar && (izin = true);
        },
        kanalKapaliMi: () async => kanalKapali,
      );

  Future<BildirimDenetleyicisi> kur(
      {Map<String, Object> tercihler = const {
        'seciliIl': 'ISTANBUL',
        'defaultFuel': 'LPG',
      },
      bool bildirimSecildi = true}) async {
    SharedPreferences.setMockInitialValues(
        {if (bildirimSecildi) ...bildirimAcik, ...tercihler});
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
    pencereCikar = true;
  });

  test('bildirimler açıkken seçili il ve yakıtın iki konusu', () async {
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
    expect(abonelik.belirtecIstegi, 0);

    expect(await d.bildirimleriAc(), isTrue);
    await pumpEventQueue();
    expect(abonelik.aboneler, hasLength(2));

    izin = false;
    await d.yenile();
    expect(abonelik.aboneler, isEmpty);
  });

  test('izin baştan verili olsa da sorulmadan abone olunmaz', () async {
    final d = await kur(bildirimSecildi: false);
    await d.yenile();
    await fiyatlar.ilSec('ANKARA');
    await d.yakitlariSec({'Motorin'});
    expect(abonelik.istekler, isEmpty);
    expect(abonelik.belirtecIstegi, 0, reason: 'belirteç de üretilmez');
    expect((d.gerceklesen, d.beklenen, d.davetGoster), (false, false, true));

    await d.bildirimleriAc();
    await pumpEventQueue();
    expect((d.gerceklesen, d.beklenen, d.davetGoster), (true, true, false));
    expect(abonelik.aboneler, {'il_ankara_motorin', 'beklenti_motorin'});
  });

  test('yalnızca bir tür açıkken izin istemek ötekini açmaz', () async {
    izin = false;
    final d = await kur(bildirimSecildi: false);
    await d.gerceklesenSec(true);
    expect(d.davetGoster, isFalse, reason: 'anahtar da bir yanıttır');
    await d.bildirimleriAc();
    await pumpEventQueue();
    expect(d.beklenen, isFalse);
    expect(abonelik.aboneler, {'il_istanbul_lpg'});
  });

  test('izin penceresi çıkmasa da telefondaki gerçek izin geçerlidir',
      () async {
    pencereCikar = false;
    final d = await kur(bildirimSecildi: false);
    expect(await d.bildirimleriAc(), isFalse);
    await pumpEventQueue();
    expect(d.izinli, isTrue);
    expect(abonelik.aboneler, hasLength(2));
  });

  test('izin, aboneliğin ağ yanıtını beklemeden döner', () async {
    izin = false;
    final d = await kur();
    abonelik.bekle = Completer();
    expect(await d.bildirimleriAc(), isTrue);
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
    final d = await kur(tercihler: const {});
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

  test('belirteç beklenirken değişen yakıt ilk aboneliği bozmaz', () async {
    final d = await kur();
    abonelik.belirtecBekle = Completer();
    final yenileme = d.yenile();
    await pumpEventQueue();
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('defaultFuel', 'Motorin');
    abonelik.belirtecBekle!.complete();
    await yenileme;
    expect(d.yakitlar, {'LPG'});
    expect(abonelik.aboneler, {'il_istanbul_lpg', 'beklenti_lpg'});
  });

  test("1.0.x'ten kalan Elektrik seçimi benzin sayılır", () async {
    final d = await kur(tercihler: const {
      'seciliIl': 'ISTANBUL',
      'defaultFuel': 'Elektrik',
    });
    await d.yenile();
    expect(d.yakitlar, {'Kursunsuz 95'});
    expect(d.esitlenemedi, isFalse);
    await d.yakitlariSec({...d.yakitlar, 'LPG'});
    expect(abonelik.aboneler, contains('il_istanbul_lpg'));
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
    abonelik.agGeldi();
    expect(abonelik.aboneler, isNotEmpty);
    await d.gerceklesenSec(false);
    await d.beklenenSec(false);
    expect(abonelik.aboneler, isEmpty);

    abonelik.istekler.clear();
    await d.yenile();
    expect(abonelik.istekler, isEmpty, reason: 'bırakma yinelenmez');
  });

  test('çevrimdışı kapatıp açınca kuyruktaki bırakma aboneliği götürmez',
      () async {
    final d = await kur();
    await d.yenile();
    abonelik
      ..hata = TimeoutException('ağ yok')
      ..gecikmeli = true;
    await d.gerceklesenSec(false);
    await d.gerceklesenSec(true);
    expect(d.esitlenemedi, isTrue);
    abonelik.agGeldi();
    await d.yenile();
    expect(abonelik.aboneler, {'il_istanbul_lpg', 'beklenti_lpg'});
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

  test('bildirim tercihi ölçülür: verildi, reddedildi, istenmedi', () async {
    final olaylar = olaylariIzle();
    final d = await kur(bildirimSecildi: false);
    await d.bildirimleriAc();
    izin = pencereCikar = false;
    await d.bildirimleriAc();
    await d.davetiKapat();
    expect(olaylar, [
      for (final yanit in ['granted', 'denied', 'declined'])
        'notification_choice {choice: $yanit}',
    ]);
  });

  test('çalışan bildirimlerin izni gidince söylenir; reddedene söylenmez',
      () async {
    final d = await kur();
    await d.yenile();
    expect(d.izinKayboldu, isFalse);
    izin = pencereCikar = false;
    await d.yenile();
    expect(d.izinKayboldu, isTrue);

    await d.bildirimleriAc();
    expect(d.izinKayboldu, isFalse, reason: 'pencerede yine hayır dedi');

    izin = true;
    await d.yenile();
    izin = false;
    await d.yenile();
    await d.izinUyarisiniKapat();
    await d.yenile();
    expect(d.izinKayboldu, isFalse, reason: 'uyarıyı kapattı');
  });

  test('ilk açılışta reddeden kullanıcıya izin uyarısı çıkmaz', () async {
    izin = pencereCikar = false;
    final d = await kur(bildirimSecildi: false);
    await d.bildirimleriAc();
    await d.yenile();
    expect(d.izinKayboldu, isFalse);
  });

  test('çift dokunma izni bir kez sorar', () async {
    izin = false;
    sorulan = 0;
    final d = await kur(bildirimSecildi: false);
    expect(await Future.wait([d.bildirimleriAc(), d.bildirimleriAc()]),
        [true, true]);
    expect(sorulan, 1);
  });

  test('davet kapatılınca bir daha gösterilmez', () async {
    final d = await kur(bildirimSecildi: false);
    expect(d.davetGoster, isTrue);
    await d.davetiKapat();
    expect(d.davetGoster, isFalse);
    final yeni = denetleyici(await SharedPreferences.getInstance());
    expect(yeni.davetGoster, isFalse);
  });

  test('kapandıktan sonra ne dinleyici çağrılır ne il izlenir', () async {
    final d = await kur();
    await d.yenile();
    abonelik.bekle = Completer();
    final secim = d.yakitlariSec({'Motorin'});
    await pumpEventQueue();
    d.dispose();
    abonelik.bekle!.complete();
    await expectLater(secim, completes);

    abonelik.istekler.clear();
    await fiyatlar.ilSec('ANKARA');
    await pumpEventQueue();
    expect(abonelik.istekler, isEmpty);
  });
}
