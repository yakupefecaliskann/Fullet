import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/puan/puan_istegi.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  late DateTime simdi;
  late int pencere;
  late PuanIstegi puan;

  Future<void> kur({Future<void> Function()? ac}) async {
    SharedPreferences.setMockInitialValues({});
    simdi = DateTime.utc(2027, 1, 4, 9);
    pencere = 0;
    puan = PuanIstegi(
      tercihler: await SharedPreferences.getInstance(),
      saat: () => simdi,
      pencereyiAc: ac ?? () async => pencere++,
    );
  }

  Future<void> gunlerKullan(int gun) async {
    for (var i = 0; i < gun; i++) {
      await puan.kullanildi();
      simdi = simdi.add(const Duration(days: 1));
    }
  }

  test('beş ayrı gün kullanılmadan istenmez; aynı gün bir kez sayılır',
      () async {
    await kur();
    for (var i = 0; i < 10; i++) {
      await puan.kullanildi();
    }
    await gunlerKullan(4);
    await puan.uygunsaIste();
    expect(pencere, 0);
    await gunlerKullan(1);
    await puan.uygunsaIste();
    expect(pencere, 1);
  });

  test('gün Türkiye saatiyle değişir', () async {
    await kur();
    await gunlerKullan(4);
    // Son gün 7 Ocak; 20:59 UTC hâlâ 7 Ocak, 21:00 UTC Türkiye'de 8 Ocak.
    simdi = DateTime.utc(2027, 1, 7, 20, 59);
    await puan.kullanildi();
    await puan.uygunsaIste();
    expect(pencere, 0);
    simdi = DateTime.utc(2027, 1, 7, 21);
    await puan.kullanildi();
    await puan.uygunsaIste();
    expect(pencere, 1);
  });

  test('dört ayda en çok bir kez istenir', () async {
    await kur();
    await gunlerKullan(5);
    await puan.uygunsaIste();
    simdi = simdi.add(const Duration(days: 119));
    await puan.uygunsaIste();
    expect(pencere, 1);
    simdi = simdi.add(const Duration(days: 1));
    await puan.uygunsaIste();
    expect(pencere, 2);
  });

  test('pencere düşerse uygulama sürer ve hemen yeniden denenmez', () async {
    var deneme = 0;
    await kur(ac: () async {
      deneme++;
      throw Exception('Play yok');
    });
    await gunlerKullan(5);
    await puan.uygunsaIste();
    await puan.uygunsaIste();
    expect(deneme, 1);
  });
}
