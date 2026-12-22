// Uygulamanın okuduğu durağan yayının (/Fullet/veri/v1/, B8) modelleri.
//
// Sözleşme üreticide: scraper/yayin_verisi.py (dosyalar), zam_tespiti.py
// (piyasa_olayi_json, il_ozeti), zam_beklentisi.py (beklenti_json) ve
// bildirim.py (akış kaydı). Var olan alan kaldırılmaz ya da anlamı değişmez;
// alan eklemek sürüm değiştirmez, bilinmeyen alan yok sayılır. Uyumsuz bir
// değişiklik yeni bir klasör (v2) açar.

/// Bu modellerin okuduğu yayın sürümü (klasör `v1`).
const yayinSurumu = 1;

/// Yayın dosyası beklenen biçimde değil. Önbellekteki eski veri korunur.
class YayinBicimHatasi implements Exception {
  const YayinBicimHatasi(this.mesaj);
  final String mesaj;

  @override
  String toString() => 'YayinBicimHatasi: $mesaj';
}

/// Fiyat değişiminin yönü (`yon`).
enum Yon {
  zam,
  indirim;

  static Yon oku(Object? deger) => switch (deger) {
        'zam' => Yon.zam,
        'indirim' => Yon.indirim,
        _ => throw YayinBicimHatasi('bilinmeyen yön: $deger'),
      };
}

/// Haberden beklenen değişimin durumu (zam_beklentisi.durum_belirle).
enum BeklentiDurumu {
  beklenen,
  gerceklesti,
  yansimadi;

  static BeklentiDurumu oku(Object? deger) => switch (deger) {
        'beklenen' => BeklentiDurumu.beklenen,
        'gerceklesti' => BeklentiDurumu.gerceklesti,
        'yansimadi' => BeklentiDurumu.yansimadi,
        _ => throw YayinBicimHatasi('bilinmeyen beklenti durumu: $deger'),
      };
}

/// Akış kaydının türü (bildirim.py).
enum AkisTuru {
  gerceklesti,
  beklenen;

  static AkisTuru oku(Object? deger) => switch (deger) {
        'gerceklesti' => AkisTuru.gerceklesti,
        'beklenen' => AkisTuru.beklenen,
        _ => throw YayinBicimHatasi('bilinmeyen akış türü: $deger'),
      };
}

/// Gerçekleşen piyasa değişimi (`ozet.json` → `zam_akisi`, en yeni önce).
class PiyasaOlayi {
  const PiyasaOlayi({
    required this.yakit,
    required this.yon,
    required this.fark,
    required this.zaman,
    required this.markalar,
    required this.teyitli,
    required this.supheli,
    this.supheliNeden,
  });

  factory PiyasaOlayi.fromJson(Map<String, Object?> j) => PiyasaOlayi(
        yakit: _metin(j, 'yakit'),
        yon: Yon.oku(j['yon']),
        fark: _sayi(j, 'fark'),
        zaman: _tarih(j, 'zaman'),
        markalar: _nesne(j, 'markalar')
            .map((marka, fark) => MapEntry(marka, _sayiDegeri(fark, marka))),
        teyitli: _mantik(j, 'teyitli'),
        supheli: _mantik(j, 'supheli'),
        supheliNeden: _metinYaDaBos(j, 'supheli_neden'),
      );

  final String yakit;
  final Yon yon;

  /// TL, işaretli (zamda artı).
  final double fark;
  final DateTime zaman;

  /// Değişimi uygulayan marka → işaretli fark (TL).
  final Map<String, double> markalar;

  /// İki ya da daha çok marka aynı yönde uyguladı.
  final bool teyitli;

  /// Bir veri hatasının düzeltmesi olabilir: kullanıcıya gösterilmez.
  final bool supheli;
  final String? supheliNeden;
}

/// Haberden beklenen değişim (`ozet.json` → `beklentiler`).
class Beklenti {
  const Beklenti({
    required this.yakit,
    required this.yon,
    required this.kaynakSayisi,
    required this.karsiKaynakSayisi,
    required this.bildirimeUygun,
    required this.ilkHaber,
    required this.sonHaber,
    required this.durum,
    this.tutar,
    this.gerceklesenFark,
    this.gerceklesme,
  });

  factory Beklenti.fromJson(Map<String, Object?> j) => Beklenti(
        yakit: _metin(j, 'yakit'),
        yon: Yon.oku(j['yon']),
        tutar: _sayiYaDaBos(j, 'tutar'),
        kaynakSayisi: _tamsayi(j, 'kaynak_sayisi'),
        karsiKaynakSayisi: _tamsayi(j, 'karsi_kaynak_sayisi'),
        bildirimeUygun: _mantik(j, 'bildirime_uygun'),
        ilkHaber: _tarih(j, 'ilk_haber'),
        sonHaber: _tarih(j, 'son_haber'),
        durum: BeklentiDurumu.oku(j['durum']),
        gerceklesenFark: _sayiYaDaBos(j, 'gerceklesen_fark'),
        gerceklesme: _tarihYaDaBos(j, 'gerceklesme'),
      );

