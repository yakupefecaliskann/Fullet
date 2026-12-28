// Testlerin ortak yayın örnekleri. Alanlar üreticiyle aynı (yayin_modelleri.dart
// başındaki dosyalar); tarihler freshness.iso_utc gibi saniyeli ve Z sonekli.

Map<String, Object?> ornekOzet({String olusturma = '2026-12-22T03:31:05Z'}) => {
      'surum': 1,
      'olusturma': olusturma,
      'zam_akisi': [
        {
          'yakit': 'Motorin',
          'yon': 'zam',
          'fark': 1.2,
          'zaman': '2026-12-20T21:00:00Z',
          'markalar': {'Opet': 1.2, 'Petrol Ofisi': 1.19},
          'teyitli': true,
          'supheli': false,
          'supheli_neden': null,
        },
        {
          'yakit': 'Kursunsuz 95',
          'yon': 'indirim',
          'fark': -3,
          'zaman': '2026-12-18T09:00:00Z',
          'markalar': {'Aytemiz': -3},
          'teyitli': false,
          'supheli': true,
          'supheli_neden': 'duzeltme',
        },
      ],
      'beklentiler': [
        {
          'yakit': 'Motorin',
          'yon': 'zam',
          'tutar': 1.25,
          'kaynak_sayisi': 4,
          'karsi_kaynak_sayisi': 0,
          'bildirime_uygun': false,
          'ilk_haber': '2026-12-19T08:12:00Z',
          'son_haber': '2026-12-20T15:40:00Z',
          'durum': 'gerceklesti',
          'gerceklesen_fark': 1.2,
          'gerceklesme': '2026-12-20T21:00:00Z',
        },
        {
          'yakit': 'LPG',
          'yon': 'indirim',
          'tutar': null,
          'kaynak_sayisi': 2,
          'karsi_kaynak_sayisi': 1,
          'bildirime_uygun': false,
          'ilk_haber': '2026-12-21T10:00:00Z',
          'son_haber': '2026-12-21T12:00:00Z',
          'durum': 'beklenen',
          'gerceklesen_fark': null,
          'gerceklesme': null,
        },
      ],
      'haberler': [
        {
          'baslik': 'LPG’ye indirim geliyor',
          'kaynak': 'NTV',
          'link': 'https://ornek.test/lpg',
          'tarih': '2026-12-21T12:00:00Z',
          'yon': 'indirim',
          'yakitlar': ['LPG'],
        },
        {
          'baslik': 'Akaryakıta zam ve indirim haberleri',
          'kaynak': 'Sözcü',
          'link': 'https://ornek.test/akaryakit',
          'tarih': '2026-12-20T12:00:00Z',
          'yon': null,
          'yakitlar': <String>[],
        },
      ],
      'iller': {
        'ANKARA': {'ad': 'Ankara', 'dosya': 'il/ankara.json'},
        'ISTANBUL': {'ad': 'İstanbul', 'dosya': 'il/istanbul.json'},
      },
    };

Map<String, Object?> ornekIl({String olusturma = '2026-12-22T03:31:05Z'}) => {
      'surum': 1,
      'olusturma': olusturma,
      'il': 'ISTANBUL',
      'ad': 'İstanbul',
      'yakitlar': {
        'Motorin': [
          {
            'marka': 'Opet',
            'fiyat': 61.89,
            'istasyon': 412,
            'durum': 'fresh',
            'son_dogrulama': '2026-12-22T03:24:41Z',
            'son_degisim': {'fark': 1.2, 'tarih': '2026-12-20T21:00:00Z'},
            'en_dusuk': 61.79,
            'en_yuksek': 61.89,
          },
          {
            'marka': 'Türkiye Petrolleri',
            'fiyat': 61.5,
            'istasyon': 30,
            'durum': 'stale',
            'son_dogrulama': null,
            'son_degisim': null,
          },
        ],
        'LPG': [
          {
            'marka': 'Petrol Ofisi',
            'fiyat': 29.49,
            'istasyon': 380,
            'durum': 'fresh',
            'son_dogrulama': '2026-12-22T03:22:10Z',
            'son_degisim': null,
          },
        ],
      },
    };

Map<String, Object?> ornekAkis({String guncelleme = '2026-12-22T03:32:00Z'}) =>
    {
      'surum': 1,
      'guncelleme': guncelleme,
      'bildirimler': [
        {
          'kimlik': 'gerceklesti:Motorin:zam:2026-12-20T21:00:00Z',
          'tur': 'gerceklesti',
          'yakit': 'Motorin',
          'yon': 'zam',
          'tutar': 1.2,
          'baslik': 'Motorine 1,20 TL zam geldi',
          'metin': '2 marka uyguladı.',
          'olay_zamani': '2026-12-20T21:00:00Z',
          'konu_sayisi': 81,
          'karar': '2026-12-20T21:41:00Z',
          'gonderim': 'planlandi',
        },
        {
          'kimlik': 'beklenti:LPG:indirim:2026-12-21T10:00:00Z',
          'tur': 'beklenen',
          'yakit': 'LPG',
          'yon': 'indirim',
          'tutar': null,
          'baslik': "LPG'ye indirim bekleniyor",
          'metin': '3 haber kaynağı yazıyor; kesinleşmedi.',
          'olay_zamani': '2026-12-21T12:00:00Z',
          'konu_sayisi': 1,
          'karar': '2026-12-21T15:30:00Z',
          'gonderim': 'planlandi',
        },
      ],
    };
