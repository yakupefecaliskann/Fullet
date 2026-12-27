import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../data/yayin/yayin_deposu.dart';
import '../../data/yayin/yayin_modelleri.dart';
import '../../utils/app_log.dart';
import '../../utils/iller.dart';

/// Fiyatlar ekranının verisi: seçili il, ilin fiyatları ve zam akışı.
///
/// Önce cihazdaki son kopya gösterilir (soğuk açılışta ağ beklenmez), sonra
/// yayından yenilenir. Yenileme düşerse eldeki veri kalır, [yenilenemedi] ve
/// [akisYenilenemedi] bunu söyler; elde veri yoksa ekran hata durumunu
/// gösterir.
class FiyatlarDenetleyicisi extends ChangeNotifier {
  FiyatlarDenetleyicisi({
    required YayinDeposu depo,
    required SharedPreferences tercihler,
    DateTime Function() saat = DateTime.now,
  })  : _depo = depo,
        _tercihler = tercihler,
        _saat = saat {
    _il = _tercihler.getString(ilAnahtari);
    _ozet = _depo.onbellektekiOzet();
    final il = _il;
    if (il != null) _fiyatlar = _depo.onbellektekiIl(il);
  }

  /// Seçili ilin kimliği (`ISTANBUL`), Türkçe yazılışı değil.
  static const ilAnahtari = 'seciliIl';

  /// Pages CDN'i dosyayı 10 dakika önbellekte tutar; daha sık sormanın
  /// yararı yok.
  static const yenilemeAraligi = Duration(minutes: 10);

  final YayinDeposu _depo;
  final SharedPreferences _tercihler;
  final DateTime Function() _saat;

  String? _il;
  YayinOzeti? _ozet;
  IlFiyatlari? _fiyatlar;
  Future<void>? _suren;
  DateTime? _sonYenileme;
  bool _yenilenemedi = false;
  bool _akisYenilenemedi = false;
  bool _kapandi = false;

  String? get il => _il;
  YayinOzeti? get ozet => _ozet;

  /// Seçili ilin fiyatları; henüz okunmadıysa boş.
  IlFiyatlari? get fiyatlar => _fiyatlar;

  bool get yenileniyor => _suren != null;

  /// Son yenilemede seçili ilin fiyatları okunamadı.
  bool get yenilenemedi => _yenilenemedi;

  /// Son yenilemede zam akışı ([ozet]) okunamadı.
  bool get akisYenilenemedi => _akisYenilenemedi;

  /// Seçili ilin Türkçe yazılışı.
  String? get ilAdi => iller[_il];

  /// Uygulama açılınca ve öne gelince: son yenileme eskiyse yeniler.
  Future<void> gerekirseYenile() async {
    final son = _sonYenileme;
    // `abs`: telefonun saati geri alınırsa yenileme durmasın.
    if (son != null && _saat().difference(son).abs() < yenilemeAraligi) return;
    await yenile();
  }

  /// Özeti ve seçili ili birlikte yeniler. Süren bir yenileme varsa onu bekler.
  Future<void> yenile() => _suren ??= _yenile();

  Future<void> ilSec(String il) async {
    if (il == _il) return;
    _il = il;
    _fiyatlar = _depo.onbellektekiIl(il);
    _bildir();
    await _tercihler.setString(ilAnahtari, il);
    // Eski ilin süren okuması varsa bitsin; sonucu _iliYenile'de elenir.
    await _suren;
    await yenile();
  }

  Future<void> _yenile() async {
    // Dinleyiciler build sırasında çağrılmasın: ilk yenileme initState'ten gelir.
    await Future<void>.value();
    _bildir();
    try {
      final [akis, il] = await Future.wait([_ozetiYenile(), _iliYenile()]);
      _akisYenilenemedi = !akis;
      _yenilenemedi = !il;
      // Düşen okuma bir sonraki denetimde yinelensin.
      _sonYenileme = akis && il ? _saat() : null;
    } finally {
      // Beklenmeyen bir hata sonraki yenilemeleri kilitlemesin.
      _suren = null;
      _bildir();
    }
  }

  Future<bool> _ozetiYenile() => _dene(() async {
        _ozet = await _depo.ozetiGetir();
        // Biri gecikirse öbürü ekranda beklemesin.
        _bildir();
      });

  Future<bool> _iliYenile() async {
    final istenen = _il;
    if (istenen == null) return true;
    return _dene(() async {
      final gelen = await _depo.iliGetir(istenen);
      if (istenen != _il) return;
      _fiyatlar = gelen;
      _bildir();
    });
  }

  Future<bool> _dene(Future<void> Function() oku) async {
    try {
      await oku();
      return true;
    } on YayinOkumaHatasi catch (hata) {
      appLog('Yayın okunamadı: $hata');
    } on YayinBicimHatasi catch (hata) {
      appLog('Yayın biçimi beklenmedik: $hata');
    }
    return false;
  }

  void _bildir() {
    if (!_kapandi) notifyListeners();
  }

  @override
  void dispose() {
    _kapandi = true;
    super.dispose();
  }
}
