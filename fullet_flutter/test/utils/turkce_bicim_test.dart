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
}
