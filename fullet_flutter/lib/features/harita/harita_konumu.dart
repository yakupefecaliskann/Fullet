import 'package:geolocator/geolocator.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

/// Haritanın konumu nereden aldığı. Durum şeridi ve "konumum" katmanı buna
/// göre davranır. `fallback` iki şey olabilir: düşük doğruluklu ya da son
/// bilinen konum, veya hiçbir kademe sonuç vermeyince Türkiye geneli
/// ([konumuBul] kademe 4). İkisinde de şerit çıkmaz ve "konumum" katmanı
/// açık kalır; Türkiye geneline düşüldüğü kullanıcıya söylenmez (1.0.x
/// davranışı). `serviceOff` ve `denied` de Türkiye geneline düşer ama
/// kullanıcıya söylenir.
enum KonumDurumu { checking, precise, fallback, serviceOff, denied }

/// Konum bulunamayınca ya da izin yokken kameranın baktığı Türkiye merkezi.
const LatLng turkiyeMerkezi = LatLng(39.0, 35.0);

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

/// Konumu dört kademede arar; izin alınmış olmalı. Hiçbir kademe sonuç
/// vermezse Türkiye'nin geneline bakılır.
///
/// [anlikKonum] ve [sonBilinenKonum] testte sahte GPS vermek için; verilmezse
/// cihazın konumu sorulur.
Future<BulunanKonum> konumuBul({
  Future<Position> Function(LocationAccuracy dogruluk)? anlikKonum,
  Future<Position?> Function()? sonBilinenKonum,
}) async {
  final anlik = anlikKonum ?? _cihazinAnlikKonumu;
  final sonBilinen = sonBilinenKonum ?? Geolocator.getLastKnownPosition;

  // Kademe 1: Medium accuracy — hem GPS hem network kullanır, daha hızlı
  try {
    final position = await anlik(LocationAccuracy.medium)
        .timeout(const Duration(seconds: 5));
    final location = turkiyeKonumu(position);
    if (location != null) {
      return BulunanKonum(location, KonumDurumu.precise, 13);
    }
  } catch (_) {}

  // Kademe 2: Low accuracy — son bilinen konum dahil
  try {
    final position =
        await anlik(LocationAccuracy.low).timeout(const Duration(seconds: 4));
    final location = turkiyeKonumu(position);
    if (location != null) {
      return BulunanKonum(location, KonumDurumu.fallback, 12);
    }
  } catch (_) {}

  // Kademe 3: Son bilinen konum
  try {
    final lastKnown = await sonBilinen();
    if (lastKnown != null) {
      final location = turkiyeKonumu(lastKnown);
      if (location != null) {
        return BulunanKonum(location, KonumDurumu.fallback, 12);
      }
    }
  } catch (_) {}

  // Kademe 4: Türkiye genel görünümü (pes etme, harita kullanılabilir olsun)
  return const BulunanKonum(turkiyeMerkezi, KonumDurumu.fallback, 6.2);
}

Future<Position> _cihazinAnlikKonumu(LocationAccuracy dogruluk) =>
    Geolocator.getCurrentPosition(desiredAccuracy: dogruluk);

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
