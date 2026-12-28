// Uygulamanın okuduğu durağan yayının (/Fullet/veri/v1/, B8) modelleri.
//
// Sözleşme üreticide: scraper/yayin_verisi.py (dosyalar), zam_tespiti.py
// (piyasa_olayi_json, il_ozeti), zam_beklentisi.py (beklenti_json) ve
// bildirim.py (akış kaydı). Var olan alan kaldırılmaz ya da anlamı değişmez;
// alan eklemek sürüm değiştirmez, bilinmeyen alan yok sayılır. Listedeki bir
// kaydın yön, durum ya da türü bu sürümün bilmediği bir değerse yalnızca o
// kayıt atlanır: yeni bir tür eklenince eski uygulamaların akışı donmaz.
// Uyumsuz bir değişiklik yeni bir klasör (v2) açar.
//
// Üretici ile bu modellerin uyumu ortak örnekle denetlenir:
// test/data/yayin/sozlesme/ (üreten ve karşılaştıran scraper/test_yayin_sozlesmesi.py).

import '../../utils/app_log.dart';

/// Bu modellerin okuduğu yayın sürümü (klasör `v1`).
const yayinSurumu = 1;

/// Yayın dosyası beklenen biçimde değil. Önbellekteki eski veri korunur.
class YayinBicimHatasi implements Exception {
  const YayinBicimHatasi(this.mesaj);
  final String mesaj;

  @override
  String toString() => 'YayinBicimHatasi: $mesaj';
}

/// Kaydın yön, durum ya da türü bu sürümde tanımlı değil; liste okunurken
/// yalnızca o kayıt atlanır.
class BilinmeyenDeger extends YayinBicimHatasi {
  const BilinmeyenDeger(super.mesaj);
}

/// Fiyat değişiminin yönü (`yon`).
enum Yon {
  zam,
  indirim;

  static Yon oku(Object? deger) => switch (deger) {
        'zam' => Yon.zam,
        'indirim' => Yon.indirim,
        _ => throw BilinmeyenDeger('yön: $deger'),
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
        _ => throw BilinmeyenDeger('beklenti durumu: $deger'),
      };
}

/// Akış kaydının türü (bildirim.py).
enum AkisTuru {
  gerceklesti,
  beklenen;

  static AkisTuru oku(Object? deger) => switch (deger) {
        'gerceklesti' => AkisTuru.gerceklesti,
        'beklenen' => AkisTuru.beklenen,
        _ => throw BilinmeyenDeger('akış türü: $deger'),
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
        markalar: _nesne(j, 'markalar').map((marka, fark) =>
            MapEntry(marka, _sayiDegeri(fark, 'markalar.$marka'))),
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
    this.beklenenGun,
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
        beklenenGun: _gunYaDaBos(j, 'beklenen_gun'),
        gerceklesenFark: _sayiYaDaBos(j, 'gerceklesen_fark'),
        gerceklesme: _tarihYaDaBos(j, 'gerceklesme'),
      );

  final String yakit;
  final Yon yon;

  /// Haberdeki tutar (TL, işaretsiz); haber tutar vermediyse boş.
  final double? tutar;

  /// Haberlerin söylediği gün (takvim günü, UTC gece yarısı); belli değilse boş.
  final DateTime? beklenenGun;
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

/// Zam ya da indirimden söz eden haber başlığı (`ozet.json` → `haberler`).
class Haber {
  const Haber({
    required this.baslik,
    required this.kaynak,
    required this.link,
    required this.tarih,
    required this.yakitlar,
    this.yon,
  });

  factory Haber.fromJson(Map<String, Object?> j) => Haber(
        baslik: _metin(j, 'baslik'),
        kaynak: _metin(j, 'kaynak'),
        link: Uri.parse(_metin(j, 'link')),
        tarih: _tarih(j, 'tarih'),
        yon: j['yon'] == null ? null : Yon.oku(j['yon']),
        yakitlar: _tur<List<Object?>>(j['yakitlar'], 'yakitlar')
            .map((y) => _tur<String>(y, 'yakitlar'))
            .toSet(),
      );

  final String baslik;
  final String kaynak;
  final Uri link;
  final DateTime tarih;

  /// Başlık iki yönden birden söz ediyorsa boş.
  final Yon? yon;

  /// Başlıkta adı geçenler; yalnızca "akaryakıt" diyorsa boş.
  final Set<String> yakitlar;
}

/// `ozet.json`: akışlar ve il listesi.
class YayinOzeti {
  const YayinOzeti({
    required this.olusturma,
    required this.zamAkisi,
    required this.beklentiler,
    required this.iller,
    this.haberler = const [],
  });

  factory YayinOzeti.fromJson(Map<String, Object?> j) {
    _surumuDenetle(j);
    return YayinOzeti(
      olusturma: _tarih(j, 'olusturma'),
      zamAkisi: _kayitlar(j, 'zam_akisi', PiyasaOlayi.fromJson),
      beklentiler: _kayitlar(j, 'beklentiler', Beklenti.fromJson),
      // Cihazdaki eski kopyada yoktur.
      haberler: j['haberler'] == null
          ? const []
          : _kayitlar(j, 'haberler', Haber.fromJson),
      iller: _nesne(j, 'iller').map(
          (il, bilgi) => MapEntry(il, _metin(_nesneDegeri(bilgi, il), 'ad'))),
    );
  }

