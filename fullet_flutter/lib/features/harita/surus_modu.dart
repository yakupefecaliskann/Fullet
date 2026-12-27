import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:geolocator/geolocator.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

import '../../utils/app_log.dart';
import '../../utils/distance_calculator.dart';
import 'harita_konumu.dart';

/// Sürüş takibi: açıkken canlı konumu dinler, haritayı kullanıcının üstünde
/// tutar ve yol aldıkça çevredeki istasyonları yeniden çeker. Hassas konum
/// izninin tek gerekçesi bu özellik (Play konum beyanı buna dayanıyor).
///
/// Durumu ([acik], [basliyor], [hata]) değişince dinleyicilere haber verir.
/// Harita ekranına ait işleri (izin, konumun uygulanması, bölge çekme,
/// kamera) ekran geri çağırmalarla verir; denetleyici ekranın durumunu
/// doğrudan okumaz. Ekran kapanırken [dispose] çağrılmalı: konum akışı açık
/// kalırsa GPS çalışmaya devam eder.
class SurusModuDenetleyicisi extends ChangeNotifier {
  SurusModuDenetleyicisi({
    required this.konumIzniniSagla,
    required this.konumDegisti,
    required this.bolgeyiCek,
    required this.haritaDenetleyicisi,
    required this.yakinlastirma,
    Future<Position> Function()? anlikKonum,
    Stream<Position> Function(LocationSettings ayar)? konumAkisi,
    DateTime Function()? saat,
    Future<void> Function(bool acik)? ekraniAcikTut,
  })  : _anlikKonum = anlikKonum ?? _cihazinAnlikKonumu,
        _konumAkisi = konumAkisi ?? _cihazinKonumAkisi,
        _saat = saat ?? DateTime.now,
        _ekraniAcikTut = ekraniAcikTut ?? _telefonunEkraniniAcikTut;

  static const double _cekimYaricapiMetre = 30000;
  static const int _cekimEnFazlaIstasyon = 300;
  static const double _yenilemeMesafesiMetre = 1200;
  static const Duration _yenilemeAraligi = Duration(seconds: 45);

  /// Konum servisini ve iznini denetler, gerekirse izin ister. `false` ise
  /// nedenini ekranın konum durumu söyler.
  final Future<bool> Function() konumIzniniSagla;

  /// Geçerli her yeni konumda çağrılır: ekran konumu ve hesapları günceller.
  final ValueChanged<LatLng> konumDegisti;

  /// Sürüş yarıçapında bölge çeker.
  final Future<void> Function(
    LatLng center, {
    required double maxDistMeters,
    required int maxResults,
  }) bolgeyiCek;

  final GoogleMapController? Function() haritaDenetleyicisi;
  final double Function() yakinlastirma;

  // Testte gerçek GPS ve saat yerine sahteleri verilebilsin diye enjekte
  // ediliyor.
  final Future<Position> Function() _anlikKonum;
  final Stream<Position> Function(LocationSettings ayar) _konumAkisi;
  final DateTime Function() _saat;
  final Future<void> Function(bool acik) _ekraniAcikTut;

  static const _konumSuresi = Duration(seconds: 6);

  /// Takip bundan eski bir konumla başlamaz: 90 km/sa hızla 1,5 km.
  static const _sonKonumYasi = Duration(minutes: 1);

  /// Süre eklentiye de verilir: yoksa vazgeçilen istek GPS'i açık tutar. GPS
  /// süresinde bulunamazsa (otopark, soğuk başlangıç) takip telefonun az önceki
  /// konumuyla başlar, akış düzeltir.
  static Future<Position> _cihazinAnlikKonumu() async {
    try {
      return await Geolocator.getCurrentPosition(
          desiredAccuracy: LocationAccuracy.high, timeLimit: _konumSuresi);
    } on TimeoutException {
      final son = await Geolocator.getLastKnownPosition();
      if (son != null &&
          DateTime.now().difference(son.timestamp) <= _sonKonumYasi) {
        return son;
      }
      rethrow;
    }
  }

  static Stream<Position> _cihazinKonumAkisi(LocationSettings ayar) =>
      Geolocator.getPositionStream(locationSettings: ayar);

  @visibleForTesting
  static const ekranKanali = MethodChannel('fullet/ekran');

  /// MainActivity.kt: takip açıkken telefon ekranı kapatmasın.
  static Future<void> _telefonunEkraniniAcikTut(bool acik) async {
    try {
      await ekranKanali.invokeMethod<void>('acikTut', acik);
    } on Exception catch (hata) {
      appLog('Ekran ayarı değişmedi: $hata');
    }
  }

  StreamSubscription<Position>? _konumAboneligi;
  bool _acik = false;
  bool _arkaPlanda = false;
  bool _haritaGorunur = true;
  bool _basliyor = false;
  String? _hata;
  LatLng? _sonCekimKonumu;
  DateTime? _sonCekimZamani;

  // Ekran kapandıktan sonra dönen bir `await` artık ekrana dokunmamalı;
  // eski koddaki `mounted` denetiminin karşılığı.
  bool _kapandi = false;

  // Takip başlarken (izin ve konum beklenirken) kapatılırsa dönen `await`
  // onu yeniden açmamalı: [durdur] numarayı değiştirir.
  int _deneme = 0;

  bool get acik => _acik;
  bool get basliyor => _basliyor;

  /// Kullanıcıya gösterilecek sürüş hatası; yoksa `null`.
  String? get hata => _hata;

  /// Kullanıcı konumunu başka yoldan istedi ya da konum bulundu: eski hata
  /// onu örtmesin.
  void hatayiSil() {
    if (_hata == null) return;
    _hata = null;
    notifyListeners();
  }

