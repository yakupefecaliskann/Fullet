import '../../data/yayin/yayin_modelleri.dart';
import '../../utils/brand_utils.dart';
import '../../utils/turkce_bicim.dart';

/// Litre ya da tutarı önermekte kullanılan litre fiyatı ve nereden geldiği.
typedef FiyatOnerisi = ({double fiyat, String kaynak, DateTime? dogrulama});

/// [ilFiyatlari]nda [yakit]ın litre fiyatı: [marka] seçildiyse onun, değilse
/// markaların medyanı. Bilinmiyorsa boş; başka markanın fiyatı önerilmez.
///
/// Elde yalnızca son fiyat var: [gun]den sonra değişmiş bir fiyat o gün geçerli
/// değildi, önerilmez.
FiyatOnerisi? fiyatOnerisi(
  IlFiyatlari? ilFiyatlari, {
  required String yakit,
  required String? marka,
  required DateTime gun,
}) {
  if (ilFiyatlari == null) return null;
  final adaylar = [
    for (final f in ilFiyatlari.yakitlar[yakit] ?? const <MarkaFiyati>[])
      if (f.fiyat > 0 &&
          (marka == null ||
              canonicalBrandKey(f.marka) == canonicalBrandKey(marka)) &&
          !_sonradanDegisti(f, gun))
        f,
  ]..sort((a, b) => a.fiyat.compareTo(b.fiyat));
  if (adaylar.isEmpty) return null;
  // Çift sayıda markada alttaki: yayındaki medyan gibi hep gerçek bir fiyat.
  final secilen = adaylar[(adaylar.length - 1) ~/ 2];
  return (
    fiyat: secilen.fiyat,
    kaynak: marka == null
        ? '${ilFiyatlari.ad} orta fiyatı'
        : '$marka ${ilFiyatlari.ad} fiyatı',
    dogrulama: secilen.sonDogrulama,
  );
}

bool _sonradanDegisti(MarkaFiyati f, DateTime gun) {
  final degisim = f.sonDegisim;
  return degisim != null && turkiyeGunu(degisim.tarih).isAfter(gun);
}
