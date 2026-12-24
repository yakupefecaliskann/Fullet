import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

import '../../utils/app_log.dart';
import 'harita_konumu.dart';

/// Bir konum araması başladığında sayaçların değeri; sonuç gelince o zamandan
/// beri ne olduğu buradan anlaşılır.
typedef _Baslangic = ({int mudahale, int surusKonumu});

/// Haritanın kullanıcının konumuna gitmesi: önce bilinen yere, sonra kesin
/// konuma. Arama sürerken kullanıcı haritayı kendisi yönetmeye başlarsa kamera
/// geri çekilmez.
///
/// [yer], [durum] ya da [araniyor] değişince dinleyicilere haber verir.
class HaritaKonumDenetleyicisi extends ChangeNotifier {
  HaritaKonumDenetleyicisi({
    required this.ilMerkezi,
    Future<KonumDurumu?> Function({bool iste})? izinEngeli,
    Future<bool> Function()? yaklasikMi,
    Future<void> Function()? kesinIste,
    Future<LatLng?> Function()? sonBilinen,
    Future<BulunanKonum?> Function()? konumAra,
  })  : _izinEngeli = izinEngeli ?? konumIzniEngeli,
        _yaklasikMi = yaklasikMi ?? konumYaklasikMi,
        _kesinIste = kesinIste ?? kesinKonumIste,
        _sonBilinen = sonBilinen ?? sonBilinenYer,
        _konumAra = konumAra ?? konumuBul;

  /// Seçili ilin ortası; il seçilmediyse ya da bulunamazsa `null`.
  final Future<LatLng?> Function() ilMerkezi;

  // Testte gerçek GPS yerine sahtesi verilebilsin diye enjekte ediliyor.
  final Future<KonumDurumu?> Function({bool iste}) _izinEngeli;
  final Future<bool> Function() _yaklasikMi;
  final Future<void> Function() _kesinIste;
  final Future<LatLng?> Function() _sonBilinen;
  final Future<BulunanKonum?> Function() _konumAra;

  static const _istanbul = LatLng(41.0082, 28.9784);

  LatLng _yer = _istanbul;
  KonumDurumu _durum = KonumDurumu.checking;
  bool _yaklasik = false;
  LatLng _kameraMerkezi = _istanbul;
  GoogleMapController? _harita;

  /// Harita hazır olmadan istenen kamera; hazır olunca uygulanır.
  CameraPosition? _bekleyenKamera;

  /// Kullanıcının haritayı kendisinin yönettiği anların sayısı.
  int _mudahale = 0;

  /// Sürüş takibinden gelen konumların sayısı.
  int _surusKonumu = 0;

  /// Süren konum aramalarının sayısı.
  int _arama = 0;
  bool _kapandi = false;

  /// Kullanıcının konumu; bilinmiyorsa ([KonumDurumu.biliniyor] değilse)
  /// haritanın açıldığı yer: seçili ilin ortası, il de yoksa İstanbul.
  LatLng get yer => _yer;

  KonumDurumu get durum => _durum;

  /// Konum henüz bilinmiyor ve aranıyor.
  bool get araniyor => _arama > 0 && _durum == KonumDurumu.checking;

  /// Yalnızca yaklaşık konum izni var; [yer] kilometrelerce sapabilir.
  bool get yaklasik => _yaklasik;

  /// Kameranın durduğu ya da gitmekte olduğu yer.
  LatLng get kameraMerkezi => _kameraMerkezi;

  void haritaHazir(GoogleMapController harita) {
    _harita = harita;
    if (_bekleyenKamera case final kamera?) {
      _bekleyenKamera = null;
      unawaited(harita.moveCamera(CameraUpdate.newCameraPosition(kamera)));
    }
  }

  /// Harita ekrandan kaldırıldı; istenen kamera yenisi kurulunca uygulanır.
  void haritaKalkti() => _harita = null;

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

  /// Konum servisini ve iznini denetler, gerekirse izin ister. Engel varsa
  /// [durum] onu gösterir ve sonuç `false`'tur.
  Future<bool> izniSagla() async {
    final KonumDurumu? engel;
    try {
      engel = await _izinEngeli();
    } on Exception catch (hata) {
      // Eklenti hata atsa da harita istasyonlarını getirsin.
      appLog('Konum izni okunamadı: $hata');
      _guncelle(_yer, KonumDurumu.bulunamadi);
      return false;
    }
    if (engel != null) {
      _guncelle(_yer, engel);
      return false;
    }
    // Engel kalktı: konum bulunamasa da "izin yok" yazmayı sürdürmesin.
    if (_durum.engelli) _guncelle(_yer, KonumDurumu.checking);
    _yaklasik = await _yaklasikMi();
    return true;
  }

  /// Sürüş takibi için: yalnızca yaklaşık konum izni varsa kesinini de ister.
  /// Kullanıcı vermezse yaklaşıkla yetinilir ([yaklasik]).
  Future<bool> kesinIzniSagla() async {
    if (!await izniSagla()) return false;
    if (_yaklasik) {
      await _kesinIste();
      _yaklasik = await _yaklasikMi();
    }
    return true;
  }

  /// Uygulama öne gelince: konumun önündeki engel telefon ayarlarından
  /// kalkmış olabilir. İzin penceresi yalnızca kullanıcı konumu az önce
  /// açtıysa çıkar.
  Future<void> engeliYenidenOku() async {
    if (!_durum.engelli) return;
    final KonumDurumu? engel;
    try {
      engel = await _izinEngeli(iste: false);
    } on Exception catch (hata) {
      // Okunamadıysa ekranda yazan engel kalır.
      appLog('Konum izni okunamadı: $hata');
      return;
    }
    if (_kapandi || !_durum.engelli) return;
    final servisAcildi =
        _durum == KonumDurumu.serviceOff && engel != KonumDurumu.serviceOff;
    if (engel == null || servisAcildi) {
      await konumaGit();
    } else if (engel == KonumDurumu.serviceOff) {
      _guncelle(_yer, engel);
    }
  }

  /// Önce bilinen yere, konum izni varsa ardından kesin konuma gider.
  /// [bilinenYerde] kesin konum aranmadan önce çağrılır: arama saniyeler
  /// sürebilir, istasyonlar onu beklemesin.
  Future<void> konumaGit({VoidCallback? bilinenYerde}) async {
    final baslangic = _baslangic;
    _aramaSayisi(1);
    try {
      final izinli = await _bilinenYereGit(baslangic);
      if (_kapandi) return;
      bilinenYerde?.call();
      if (izinli) await _kesinKonumaGit(baslangic);
    } finally {
      _aramaSayisi(-1);
    }
  }

  void _aramaSayisi(int fark) {
    if (_kapandi) return;
    _arama += fark;
    notifyListeners();
  }

  /// "Konumuma git": bilinen konuma hemen gider, sonra tazesini arar; sekme
  /// açık kaldıkça eldeki konum saatler öncesinden olabilir. Konum
  /// bilinmiyorsa izni yeniden ister.
  Future<void> konumumaGit() async {
    if (_durum.biliniyor) {
      final baslangic = _baslangic;
      _kamerayiTasi(_yer, 14);
      // Konum bu arada telefondan kapatılmış olabilir.
      if (await izniSagla()) await _kesinKonumaGit(baslangic, yakinlik: 14);
      return;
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