  final DateTime olusturma;

  /// Bütün olaylar, şüpheliler dahil. Ekranlar bunu değil
  /// [gosterilecekOlaylar]'ı kullanır.
  final List<PiyasaOlayi> zamAkisi;
  final List<Beklenti> beklentiler;

  /// Son bir haftanın başlıkları, en yeni önce.
  final List<Haber> haberler;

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
    this.sonDogrulama,
    this.sonDegisim,
    this.enDusuk,
    this.enYuksek,
  });

  factory MarkaFiyati.fromJson(Map<String, Object?> j) => MarkaFiyati(
        marka: _metin(j, 'marka'),
        fiyat: _sayi(j, 'fiyat'),
        istasyon: _tamsayi(j, 'istasyon'),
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

  /// Fiyatı bu özete giren istasyon sayısı. Fiyatlar bölge listesinden
  /// kopyalandığı için bağımsız gözlem sayısı değildir.
  final int istasyon;

  /// Satırların en yeni doğrulama anı; bilinmiyorsa boş. Tazelik bundan
  /// hesaplanır. Yayındaki `durum` (fresh/stale) okunmaz: üretim anını anlatır,
  /// önbellekten saatler sonra gösterildiğinde yanlış olurdu.
  final DateTime? sonDogrulama;

  /// Üreticinin baktığı son 14 günde kayıtlı değişim yoksa boş. Fiyatın o
  /// sürede aynı kaldığını göstermez: kaynağı kesilip dönen markada aradaki
  /// değişim geçmişe yazılmaz.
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
    final yakitlar = _nesne(j, 'yakitlar');
    return IlFiyatlari(
      olusturma: _tarih(j, 'olusturma'),
      il: _metin(j, 'il'),
      ad: _metin(j, 'ad'),
      yakitlar: {
        for (final yakit in yakitlar.keys)
          yakit: _kayitlar(yakitlar, yakit, MarkaFiyati.fromJson),
      },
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
    required this.planlandi,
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
        planlandi: _metin(j, 'gonderim') == 'planlandi' &&
            _tamsayi(j, 'konu_sayisi') > 0,
      );

  /// Bildirim verisindeki `kimlik` ile aynı: dokunulan bildirim kaydı bulur.
  final String kimlik;
  final AkisTuru tur;
  final String yakit;
  final Yon yon;

  /// TL, işaretsiz; yönü [yon] söyler. Bilinmiyorsa boş.
  final double? tutar;
  final String baslik;
  final String metin;

  /// Gerçekleşende olayın anı, beklenende son haberin anı.
  final DateTime olayZamani;

  /// Kararın verildiği an (tespit → bildirim gecikmesi bunun farkı).
  final DateTime karar;

  /// Telefonlara gönderilmek üzere seçildi. Diğerleri yalnızca kayıttır
  /// (ilk kurulum, deneme koşusu, geç kalan, hiçbir ilde karşılığı olmayan).
  final bool planlandi;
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
      bildirimler: _kayitlar(j, 'bildirimler', AkisKaydi.fromJson),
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
  final gelen =
      deger == null ? 'alan boş ya da yok' : '${deger.runtimeType} geldi';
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
    throw YayinBicimHatasi('$alan: saat dilimli ISO-8601 değil: $metin');
  }
  return tarih;
}

DateTime? _tarihYaDaBos(Map<String, Object?> j, String alan) =>
    j[alan] == null ? null : _tarih(j, alan);

/// `2027-01-01` → takvim günü, UTC gece yarısı olarak.
DateTime? _gunYaDaBos(Map<String, Object?> j, String alan) =>
    j[alan] == null ? null : DateTime.tryParse('${_metin(j, alan)}T00:00:00Z');

Map<String, Object?> _nesneDegeri(Object? deger, String alan) =>
    _tur<Map<String, Object?>>(deger, alan);

Map<String, Object?> _nesne(Map<String, Object?> j, String alan) =>
    _nesneDegeri(j[alan], alan);

/// `alan` listesinin kayıtlarını çözer. Bu sürümün bilmediği değeri taşıyan
/// kayıt atlanır; bozuk kayıt sırasıyla birlikte söylenir (`zam_akisi[3]: …`).
List<T> _kayitlar<T>(
    Map<String, Object?> j, String alan, T Function(Map<String, Object?>) coz) {
  final sonuc = <T>[];
  for (final (i, oge) in _tur<List<Object?>>(j[alan], alan).indexed) {
    final kayit = _nesneDegeri(oge, '$alan[$i]');
    try {
      sonuc.add(coz(kayit));
    } on BilinmeyenDeger catch (hata) {
      appLog('Yayın kaydı atlandı: $alan[$i]: ${hata.mesaj}');
    } on YayinBicimHatasi catch (hata) {
      throw YayinBicimHatasi('$alan[$i]: ${hata.mesaj}');
    }
  }
  return sonuc;
}