  final String yakit;
  final Yon yon;

  /// Haberdeki tutar (TL); haber tutar vermediyse boş.
  final double? tutar;
  final int kaynakSayisi;
  final int karsiKaynakSayisi;
  final bool bildirimeUygun;
  final DateTime ilkHaber;
  final DateTime sonHaber;
  final BeklentiDurumu durum;

  /// Gerçekleştiyse zam akışındaki olayın farkı ve anı (`zaman` ile aynı).
  final double? gerceklesenFark;
  final DateTime? gerceklesme;
}

/// `ozet.json`: akışlar ve il listesi.
class YayinOzeti {
  const YayinOzeti({
    required this.olusturma,
    required this.zamAkisi,
    required this.beklentiler,
    required this.iller,
  });

  factory YayinOzeti.fromJson(Map<String, Object?> j) {
    _surumuDenetle(j);
    return YayinOzeti(
      olusturma: _tarih(j, 'olusturma'),
      zamAkisi: _liste(j, 'zam_akisi').map(PiyasaOlayi.fromJson).toList(),
      beklentiler: _liste(j, 'beklentiler').map(Beklenti.fromJson).toList(),
      iller: _nesne(j, 'iller').map(
          (il, bilgi) => MapEntry(il, _metin(_nesneDegeri(bilgi, il), 'ad'))),
    );
  }

  final DateTime olusturma;

  /// Bütün olaylar, şüpheliler dahil; kullanıcıya [gosterilecekOlaylar].
  final List<PiyasaOlayi> zamAkisi;
  final List<Beklenti> beklentiler;

  /// İl kimliği (`ISTANBUL`) → Türkçe yazılışı (`İstanbul`).
  final Map<String, String> iller;

  /// Şüpheli olmayan olaylar (şüpheli olan bir veri hatasının düzeltmesi
  /// olabilir; üretici bildirim de göndermez).
  Iterable<PiyasaOlayi> get gosterilecekOlaylar =>
      zamAkisi.where((o) => !o.supheli);
}

/// Bir markanın ildeki son değişimi.
class SonDegisim {
  const SonDegisim({required this.fark, required this.tarih});

  factory SonDegisim.fromJson(Map<String, Object?> j) =>
      SonDegisim(fark: _sayi(j, 'fark'), tarih: _tarih(j, 'tarih'));

  /// TL, işaretli.
  final double fark;
  final DateTime tarih;
}

/// İlde bir marka × yakıt fiyatı (`il/<il>.json` → `yakitlar`).
class MarkaFiyati {
  const MarkaFiyati({
    required this.marka,
    required this.fiyat,
    required this.istasyon,
    required this.taze,
    this.sonDogrulama,
    this.sonDegisim,
    this.enDusuk,
    this.enYuksek,
  });

  factory MarkaFiyati.fromJson(Map<String, Object?> j) => MarkaFiyati(
        marka: _metin(j, 'marka'),
        fiyat: _sayi(j, 'fiyat'),
        istasyon: _tamsayi(j, 'istasyon'),
        taze: switch (j['durum']) {
          'fresh' => true,
          'stale' => false,
          final d => throw YayinBicimHatasi('bilinmeyen fiyat durumu: $d'),
        },
        sonDogrulama: _tarihYaDaBos(j, 'son_dogrulama'),
        sonDegisim: j['son_degisim'] == null
            ? null
            : SonDegisim.fromJson(_nesne(j, 'son_degisim')),
        enDusuk: _sayiYaDaBos(j, 'en_dusuk'),
        enYuksek: _sayiYaDaBos(j, 'en_yuksek'),
      );

  final String marka;

  /// İldeki istasyonların alt medyanı: her zaman gerçek bir istasyonun fiyatı.
  final double fiyat;

  /// Fiyatın dayandığı istasyon sayısı.
  final int istasyon;

  /// Veritabanının "fresh" durumu; değilse "stale" (eski ama gösterilen).
  final bool taze;

  /// Satırların en yeni doğrulama anı. Tazelik bundan hesaplanır, fiyatın
  /// değiştiği andan değil.
  final DateTime? sonDogrulama;
  final SonDegisim? sonDegisim;

  /// İl içinde fark varsa (ör. İstanbul Avrupa ve Anadolu) aralık.
  final double? enDusuk;
  final double? enYuksek;
}

/// `il/<il>.json`: ilin yakıt × marka fiyatları.
class IlFiyatlari {
  const IlFiyatlari({
    required this.olusturma,
    required this.il,
    required this.ad,
    required this.yakitlar,
  });

  factory IlFiyatlari.fromJson(Map<String, Object?> j) {
    _surumuDenetle(j);
    return IlFiyatlari(
      olusturma: _tarih(j, 'olusturma'),
      il: _metin(j, 'il'),
      ad: _metin(j, 'ad'),
      yakitlar: _nesne(j, 'yakitlar').map((yakit, kayitlar) => MapEntry(
            yakit,
            _listeDegeri(kayitlar, yakit).map(MarkaFiyati.fromJson).toList(),
          )),
    );
  }

