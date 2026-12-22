import 'package:geolocator/geolocator.dart';

import '../../models/station.dart';
import '../../services/supabase_service.dart';
import '../../utils/app_log.dart';
import '../../utils/iller.dart';
import '../harita/harita_konumu.dart';

/// Telefonun bulunduğu ilin kimliği (`ISTANBUL`); izin verilmezse, konum
/// bulunamazsa ya da ağ yoksa boş. İzin daha önce sorulmadıysa burada sorulur.
///
/// Yakındaki istasyonun ilidir. Sınırda komşu il çıkabilir: yalnızca öneri
/// olarak kullanılır, kullanıcı görür ve değiştirir.
Future<String?> konumdanIl() async {
  try {
    if (await konumIzniEngeli() != null) return null;
    // İl için kaba konum yeter; son bilinen konum varsa GPS beklenmez.
    final konum = await Geolocator.getLastKnownPosition() ??
        await Geolocator.getCurrentPosition(
                desiredAccuracy: LocationAccuracy.low)
            .timeout(const Duration(seconds: 8));
    final yer = turkiyeKonumu(konum);
    if (yer == null) return null;
    final istasyonlar = await SupabaseService.fetchStations(
      latitude: yer.latitude,
      longitude: yer.longitude,
      maxResults: 20,
    );
    return enYakinIl(istasyonlar, yer.latitude, yer.longitude);
  } on Object catch (hata) {
    appLog('Konumdan il bulunamadı: $hata');
    return null;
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
