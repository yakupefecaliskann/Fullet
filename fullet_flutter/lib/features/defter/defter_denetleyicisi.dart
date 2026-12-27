import 'dart:async';

import 'package:flutter/foundation.dart';

import '../../data/defter/dolum.dart';
import '../../data/defter/dolum_deposu.dart';
import '../../utils/app_log.dart';
import 'defter_ozeti.dart';

/// Defterdeki dolumlar (yeniden eskiye) ve değişiklikleri.
///
/// Her değişiklik önce cihaza yazılır, sonra ekrana yansır: yazılamadıysa
/// `false` döner ve liste değişmez, kullanıcı kaydedilmemiş bir dolumu
/// kaydedilmiş sanmaz.
class DefterDenetleyicisi extends ChangeNotifier {
  DefterDenetleyicisi({required DolumDeposu depo}) : _depo = depo {
    _sira = _oku();
  }

  final DolumDeposu _depo;
  List<Dolum> _dolumlar = const [];
  bool _okundu = false;
  bool _kapandi = false;

  /// Süren son iş. Değişiklikler sırayla uygulanır; aynı anda gelen iki
  /// değişiklik birbirini ezmez.
  late Future<void> _sira;

  /// Cihazdaki kayıt okundu; önce liste boş görünür ama boş sayılmaz.
  bool get okundu => _okundu;

  List<Dolum> get dolumlar => _dolumlar;

  /// Kaydın okunamayan bir bölümü kenara alındı, kullanıcı daha görmedi.
  bool get okunamayanVar => _okundu && _depo.gorulmemisOkunamayanVar;

  /// Okunamayan kayıtların ham hâli; kullanıcı dosyaya kaydedebilir.
  String get okunamayanMetni => _depo.okunamayanlar.join('\n');

  Future<bool> ekle(Dolum dolum) =>
      _degistir((dolumlar) => [dolum, ...dolumlar]);

  /// Aynı kimlikli dolumun yerine [dolum]u koyar.
  Future<bool> duzenle(Dolum dolum) => _degistir((dolumlar) =>
      [for (final d in dolumlar) d.kimlik == dolum.kimlik ? dolum : d]);

  /// Geri almak için silinen dolum yeniden [ekle]nir.
  Future<bool> sil(Dolum dolum) => _degistir((dolumlar) => [
        for (final d in dolumlar)
          if (d.kimlik != dolum.kimlik) d,
      ]);

  /// Yedekteki dolumları ekler, eklenen sayısını döner; yazılamadıysa boş.
  /// Defterde zaten olan (aynı kimlik) değişmez: yedekten sonra düzenlenmiş
  /// olabilir.
  Future<int?> geriYukle(List<Dolum> yedek) async {
    final yeniler = <String, Dolum>{};
    final oldu = await _degistir((dolumlar) {
      final olanlar = {for (final d in dolumlar) d.kimlik};
      for (final d in yedek) {
        if (!olanlar.contains(d.kimlik)) yeniler[d.kimlik] = d;
      }
      return [...yeniler.values, ...dolumlar];
    });
    return oldu ? yeniler.length : null;
  }

  Future<void> okunamayanlarGoruldu() async {
    try {
      await _depo.okunamayanlarGoruldu();
    } on DefterYazmaHatasi catch (hata) {
      // Uyarı yeniden çıkar; kayıp yok.
      appLog('$hata');
    }
    _bildir();
  }

  Future<void> _oku() async {
    _dolumlar = _sirala(await _depo.oku());
    _okundu = true;
    _bildir();
  }

  Future<bool> _degistir(List<Dolum> Function(List<Dolum>) islem) {
    final sonuc = _sira.then((_) async {
      final yeni = _sirala(islem(_dolumlar));
      try {
        await _depo.yaz(yeni);
      } on DefterYazmaHatasi catch (hata) {
        appLog('Defter kaydedilemedi: $hata');
        return false;
      }
      _dolumlar = yeni;
      _bildir();
      return true;
    });
    _sira = sonuc;
    return sonuc;
  }

  /// mergeSort kararlıdır: aynı gün km'siz dolumlarda son eklenen üstte kalır.
  static List<Dolum> _sirala(List<Dolum> dolumlar) {
    final sirali = [...dolumlar];
    mergeSort(sirali, compare: (a, b) => dolumSirasi(b, a));
    return List.unmodifiable(sirali);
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