  Future<void> acKapat() async {
    if (_acik) {
      durdur();
      return;
    }
    await baslat();
  }

  Future<void> baslat() async {
    if (_basliyor) return;
    _basliyor = true;
    _hata = null;
    final deneme = ++_deneme;
    bool vazgecildi() => _kapandi || deneme != _deneme;
    notifyListeners();

    try {
      final izinVar = await konumIzniniSagla();
      if (vazgecildi()) return;
      if (!izinVar) {
        _basliyor = false;
        _hata = 'Sürüş takibi için konumun gerekli.';
        notifyListeners();
        return;
      }
      // Pay: eklenti süreyi tutmazsa düğme "başlıyor"da kalmasın.
      final gelen = await _anlikKonum()
          .timeout(_konumSuresi + const Duration(seconds: 3));
      final konum = turkiyeKonumu(gelen);
      if (vazgecildi()) return;
      if (konum == null) {
        _basliyor = false;
        _hata = 'Türkiye içinde bir konum bulunamadı.';
        notifyListeners();
        return;
      }

      _acik = true;
      _basliyor = false;
      _sonCekimKonumu = konum;
      _sonCekimZamani = _saat();
      notifyListeners();
      konumDegisti(konum);
      unawaited(bolgeyiCek(
        konum,
        maxDistMeters: _cekimYaricapiMetre,
        maxResults: _cekimEnFazlaIstasyon,
      ));
      _kamerayiTasi(konum);
      // Konum beklenirken uygulamadan çıkıldıysa [surdur] dinler.
      if (!_arkaPlanda) _konumuDinle();
      if (_haritaGorunur) unawaited(_ekraniAcikTut(true));
    } on Object catch (hata) {
      appLog('Sürüş takibi başlatılamadı: $hata');
      if (vazgecildi()) return;
      _basliyor = false;
      _hata = 'Konumun alınamadı.';
      notifyListeners();
    }
  }

  /// Uygulama arka plana geçti: takip açık kalır ama konum dinlenmez. Android
  /// 10'dan eskisinde konum arka planda da akar, pil harcardı.
  void duraklat() {
    _arkaPlanda = true;
    _konumAboneligi?.cancel();
    _konumAboneligi = null;
  }

  void surdur() {
    _arkaPlanda = false;
    if (_acik && _konumAboneligi == null) _konumuDinle();
  }

  /// Başka sekmedeyken takip sürer ama telefonun ekranı kapanabilir.
  void haritaGorunurlugu(bool gorunur) {
    if (gorunur == _haritaGorunur) return;
    _haritaGorunur = gorunur;
    if (_acik) unawaited(_ekraniAcikTut(gorunur));
  }

  void _konumuDinle() {
    _konumAboneligi?.cancel();
    const ayar = LocationSettings(
      accuracy: LocationAccuracy.high,
      distanceFilter: 100,
    );
    _konumAboneligi = _konumAkisi(ayar).listen(
      _konumGeldi,
      onError: (Object hata) {
        appLog('Sürüş konumu kesildi: $hata');
        if (_kapandi) return;
        _hata = 'Konumun şu an alınamıyor.';
        notifyListeners();
      },
    );
  }

  void _konumGeldi(Position gelen) {
    final konum = turkiyeKonumu(gelen);
    if (konum == null || _kapandi) return;
    _hata = null;
    notifyListeners();
    konumDegisti(konum);
    _kamerayiTasi(konum);
    _bolgeyiGerekirseYenile(konum);
  }

  void _kamerayiTasi(LatLng konum) {
    final simdikiYakinlik = yakinlastirma();
    final yakinlik = simdikiYakinlik < 14 ? 14.0 : simdikiYakinlik;
    haritaDenetleyicisi()?.animateCamera(
      CameraUpdate.newCameraPosition(
        CameraPosition(target: konum, zoom: yakinlik),
      ),
    );
  }

  /// Her konumda değil, en az 1,2 km yol alınıp 45 saniye geçince çeker;
  /// yoksa sürüş sırasında sunucuya her 100 metrede bir gidilirdi.
  void _bolgeyiGerekirseYenile(LatLng konum) {
    final sonKonum = _sonCekimKonumu;
    final sonZaman = _sonCekimZamani;
    final simdi = _saat();
    if (sonKonum != null && sonZaman != null) {
      final yolKm = getDistanceKm(
        sonKonum.latitude,
        sonKonum.longitude,
        konum.latitude,
        konum.longitude,
      );
      final yolMetre = (yolKm ?? 0) * 1000;
      final erken = simdi.difference(sonZaman).abs() < _yenilemeAraligi;
      if (yolMetre < _yenilemeMesafesiMetre || erken) return;
    }

    _sonCekimKonumu = konum;
    _sonCekimZamani = simdi;
    unawaited(bolgeyiCek(
      konum,
      maxDistMeters: _cekimYaricapiMetre,
      maxResults: _cekimEnFazlaIstasyon,
    ));
  }

  void _dinlemeyiBirak() {
    _konumAboneligi?.cancel();
    _konumAboneligi = null;
    if (_acik) unawaited(_ekraniAcikTut(false));
    _acik = false;
  }

  void durdur() {
    _dinlemeyiBirak();
    _deneme++;
    _basliyor = false;
    _hata = null;
    _sonCekimKonumu = null;
    _sonCekimZamani = null;
    notifyListeners();
  }

  @override
  void dispose() {
    _kapandi = true;
    _dinlemeyiBirak();
    super.dispose();
  }
}
