import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/utils/turkce_bicim.dart';

void main() {
  test('tutar iki basamak ve virgülle', () {
    expect(tlMetni(76.8), '76,80');
    expect(tlMetni(-1.2), '-1,20');
  });

  test('gün Türkiye saatiyle yazılır', () {
    // 21.00Z Türkiye'de ertesi günün gece yarısı: zam o gün uygulanır.
    expect(gunMetni(DateTime.utc(2026, 12, 20, 21)), '21 Ara');
    expect(gunMetni(DateTime.utc(2026, 12, 20, 20, 59)), '20 Ara');
    expect(gunMetni(DateTime.utc(2026, 12, 31, 22)), '1 Oca');
  });

  test('ne kadar önce', () {
    final an = DateTime.utc(2026, 12, 22, 3);
    String sonra(Duration sure) => onceMetni(an, an.add(sure));
    expect(sonra(const Duration(seconds: -30)), 'az önce');
    expect(sonra(const Duration(seconds: 59)), 'az önce');
    expect(sonra(const Duration(minutes: 1)), '1 dk önce');
    expect(sonra(const Duration(minutes: 59)), '59 dk önce');
    expect(sonra(const Duration(hours: 1)), '1 sa önce');
    expect(sonra(const Duration(hours: 47)), '47 sa önce');
    expect(sonra(const Duration(hours: 48)), '2 gün önce');
  });

  test('yakıt adları; bilinmeyen yakıt olduğu gibi', () {
    expect(['Kursunsuz 95', 'Motorin', 'LPG', 'CNG'].map(yakitAdi),
        ['Benzin', 'Motorin', 'LPG', 'CNG']);
    expect(['Kursunsuz 95', 'Motorin', 'LPG', 'CNG'].map(yakitaMetni),
        ['Benzine', 'Motorine', "LPG'ye", 'CNG için']);
  });

  test('ad sıralaması', () {
    expect(veIleSirala([]), '');
    expect(veIleSirala(['Opet']), 'Opet');
    expect(veIleSirala(['Opet', 'Shell']), 'Opet ve Shell');
    expect(veIleSirala(['Aytemiz', 'Opet', 'Shell']), 'Aytemiz, Opet ve Shell');
  });

  test('Türk alfabesine göre sıralama', () {
    final sirali = [
      'Bursa', 'Çanakkale', 'Denizli', 'Isparta', 'İstanbul', 'İzmir', //
      'Kars', 'Siirt', 'Sivas', 'Şanlıurfa', 'Van',
    ];
    expect([...sirali.reversed]..sort(turkceKarsilastir), sirali);
    expect(turkceKarsilastir('Van', 'Vanlı'), lessThan(0));
    expect(turkceKarsilastir('Van', 'Van'), 0);
  });

  test('uzaklık: 10 metreye yuvarlanır, 10 km altında bir basamak', () {
    expect(uzaklikMetni(0.0), '0 m');
    expect(uzaklikMetni(0.847), '850 m');
    expect(uzaklikMetni(0.994), '990 m');
    expect(uzaklikMetni(0.996), '1,0 km');
    expect(uzaklikMetni(9.94), '9,9 km');
    expect(uzaklikMetni(9.96), '10 km');
    expect(uzaklikMetni(34.4), '34 km');
  });

  test('binlik ayraçlı sayılar', () {
    expect([0.0, 999.99, 1000.0, 1234567.5].map(tutarMetni),
        ['0,00', '999,99', '1.000,00', '1.234.567,50']);
    expect([7, 999, 84250, 1234567].map(tamsayiMetni),
        ['7', '999', '84.250', '1.234.567']);
  });

  test(
      'yazılan sayı: virgül ondalık, nokta binlik; klavyede virgül yoksa nokta',
      () {
    expect(sayiOku('45,5'), 45.5);
    expect(sayiOku(' 45 '), 45);
    expect(sayiOku('45.5'), 45.5);
    expect(sayiOku('45.75'), 45.75);
    expect(sayiOku('1.250'), 1250);
    expect(sayiOku('1.250,75'), 1250.75);
    expect(sayiOku('1250.755'), 1250.755);
    for (final sayiDegil in [
      '', ',', '.', '-5', '+5', 'NaN', 'Infinity', '1e3', '1,2,3', '1.2.3', //
      '1,250.75', '45,', ',5', '4 5', '0x10',
    ]) {
      expect(sayiOku(sayiDegil), isNull, reason: '"$sayiDegil"');
    }
  });

  test('takvim günü Türkiye saatiyle; ay ve gün Türkçe', () {
    expect(turkiyeGunu(DateTime.utc(2026, 12, 31, 20, 59)),
        DateTime.utc(2026, 12, 31));
    expect(turkiyeGunu(DateTime.utc(2026, 12, 31, 21)), DateTime.utc(2027));
    expect(ayMetni(DateTime.utc(2026, 8)), 'Ağustos 2026');
    expect(uzunGunMetni(DateTime.utc(2026, 12, 3)), '3 Aralık 2026');
    expect(gunMetni(DateTime.utc(2026, 12, 3)), '3 Ara');
  });

  test('yakıt adı geri çevrilir', () {
    for (final yakit in ['Kursunsuz 95', 'Motorin', 'LPG']) {
      expect(yakitKodu(yakitAdi(yakit)), yakit);
    }
  });
}
