import 'dart:async';

import 'package:fullet_flutter/data/defter/dolum.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Testlerin ortak dolumu; [gun] `2026-12-03` biçiminde.
Dolum ornekDolum(
  String kimlik,
  String gun, {
  String yakit = 'Motorin',
  double litre = 40,
  double tutar = 2400,
  int? km,
  String? marka,
}) =>
    Dolum(
      kimlik: kimlik,
      tarih: gunOku(gun)!,
      yakit: yakit,
      litre: litre,
      tutar: tutar,
      km: km,
      marka: marka,
    );

/// Yeri dolabilen, [bekle] doluyken yavaş yazan telefon. Gerçek SharedPreferences gibi yazamadığı değeri de
/// bellekte tutar; [disk] yalnızca gerçekten yazılanlardır.
class DolabilenTercihler implements SharedPreferences {
  DolabilenTercihler([Map<String, Object> ilk = const {}])
      : disk = {...ilk},
        _bellek = {...ilk};

  final Map<String, Object> disk;
  final Map<String, Object> _bellek;
  bool dolu = false;
  Completer<void>? bekle;

  Future<bool> _yaz(String anahtar, Object deger) async {
    _bellek[anahtar] = deger;
    await bekle?.future;
    if (!dolu) disk[anahtar] = deger;
    return !dolu;
  }

  @override
  String? getString(String key) => _bellek[key] as String?;
  @override
  int? getInt(String key) => _bellek[key] as int?;
  @override
  List<String>? getStringList(String key) => _bellek[key] as List<String>?;
  @override
  Future<bool> setString(String key, String value) => _yaz(key, value);
  @override
  Future<bool> setInt(String key, int value) => _yaz(key, value);
  @override
  Future<bool> setStringList(String key, List<String> value) =>
      _yaz(key, value);

  @override
  dynamic noSuchMethod(Invocation cagri) => super.noSuchMethod(cagri);
}