  final DateTime olusturma;
  final String il;
  final String ad;

  /// Yakıt (`Kursunsuz 95`, `Motorin`, `LPG`) → markalar (alfabetik).
  final Map<String, List<MarkaFiyati>> yakitlar;
}

/// Bildirim akışının kaydı (`bildirimler.json` → `bildirimler`, en yeni önce).
class AkisKaydi {
  const AkisKaydi({
    required this.kimlik,
    required this.tur,
    required this.yakit,
    required this.yon,
    required this.baslik,
    required this.metin,
    required this.olayZamani,
    required this.karar,
    this.tutar,
  });

  factory AkisKaydi.fromJson(Map<String, Object?> j) => AkisKaydi(
        kimlik: _metin(j, 'kimlik'),
        tur: AkisTuru.oku(j['tur']),
        yakit: _metin(j, 'yakit'),
        yon: Yon.oku(j['yon']),
        tutar: _sayiYaDaBos(j, 'tutar'),
        baslik: _metin(j, 'baslik'),
        metin: _metin(j, 'metin'),
        olayZamani: _tarih(j, 'olay_zamani'),
        karar: _tarih(j, 'karar'),
      );

  /// Bildirim verisindeki `kimlik` ile aynı: dokunulan bildirim kaydı bulur.
  final String kimlik;
  final AkisTuru tur;
  final String yakit;
  final Yon yon;
  final double? tutar;
  final String baslik;
  final String metin;

  /// Gerçekleşende olayın anı, beklenende son haberin anı.
  final DateTime olayZamani;

  /// Kararın verildiği an (tespit → bildirim gecikmesi bunun farkı).
  final DateTime karar;
}

/// `bildirimler.json`. Dosya yoksa (henüz yayın yok ya da o koşuda karar
/// verilemedi) akış boştur.
class BildirimAkisi {
  const BildirimAkisi({required this.bildirimler, this.guncelleme});

  static const bos = BildirimAkisi(bildirimler: []);

  factory BildirimAkisi.fromJson(Map<String, Object?> j) {
    _surumuDenetle(j);
    return BildirimAkisi(
      guncelleme: _tarih(j, 'guncelleme'),
      bildirimler: _liste(j, 'bildirimler').map(AkisKaydi.fromJson).toList(),
    );
  }

  final DateTime? guncelleme;
  final List<AkisKaydi> bildirimler;
}

// --- Okuma yardımcıları: alan yoksa ya da türü yanlışsa YayinBicimHatasi. ---

void _surumuDenetle(Map<String, Object?> j) {
  if (j['surum'] != yayinSurumu) {
    throw YayinBicimHatasi('sürüm ${j['surum']}, beklenen $yayinSurumu');
  }
}

T _tur<T>(Object? deger, String alan) {
  if (deger is T) return deger;
  final gelen = deger == null ? 'alan yok' : '${deger.runtimeType} geldi';
  throw YayinBicimHatasi('$alan: $T bekleniyordu, $gelen');
}

String _metin(Map<String, Object?> j, String alan) =>
    _tur<String>(j[alan], alan);

String? _metinYaDaBos(Map<String, Object?> j, String alan) =>
    j[alan] == null ? null : _metin(j, alan);

bool _mantik(Map<String, Object?> j, String alan) => _tur<bool>(j[alan], alan);

int _tamsayi(Map<String, Object?> j, String alan) => _tur<int>(j[alan], alan);

double _sayiDegeri(Object? deger, String alan) =>
    _tur<num>(deger, alan).toDouble();

double _sayi(Map<String, Object?> j, String alan) => _sayiDegeri(j[alan], alan);

double? _sayiYaDaBos(Map<String, Object?> j, String alan) =>
    j[alan] == null ? null : _sayi(j, alan);

DateTime _tarih(Map<String, Object?> j, String alan) {
  final metin = _metin(j, alan);
  final tarih = DateTime.tryParse(metin);
  if (tarih == null || !tarih.isUtc) {
    throw YayinBicimHatasi('$alan: UTC ISO-8601 değil: $metin');
  }
  return tarih;
}

DateTime? _tarihYaDaBos(Map<String, Object?> j, String alan) =>
    j[alan] == null ? null : _tarih(j, alan);

Map<String, Object?> _nesneDegeri(Object? deger, String alan) =>
    _tur<Map<String, Object?>>(deger, alan);

Map<String, Object?> _nesne(Map<String, Object?> j, String alan) =>
    _nesneDegeri(j[alan], alan);

Iterable<Map<String, Object?>> _listeDegeri(Object? deger, String alan) =>
    _tur<List<Object?>>(deger, alan)
        .indexed
        .map((e) => _nesneDegeri(e.$2, '$alan[${e.$1}]'));

Iterable<Map<String, Object?>> _liste(Map<String, Object?> j, String alan) =>
    _listeDegeri(j[alan], alan);
