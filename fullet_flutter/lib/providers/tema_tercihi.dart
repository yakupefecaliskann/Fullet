import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../utils/app_log.dart';

/// Uygulamanın açık/koyu tercihi: varsayılan telefonun teması, Ayarlar'dan elle
/// seçilir.
///
/// Anahtar ve değerler 1.0.x ile aynı (true koyu, false açık, yok telefon):
/// kullanıcının önceki seçimi korunur.
class TemaTercihi extends ChangeNotifier {
  TemaTercihi._(this._depo, this._mod);

  static const anahtar = 'mapDarkModeOverride';

  @visibleForTesting
  static const kanal = MethodChannel('fullet/tema');

  final SharedPreferences _depo;
  ThemeMode _mod;

  ThemeMode get mod => _mod;

  /// İlk kare doğru temayla çizilsin diye `runApp`'tan önce yüklenir.
  static Future<TemaTercihi> yukle() async {
    final depo = await SharedPreferences.getInstance();
    final kayitli = depo.get(anahtar);
    final mod = switch (kayitli) {
      true => ThemeMode.dark,
      false => ThemeMode.light,
      _ => ThemeMode.system,
    };
    unawaited(_acilisEkraninaBildir(mod));
    return TemaTercihi._(depo, mod);
  }

  Future<void> ayarla(ThemeMode mod) async {
    if (mod == _mod) return;
    _mod = mod;
    notifyListeners();
    unawaited(_acilisEkraninaBildir(mod));
    switch (mod) {
      case ThemeMode.system:
        await _depo.remove(anahtar);
      case ThemeMode.dark:
        await _depo.setBool(anahtar, true);
      case ThemeMode.light:
        await _depo.setBool(anahtar, false);
    }
  }

  /// Android'in açılış ekranı uygulamadan önce çizilir ve seçimi bilmez: koyu
  /// temada her açılışta beyaz bir ekran parlardı (MainActivity.kt).
  static Future<void> _acilisEkraninaBildir(ThemeMode mod) async {
    try {
      await kanal.invokeMethod<void>('sec', mod.name);
    } on Exception catch (e) {
      appLog('Açılış ekranının teması ayarlanamadı: $e');
    }
  }
}
