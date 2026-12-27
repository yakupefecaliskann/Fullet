import '../../data/yayin/yayin_modelleri.dart';
import '../../utils/brand_utils.dart';
import '../../utils/turkce_bicim.dart';

/// Litre ya da tutarı önermekte kullanılan litre fiyatı ve nereden geldiği.
typedef FiyatOnerisi = ({double fiyat, String kaynak, DateTime? dogrulama});

/// [ilFiyatlari]nda [yakit]ın litre fiyatı: [marka] seçildiyse onun, değilse
/// markaların medyanı. Bilinmiyorsa boş; başka markanın fiyatı önerilmez.
///
/// Elde yalnızca son fiyat var; [gun] geçerli olduğu bilinmiyorsa önerilmez.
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
          _oGunGecerli(f, gun, ilFiyatlari.olusturma))
        f,
  ]..sort((a, b) => a.fiyat.compareTo(b.fiyat));
  if (adaylar.isEmpty) return null;
  // Çift sayıda markada alttaki: yayındaki medyan gibi hep gerçek bir fiyat.
  final secilen = adaylar[(adaylar.length - 1) ~/ 2];
  return (
    fiyat: secilen.fiyat,
    kaynak: marka == null && adaylar.length > 1
        ? '${ilFiyatlari.ad} orta fiyatı'
        : '${marka ?? secilen.marka} ${ilFiyatlari.ad} fiyatı',
    dogrulama: secilen.sonDogrulama,
  );
}

/// Fiyat son değişiminden beri aynıdır. Değişim bilinmiyorsa yalnızca yayının
/// gününden beri geçerli sayılır: kaynağı kesilip dönen markada (Shell, Aralık
/// 2026) aradaki zam geçmişe yazılmaz ve değişim boş gelir. Kesintiden önce
/// kayıtlı bir değişim varsa o gelir; bu durum ayırt edilemez.
bool _oGunGecerli(MarkaFiyati f, DateTime gun, DateTime olusturma) =>
    !turkiyeGunu(f.sonDegisim?.tarih ?? olusturma).isAfter(gun);
