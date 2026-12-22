import 'package:geolocator/geolocator.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

/// Kullanıcının konumu hakkında bilinen. `fallback` yaklaşık konumdur (düşük
/// doğruluklu ya da son bilinen). Son üç durumda konum yoktur: uzaklık
/// gösterilmez, durum şeridi nedenini söyler.
enum KonumDurumu {
  checking,
  precise,
  fallback,
  bulunamadi,
  serviceOff,
  denied;

  bool get biliniyor => this == precise || this == fallback;
}

/// Kademeli aramanın sonucu: kameranın gideceği yer, konumun durumu ve
/// yakınlaştırma (konum ne kadar kabaysa harita o kadar uzaktan bakar).
class BulunanKonum {
  final LatLng location;
  final KonumDurumu state;
  final double zoom;

  const BulunanKonum(this.location, this.state, this.zoom);
}

/// Konum servisi kapalıysa ya da izin verilmediyse engeli, izin varsa `null`
/// döner. İzin daha önce sorulmadıysa burada istenir.
Future<KonumDurumu?> konumIzniEngeli() async {
  final serviceEnabled = await Geolocator.isLocationServiceEnabled();
  if (!serviceEnabled) {
    return KonumDurumu.serviceOff;
  }

  var permission = await Geolocator.checkPermission();
  if (permission == LocationPermission.denied) {
    permission = await Geolocator.requestPermission();
    if (permission == LocationPermission.denied) {
      return KonumDurumu.denied;
    }
  }

  if (permission == LocationPermission.deniedForever) {
    return KonumDurumu.denied;
  }

  return null;
}

/// Konumu üç kademede arar; izin alınmış olmalı. Hiçbiri Türkiye içinde bir
/// sonuç vermezse `null`.
///
/// [anlikKonum] ve [sonBilinenKonum] testte sahte GPS vermek için; verilmezse
/// cihazın konumu sorulur.
Future<BulunanKonum?> konumuBul({
  Future<Position> Function(LocationAccuracy dogruluk)? anlikKonum,
  Future<Position?> Function()? sonBilinenKonum,
}) async {
  final anlik = anlikKonum ?? _cihazinAnlikKonumu;

  // Kademe 1: Medium accuracy — hem GPS hem network kullanır, daha hızlı.
  // Kademe 2: Low accuracy.
  for (final (dogruluk, sure, durum, yakinlik) in const [
    (LocationAccuracy.medium, 5, KonumDurumu.precise, 13.0),
    (LocationAccuracy.low, 4, KonumDurumu.fallback, 12.0),
  ]) {
    try {
      final position = await anlik(dogruluk).timeout(Duration(seconds: sure));
      final location = turkiyeKonumu(position);
      if (location != null) return BulunanKonum(location, durum, yakinlik);
    } catch (_) {}
  }

  // Kademe 3: Son bilinen konum
  final son = await sonBilinenYer(sonBilinenKonum);
  return son == null ? null : BulunanKonum(son, KonumDurumu.fallback, 12);
}

/// Telefonun hatırladığı son konum; konum aramadan hemen döner. Yoksa ya da
/// Türkiye dışındaysa `null`.
Future<LatLng?> sonBilinenYer([Future<Position?> Function()? oku]) async {
  try {
    final son = await (oku ?? Geolocator.getLastKnownPosition)();
    return son == null ? null : turkiyeKonumu(son);
  } catch (_) {
    return null;
  }
}

/// Google'ın konum servisi "konum doğruluğu" kapalıysa açmak için pencere
/// çıkarır. İkinci kademe telefonun kendi servisine sorar: pencere yinelenmez,
/// ona hayır diyenin konumu da bulunabilir.
Future<Position> _cihazinAnlikKonumu(LocationAccuracy dogruluk) =>
    Geolocator.getCurrentPosition(
      desiredAccuracy: dogruluk,
      forceAndroidLocationManager: dogruluk == LocationAccuracy.low,
    );

/// Konum Türkiye sınırları dışındaysa `null`: uygulamanın verisi yalnızca
/// Türkiye'de, yurt dışındaki bir konum boş bir harita açardı.
LatLng? turkiyeKonumu(Position position) {
  // Türkiye sınırları içinde mi kontrol et
  if (position.latitude < 35.5 ||
      position.latitude > 42.5 ||
      position.longitude < 25.5 ||
      position.longitude > 45.0) {
    return null;
  }
  // Doğruluk çok kötüyse (>5km) yine de kabul et — GPS yoksa network yeter
  return LatLng(position.latitude, position.longitude);
}
