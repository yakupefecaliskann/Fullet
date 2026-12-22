import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

import 'harita_konumu.dart';

/// Bir konum araması başladığında sayaçların değeri; sonuç gelince o zamandan
/// beri ne olduğu buradan anlaşılır.
typedef _Baslangic = ({int mudahale, int surusKonumu});

/// Haritanın kullanıcının konumuna gitmesi: önce bilinen yere, sonra kesin
/// konuma. Arama sürerken kullanıcı haritayı kendisi yönetmeye başlarsa kamera
/// geri çekilmez.
///
/// [yer] ya da [durum] değişince dinleyicilere haber verir.
class HaritaKonumDenetleyicisi extends ChangeNotifier {
  HaritaKonumDenetleyicisi({
    required this.ilMerkezi,
    Future<KonumDurumu?> Function()? izinEngeli,
    Future<LatLng?> Function()? sonBilinen,
    Future<BulunanKonum?> Function()? konumAra,
  })  : _izinEngeli = izinEngeli ?? konumIzniEngeli,
        _sonBilinen = sonBilinen ?? sonBilinenYer,
        _konumAra = konumAra ?? konumuBul;

  /// Seçili ilin ortası; il seçilmediyse ya da bulunamazsa `null`.
  final Future<LatLng?> Function() ilMerkezi;

  // Testte gerçek GPS yerine sahtesi verilebilsin diye enjekte ediliyor.
  final Future<KonumDurumu?> Function() _izinEngeli;
  final Future<LatLng?> Function() _sonBilinen;
  final Future<BulunanKonum?> Function() _konumAra;

  static const _istanbul = LatLng(41.0082, 28.9784);

  LatLng _yer = _istanbul;
  KonumDurumu _durum = KonumDurumu.checking;
  LatLng _kameraMerkezi = _istanbul;
  GoogleMapController? _harita;

  /// Harita hazır olmadan istenen kamera; hazır olunca uygulanır.
  CameraPosition? _bekleyenKamera;

  /// Kullanıcının haritayı kendisinin yönettiği anların sayısı.
  int _mudahale = 0;

  /// Sürüş takibinden gelen konumların sayısı.
  int _surusKonumu = 0;
  bool _kapandi = false;

  /// Kullanıcının konumu; bilinmiyorsa ([KonumDurumu.biliniyor] değilse)
  /// haritanın açıldığı yer: seçili ilin ortası, il de yoksa İstanbul.
  LatLng get yer => _yer;

  KonumDurumu get durum => _durum;

  /// Kameranın durduğu ya da gitmekte olduğu yer.
  LatLng get kameraMerkezi => _kameraMerkezi;

  void haritaHazir(GoogleMapController harita) {
    _harita = harita;
    if (_bekleyenKamera case final kamera?) {
      _bekleyenKamera = null;
      unawaited(harita.moveCamera(CameraUpdate.newCameraPosition(kamera)));
    }
  }

  void kameraKaydi(LatLng merkez) => _kameraMerkezi = merkez;

  /// Kullanıcı haritaya dokundu ya da bir istasyona gitti; süren konum araması
  /// kamerayı artık kımıldatmaz.
  void kullaniciYonetiyor() => _mudahale++;

  /// Sürüş takibinden gelen konum; kamerayı sürüş modu taşır. Süren bir
  /// aramanın sonucu bundan eskidir, işlenmez.
  void surusKonumuGeldi(LatLng konum) {
    _surusKonumu++;
    _guncelle(konum, KonumDurumu.precise);
  }

  /// Konum servisini ve iznini denetler, gerekirse izin ister.
  Future<bool> izniSagla() async {
    final engel = await _izinEngeli();
    if (engel != null) _guncelle(_yer, engel);
    return engel == null;
  }

  /// Önce bilinen yere, konum izni varsa ardından kesin konuma gider.
  /// [bilinenYerde] kesin konum aranmadan önce çağrılır: arama saniyeler
  /// sürebilir, istasyonlar onu beklemesin.
  Future<void> konumaGit({VoidCallback? bilinenYerde}) async {
    final baslangic = _baslangic;
    final izinli = await _bilinenYereGit(baslangic);
    if (_kapandi) return;
    bilinenYerde?.call();
    if (izinli) await _kesinKonumaGit(baslangic);
  }

  /// "Konumuma git": bilinen konuma hemen gider, sonra tazesini arar; sekme
  /// açık kaldıkça eldeki konum saatler öncesinden olabilir. Konum
  /// bilinmiyorsa izni yeniden ister.
  Future<void> konumumaGit() async {
    if (_durum.biliniyor) {
      _kamerayiTasi(_yer, 14);
      return _kesinKonumaGit(_baslangic, yakinlik: 14);
    }
    _guncelle(_yer, KonumDurumu.checking);
    await konumaGit();
  }

  /// Son bilinen konum, yoksa seçili il. Konum izni varsa `true`.
  Future<bool> _bilinenYereGit(_Baslangic baslangic) async {
    final izinli = await izniSagla();
    if (izinli) {
      if (await _sonBilinen() case final son?) {
        _sonucuIsle(son, KonumDurumu.fallback, 12, baslangic);
        return true;
      }
    }
    if (await ilMerkezi() case final merkez?) {
      _sonucuIsle(merkez, _durum, 11, baslangic);
    }
    return izinli;
  }

  Future<void> _kesinKonumaGit(_Baslangic baslangic, {double? yakinlik}) async {
    final bulunan = await _konumAra();
    if (bulunan != null) {
      _sonucuIsle(
          bulunan.location, bulunan.state, yakinlik ?? bulunan.zoom, baslangic);
    } else if (_durum == KonumDurumu.checking) {
      _guncelle(_yer, KonumDurumu.bulunamadi);
    }
  }

  _Baslangic get _baslangic => (mudahale: _mudahale, surusKonumu: _surusKonumu);

  /// Aramanın bulduğu yeri işler ve kamerayı oraya taşır. Arama sürerken
  /// sürüşten konum geldiyse sonuç bayattır; kullanıcı haritayı yönetmeye
  /// başladıysa kamera kımıldamaz.
  void _sonucuIsle(
      LatLng yer, KonumDurumu durum, double yakinlik, _Baslangic baslangic) {
    if (baslangic.surusKonumu != _surusKonumu) return;
    _guncelle(yer, durum);
    if (baslangic.mudahale == _mudahale) _kamerayiTasi(yer, yakinlik);
  }

  void _guncelle(LatLng yer, KonumDurumu durum) {
    if (_kapandi) return;
    _yer = yer;
    _durum = durum;
    notifyListeners();
  }

  void _kamerayiTasi(LatLng hedef, double yakinlik) {
    if (_kapandi) return;
    _kameraMerkezi = hedef;
    final kamera = CameraPosition(target: hedef, zoom: yakinlik);
    final harita = _harita;
    if (harita == null) {
      _bekleyenKamera = kamera;
    } else {
      unawaited(harita.animateCamera(CameraUpdate.newCameraPosition(kamera)));
    }
  }

  @override
  void dispose() {
    _kapandi = true;
    super.dispose();
  }
}
