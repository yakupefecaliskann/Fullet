import '../../data/defter/dolum.dart';

/// Eskiden yeniye: önce gün, aynı günde kilometre (km'siz olan önce).
int dolumSirasi(Dolum a, Dolum b) {
  final gun = a.tarih.compareTo(b.tarih);
  return gun != 0 ? gun : (a.km ?? 0).compareTo(b.km ?? 0);
}

/// Bir ayın harcaması ve yakıt yakıt ortalama litre fiyatı.
class AyOzeti {
  AyOzeti._(this.harcama, this.litreFiyatlari);

  factory AyOzeti(Iterable<Dolum> dolumlar, DateTime ay) {
    var harcama = 0.0;
    final toplamlar = <String, ({double tutar, double litre})>{};
    for (final d in dolumlar) {
      if (d.tarih.year != ay.year || d.tarih.month != ay.month) continue;
      harcama += d.tutar;
      final onceki = toplamlar[d.yakit] ?? (tutar: 0.0, litre: 0.0);
      toplamlar[d.yakit] =
          (tutar: onceki.tutar + d.tutar, litre: onceki.litre + d.litre);
    }
    return AyOzeti._(harcama, {
      for (final MapEntry(key: yakit, value: t) in toplamlar.entries)
        yakit: t.tutar / t.litre, // Dolum litresi sıfır olamaz
    });
  }

  /// TL.
  final double harcama;

  /// Yakıt → toplam tutar / toplam litre. Yakıtlar ayrı durur: benzinle
  /// LPG'nin ortak ortalaması kimsenin ödemediği bir fiyat olurdu.
  final Map<String, double> litreFiyatlari;
}

/// Yaklaşık 100 km tüketimi (litre) ve dayandığı dolum sayısı.
typedef Tuketim = ({double litre, int dolum});

/// Daha az dolumdan ya da daha kısa yoldan tüketim çıkarılmaz.
const enAzTuketimDolumu = 3;
const _enAzYol = 100;

/// Eski dolumlar bugünkü tüketimi örtmesin.
const _enCokTuketimDolumu = 10;

/// [yakit]ın son dolumlarından yaklaşık tüketim; hesaplanamıyorsa boş.
///
/// Varsayım: ilk ve son dolumdan sonra depo benzer düzeydedir. Depo her
/// seferinde dolmayabilir; fark birkaç dolumun yoluna yayılıp küçülür. İlk
/// dolumun litresi sayılmaz (ondan önceki yolun yerine konmuştur), aradaki
/// km'siz dolumun litresi sayılır.
Tuketim? yaklasikTuketim(Iterable<Dolum> dolumlar, String yakit) {
  final sirali = [
    for (final d in dolumlar)
      if (d.yakit == yakit) d,
  ]..sort(dolumSirasi);
  final kmliler = [
    for (final (i, d) in sirali.indexed)
      if (d.km case final km?) (yer: i, km: km),
  ];
  if (kmliler.length < enAzTuketimDolumu) return null;

  // Km geriye gittiyse (başka araç, değişen gösterge, yazım hatası) öncesi
  // sonrasıyla karşılaştırılamaz: yalnızca son kesintisiz artış kullanılır.
  final son = kmliler.length - 1;
  var ilk = son;
  while (ilk > 0 &&
      son - ilk + 1 < _enCokTuketimDolumu &&
      kmliler[ilk - 1].km <= kmliler[ilk].km) {
    ilk--;
  }
  final dolum = son - ilk + 1;
  final yol = kmliler[son].km - kmliler[ilk].km;
  if (dolum < enAzTuketimDolumu || yol < _enAzYol) return null;

  var litre = 0.0;
  for (var i = kmliler[ilk].yer + 1; i <= kmliler[son].yer; i++) {
    litre += sirali[i].litre;
  }
  final yuzKm = litre * 100 / yol;
  // Motosikletle yüklü tır arası; dışındaki değer yanlış yazılmış bir km'dir.
  return yuzKm >= 1 && yuzKm <= 100 ? (litre: yuzKm, dolum: dolum) : null;
}

/// Verilen dolumun km'si, aynı yakıttaki komşu dolumların sırasını bozuyor mu?
bool kmSirayiBozuyor(Iterable<Dolum> dolumlar,
    {required String? kimlik,
    required String yakit,
    required DateTime tarih,
    required int km}) {
  return dolumlar.any((d) {
    final digerKm = d.km;
    if (digerKm == null || d.yakit != yakit || d.kimlik == kimlik) return false;
    return d.tarih.isBefore(tarih) && digerKm > km ||
        d.tarih.isAfter(tarih) && digerKm < km;
  });
}
