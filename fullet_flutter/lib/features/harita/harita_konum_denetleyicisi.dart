import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

import 'harita_konumu.dart';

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

  /// Sürüş takibinden gelen konum; kamerayı sürüş modu taşır.
  void surusKonumuGeldi(LatLng konum) => _guncelle(konum, KonumDurumu.precise);

  /// Konum servisini ve iznini denetler, gerekirse izin ister.
  Future<bool> izniSagla() async {
    final engel = await _izinEngeli();
    if (engel != null) _guncelle(_yer, engel);
    return engel == null;
  }

  /// Kesin konumu beklemeden bilinen yere gider: son bilinen konum, yoksa
  /// seçili il. Konum izni varsa `true`.
  Future<bool> bilinenYereGit() async {
    final mudahale = _mudahale;
    final izinli = await izniSagla();
    if (izinli) {
      if (await _sonBilinen() case final son?) {
        _guncelle(son, KonumDurumu.fallback);
        _kamerayiTasi(son, 12, mudahale);
        return true;
      }
    }
    if (await ilMerkezi() case final merkez?) {
      _guncelle(merkez, _durum);
      _kamerayiTasi(merkez, 11, mudahale);
    }
    return izinli;
  }

  /// Konumu arar ve oraya gider; izin alınmış olmalı.
  Future<void> kesinKonumaGit({double? yakinlik}) async {
    final mudahale = _mudahale;
    final bulunan = await _konumAra();
    if (bulunan == null) {
      if (_durum == KonumDurumu.checking) {
        _guncelle(_yer, KonumDurumu.bulunamadi);
      }
      return;
    }
    _guncelle(bulunan.location, bulunan.state);
    _kamerayiTasi(bulunan.location, yakinlik ?? bulunan.zoom, mudahale);
  }

  /// Bilinen konuma hemen gider, sonra tazesini arar: sekme açık kaldıkça
  /// eldeki konum saatler öncesinden olabilir. Konum bilinmiyorsa izni yeniden
  /// ister.
  Future<void> konumumaGit() async {
    if (_durum.biliniyor) {
      _kamerayiTasi(_yer, 14, _mudahale);
      return kesinKonumaGit(yakinlik: 14);
    }
    _guncelle(_yer, KonumDurumu.checking);
    if (await bilinenYereGit()) await kesinKonumaGit();
  }

  void _guncelle(LatLng yer, KonumDurumu durum) {
    if (_kapandi) return;
    _yer = yer;
    _durum = durum;
    notifyListeners();
  }

  /// [mudahale] istendiği andaki sayıdır; o zamandan beri arttıysa taşımaz.
  void _kamerayiTasi(LatLng hedef, double yakinlik, int mudahale) {
    if (_kapandi || mudahale != _mudahale) return;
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
