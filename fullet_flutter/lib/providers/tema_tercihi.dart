import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Uygulamanın açık/koyu tercihi: varsayılan telefonun teması. Haritadaki
/// ay/güneş düğmesi elle seçer, düğmeye uzun basmak telefona geri döndürür.
///
/// 1.0.x'te bu seçim yalnızca harita ekranındaydı, uygulamanın teması ise
/// telefonu izliyordu. İkisi ayrışınca rengini haritadan alan eski ekranlarla
/// rengini temadan alan bileşenler karışıyordu: arama kutusu 1,1:1 kontrastla
/// okunmaz oluyordu (F2 ön yüz kapısı). Tercih artık `MaterialApp.themeMode`.
///
/// Anahtar ve değerler 1.0.x ile aynı (true koyu, false açık, yok telefon):
/// kullanıcının önceki seçimi korunur.
class TemaTercihi extends ChangeNotifier {
  TemaTercihi._(this._depo, this._mod);

  static const anahtar = 'mapDarkModeOverride';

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
    return TemaTercihi._(depo, mod);
  }

  Future<void> ayarla(ThemeMode mod) async {
    if (mod == _mod) return;
    _mod = mod;
    notifyListeners();
    switch (mod) {
      case ThemeMode.system:
        await _depo.remove(anahtar);
      case ThemeMode.dark:
        await _depo.setBool(anahtar, true);
      case ThemeMode.light:
        await _depo.setBool(anahtar, false);
    }
  }
}
