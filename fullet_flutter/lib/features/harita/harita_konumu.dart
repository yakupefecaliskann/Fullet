import 'dart:async';

import 'package:flutter/widgets.dart';
import 'package:geolocator/geolocator.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

import '../../utils/app_log.dart';

/// Kullanıcının konumu hakkında bilinen. `fallback` yaklaşık konumdur (düşük
/// doğruluklu ya da son bilinen). Son dört durumda konum yoktur: uzaklık
/// gösterilmez, durum şeridi nedenini söyler.
enum KonumDurumu {
  checking,
  precise,
  fallback,
  bulunamadi,
  serviceOff,
  denied,

  /// Android izin penceresini artık göstermiyor; izin yalnızca telefon
  /// ayarlarından verilir.
  kaliciRed;

  bool get biliniyor => this == precise || this == fallback;

  /// Konum, kullanıcı telefonda bir şeyi açmadan bulunamaz.
  bool get engelli => this == serviceOff || this == denied || this == kaliciRed;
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
/// döner. İzin yoksa burada istenir; [iste] kapalıysa yalnızca bakılır (o
/// zaman kalıcı ret `denied` görünür, Android ikisini ancak isteyince ayırır).
Future<KonumDurumu?> konumIzniEngeli({bool iste = true}) async {
  if (!await Geolocator.isLocationServiceEnabled()) {
    return KonumDurumu.serviceOff;
  }
  var izin = await Geolocator.checkPermission();
  if (izin == LocationPermission.denied && iste) izin = await _izinIste();
  return switch (izin) {
    LocationPermission.denied => KonumDurumu.denied,
    LocationPermission.deniedForever => KonumDurumu.kaliciRed,
    _ => null,
  };
}

/// Kullanıcı Android'e yalnızca yaklaşık konum verdi: bulunan yer
/// kilometrelerce sapabilir.
Future<bool> konumYaklasikMi() async =>
    await Geolocator.getLocationAccuracy() == LocationAccuracyStatus.reduced;

/// Yaklaşık konum izni varken kesin konumu ister; kullanıcı vermeyebilir.
Future<void> kesinKonumIste() => _izinIste();

Future<LocationPermission>? _surenIstek;

/// İzin penceresi bu süreden uzun açık kaldıysa kullanıcı onu görmüştür;
/// kalıcı rette Android pencereyi hiç göstermeden hemen yanıt verir.
const _gorunmeSuresi = Duration(seconds: 1);

/// Uygulama açıldığından beri bir ret geldi.
bool _reddedildi = false;

@visibleForTesting
void izinGecmisiniSil() => _reddedildi = false;

/// Pencere yanıtsız kapanırsa (ör. o sırada widget'a dokunulursa) eklenti hiç
/// yanıt vermez, üst üste iki istekte de ilkini yanıtsız bırakır. Bu yüzden
/// aynı anda tek istek sürer ve uygulama öne dönünce izin yeniden okunur.
Future<LocationPermission> _izinIste() =>
    _surenIstek ??= _sonucuOku().whenComplete(() => _surenIstek = null);

/// İlk pencere seçim yapılmadan (Geri tuşuyla) kapanınca eklenti "kalıcı ret"
/// der, oysa izin yeniden sorulabilir. Bir kez ret sayılır: gerçekten
/// kalıcıysa sonraki istek yine kalıcı ret döner.
Future<LocationPermission> _sonucuOku() async {
  var gorundu = false;
  final sayac = Timer(_gorunmeSuresi, () => gorundu = true);
  try {
    final izin = await _pencereyiAc();
    final red = izin == LocationPermission.denied ||
        izin == LocationPermission.deniedForever;
    final ilkRed = red && !_reddedildi;
    _reddedildi = _reddedildi || red;
    return ilkRed && gorundu ? LocationPermission.denied : izin;
  } finally {
    sayac.cancel();
  }
}

Future<LocationPermission> _pencereyiAc() async {
  final kapandi = Completer<void>();
  final yasam = AppLifecycleListener(onResume: () {
    if (!kapandi.isCompleted) kapandi.complete();
  });
  try {
    return await Future.any([
      Geolocator.requestPermission(),
      kapandi.future
          // Eklentinin yanıtı kalıcı reddi de söyler; ona öncelik.
          .then((_) => Future<void>.delayed(const Duration(seconds: 1)))
          .then((_) => Geolocator.checkPermission()),
    ]);
  } finally {
    yasam.dispose();
  }
}

/// Konumu üç kademede arar; izin alınmış olmalı. Hiçbiri Türkiye içinde bir
/// sonuç vermezse `null`.
///
/// [anlikKonum] ve [sonBilinenKonum] testte sahte GPS vermek için; verilmezse
/// cihazın konumu sorulur.
Future<BulunanKonum?> konumuBul({
  Future<Position> Function(LocationAccuracy dogruluk, Duration sure)?
      anlikKonum,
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
      final bekleme = Duration(seconds: sure);
      final position = await anlik(dogruluk, bekleme).timeout(bekleme);
      final location = turkiyeKonumu(position);
      if (location != null) return BulunanKonum(location, durum, yakinlik);
    } on Object catch (hata) {
      appLog('Konum alınamadı (${dogruluk.name}): $hata');
    }
  }

  // Kademe 3: Son bilinen konum
  final son = await sonBilinenYer(sonBilinenKonum);
  return son == null ? null : BulunanKonum(son, KonumDurumu.fallback, 12);
}

/// Telefonun hatırladığı son konum; konum aramadan hemen döner. Yoksa,
/// Türkiye dışındaysa ya da [enFazlaYas]'tan eskiyse `null`.
Future<LatLng?> sonBilinenYer(
    [Future<Position?> Function()? oku, Duration? enFazlaYas]) async {
  try {
    final son = await (oku ?? Geolocator.getLastKnownPosition)();
    if (son == null) return null;
    if (enFazlaYas != null &&
        DateTime.now().difference(son.timestamp) > enFazlaYas) {
      return null;
    }
    return turkiyeKonumu(son);
  } on Object catch (hata) {
    appLog('Son bilinen konum okunamadı: $hata');
    return null;
  }
}

/// Google'ın konum servisi "konum doğruluğu" kapalıysa açmak için pencere
/// çıkarır. İkinci kademe telefonun kendi servisine sorar: pencere yinelenmez,
/// ona hayır diyenin konumu da bulunabilir. Süre eklentiye de verilir: yoksa
/// vazgeçilen istek konum bulunana kadar GPS'i açık tutar.
Future<Position> _cihazinAnlikKonumu(
        LocationAccuracy dogruluk, Duration sure) =>
    Geolocator.getCurrentPosition(
      timeLimit: sure,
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
