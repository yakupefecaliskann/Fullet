import 'package:geolocator/geolocator.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart' show LatLng;

import '../../models/station.dart';
import '../../services/supabase_service.dart';
import '../../utils/app_log.dart';
import '../../utils/iller.dart';
import '../harita/harita_konumu.dart';

/// İlin konumdan neden bulunamadığı ve kullanıcıya söylenişi.
enum KonumdanIlSorunu {
  servisKapali('Telefonun konumu kapalı.'),
  izinYok('Konum izni vermedin.'),
  izinKapali('Konum izni kapalı.'),
  konumYok('Konumun bulunamadı.'),
  istasyonYok('Çevrende istasyon bulamadık.'),
  okunamadi('İstasyonlar okunamadı.');

  const KonumdanIlSorunu(this.metin);

  final String metin;
}

/// Bulunan ilin kimliği (`ISTANBUL`) ya da sorun; ikisinden biri boştur.
typedef KonumdanIlSonucu = ({String? il, KonumdanIlSorunu? sorun});

/// Telefonun bulunduğu il. İzin yoksa burada sorulur.
///
/// Yakındaki istasyonun ilidir. Sınırda komşu il çıkabilir: yalnızca öneri
/// olarak kullanılır, kullanıcı görür ve değiştirir.
Future<KonumdanIlSonucu> konumdanIl() async {
  KonumdanIlSonucu olmadi(KonumdanIlSorunu sorun) => (il: null, sorun: sorun);

  final LatLng? yer;
  try {
    switch (await konumIzniEngeli()) {
      case KonumDurumu.serviceOff:
        return olmadi(KonumdanIlSorunu.servisKapali);
      case KonumDurumu.kaliciRed:
        return olmadi(KonumdanIlSorunu.izinKapali);
      case KonumDurumu.denied:
        return olmadi(KonumdanIlSorunu.izinYok);
      default:
    }
    // İl için yeni bir son bilinen konum yeter; varsa GPS beklenmez.
    yer = await sonBilinenYer(null, const Duration(hours: 1)) ??
        (await konumuBul())?.location;
  } on Object catch (hata) {
    appLog('Konum okunamadı: $hata');
    return olmadi(KonumdanIlSorunu.konumYok);
  }
  if (yer == null) return olmadi(KonumdanIlSorunu.konumYok);
  try {
    final istasyonlar = await SupabaseService.fetchStations(
      latitude: yer.latitude,
      longitude: yer.longitude,
      maxResults: 20,
    );
    final il = enYakinIl(istasyonlar, yer.latitude, yer.longitude);
    return il == null
        ? olmadi(KonumdanIlSorunu.istasyonYok)
        : (il: il, sorun: null);
  } on Object catch (hata) {
    appLog('Konumdan il bulunamadı: $hata');
    return olmadi(KonumdanIlSorunu.okunamadi);
  }
}

/// En yakın istasyonun ili; ili [iller]'de olmayan istasyon atlanır.
String? enYakinIl(List<Station> istasyonlar, double enlem, double boylam) {
  String? il;
  var enYakin = double.infinity;
  for (final istasyon in istasyonlar) {
    final (y, x) = (istasyon.latitude, istasyon.longitude);
    if (y == null || x == null || !iller.containsKey(istasyon.city)) continue;
    final uzaklik = Geolocator.distanceBetween(enlem, boylam, y, x);
    if (uzaklik < enYakin) (il, enYakin) = (istasyon.city, uzaklik);
  }
  return il;
}
