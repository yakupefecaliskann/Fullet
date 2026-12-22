import 'dart:convert';

import 'package:shared_preferences/shared_preferences.dart';

import '../../utils/app_log.dart';
import 'dolum.dart';

/// Defter cihaza yazılamadı (ör. telefonda yer yok).
class DefterYazmaHatasi implements Exception {
  const DefterYazmaHatasi(this.neden);
  final Object neden;

  @override
  String toString() => 'DefterYazmaHatasi: $neden';
}

/// Dolumları yalnızca cihazda tutar.
///
/// Fiyat önbelleğinin tersine bu veri başka yerde yok: okunamayan kayıt
/// silinmez, ham metni [okunamayanAnahtari]'na eklenir ve üstüne ancak ondan
/// sonra yazılır.
class DolumDeposu {
  DolumDeposu(this._tercihler);

  static const anahtar = 'defter';
  static const okunamayanAnahtari = 'defter_okunamayan';
  static const gorulenAnahtari = 'defter_okunamayan_gorulen';
  static const surum = 1;

  final SharedPreferences _tercihler;

  /// Okunamayan ama henüz kenara yazılamamış ham metin.
  String? _bekleyen;

  /// Okunabilen dolumlar. Kaydın bir bölümü bozuksa sağlam olanlar döner,
  /// bütünü kenara alınır.
  Future<List<Dolum>> oku() async {
    final metin = _tercihler.getString(anahtar);
    if (metin == null) return [];
    final (dolumlar, eksiksiz: eksiksiz) = _coz(metin);
    // Defter o günden beri yazılmadıysa her açılışta aynı metin okunur.
    if (!eksiksiz && !okunamayanlar.contains(metin)) {
      _bekleyen = metin;
      try {
        await _kenaraAl();
      } on DefterYazmaHatasi catch (hata) {
        // Asıl kayıt yerinde duruyor; yaz() yeniden dener.
        appLog('Okunamayan defter kenara alınamadı: $hata');
      }
    }
    return dolumlar;
  }

  /// Bütün defteri yazar; olmazsa [DefterYazmaHatasi] ve cihazdaki eskisi kalır.
  Future<void> yaz(List<Dolum> dolumlar) async {
    await _kenaraAl();
    final metin = jsonEncode({
      'surum': surum,
      'dolumlar': [for (final d in dolumlar) d.toJson()],
    });
    await _dene(() => _tercihler.setString(anahtar, metin));
  }

  /// Şimdiye kadar okunamayan kayıtların ham metinleri.
  Set<String> get okunamayanlar => {
        ...?_tercihler.getStringList(okunamayanAnahtari),
        if (_bekleyen case final metin?) metin,
      };

  /// Kullanıcının henüz "Tamam" demediği okunamayan kayıt var.
  bool get gorulmemisOkunamayanVar =>
      okunamayanlar.length > (_tercihler.getInt(gorulenAnahtari) ?? 0);

  Future<void> okunamayanlarGoruldu() =>
      _dene(() => _tercihler.setInt(gorulenAnahtari, okunamayanlar.length));

  Future<void> _kenaraAl() async {
    if (_bekleyen == null) return;
    // SharedPreferences yazamadığı değeri de bellekte tutar; orada görünmesi
    // yazıldığı anlamına gelmez, bu yüzden başarana kadar yeniden yazılır.
    await _dene(
        () => _tercihler.setStringList(okunamayanAnahtari, [...okunamayanlar]));
    _bekleyen = null;
  }

  static Future<void> _dene(Future<bool> Function() yaz) async {
    final bool oldu;
    try {
      oldu = await yaz();
    } on Exception catch (hata) {
      throw DefterYazmaHatasi(hata);
    }
    if (!oldu) throw const DefterYazmaHatasi('cihaz kaydetmedi');
  }

  static (List<Dolum>, {bool eksiksiz}) _coz(String metin) {
    final Object? kok;
    try {
      kok = jsonDecode(metin);
    } on FormatException catch (hata) {
      appLog('Defter JSON değil: ${hata.message}');
      return ([], eksiksiz: false);
    }
    if (kok case {'surum': surum, 'dolumlar': final List<Object?> kayitlar}) {
      final dolumlar = <String, Dolum>{};
      for (final kayit in kayitlar) {
        try {
          final dolum = Dolum.fromJson(kayit);
          dolumlar.putIfAbsent(dolum.kimlik, () => dolum);
        } on DolumHatasi catch (hata) {
          appLog('Defterde okunamayan dolum: $hata');
        }
      }
      return (
        dolumlar.values.toList(),
        eksiksiz: dolumlar.length == kayitlar.length,
      );
    }
    appLog('Defter beklenen sürümde değil');
    return ([], eksiksiz: false);
  }
}
