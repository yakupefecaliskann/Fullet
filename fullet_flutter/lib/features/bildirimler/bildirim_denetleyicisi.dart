import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../utils/app_log.dart';
import '../acilis/ilk_acilis.dart';
import '../fiyatlar/fiyatlar_denetleyicisi.dart';
import 'bildirim_konulari.dart';
import 'konu_aboneligi.dart';

/// Zam bildirimlerinin tercihleri ve onlara uyan konu abonelikleri.
///
/// İl, Fiyatlar'da seçili ildir. İzin yoksa hiçbir konuya abone olunmaz.
/// Abonelik ağ ister: düşerse [esitlenemedi] olur, sonraki [yenile] yeniden
/// dener.
class BildirimDenetleyicisi extends ChangeNotifier {
  BildirimDenetleyicisi({
    required SharedPreferences tercihler,
    required FiyatlarDenetleyicisi fiyatlar,
    required KonuAboneligi abonelik,
    required Future<bool> Function() izinVarMi,
    required Future<bool> Function() izinSor,
  })  : _tercihler = tercihler,
        _fiyatlar = fiyatlar,
        _abonelik = abonelik,
        _izinVarMi = izinVarMi,
        _izinSor = izinSor {
    _il = fiyatlar.il;
    fiyatlar.addListener(_ilDegistiMi);
  }

  static const _gerceklesenAnahtari = 'bildirimGerceklesen';
  static const _beklenenAnahtari = 'bildirimBeklenen';
  static const _yakitlarAnahtari = 'bildirimYakitlari';
  static const _davetAnahtari = 'bildirimDavetiKapandi';

  /// Abone olunmuş olabilecek konular: istekten önce yazılır. Yanıtı gelmeyen
  /// istek sonradan tamamlanabilir; bırakılacaklar bu listeden bulunur.
  static const _olasiAnahtari = 'bildirimKonulariOlasi';

  /// [_belirtecAnahtari] kurulumunun aboneliği onaylanan konuları.
  static const _kesinAnahtari = 'bildirimKonulari';
  static const _belirtecAnahtari = 'bildirimBelirteci';

  final SharedPreferences _tercihler;
  final FiyatlarDenetleyicisi _fiyatlar;
  final KonuAboneligi _abonelik;
  final Future<bool> Function() _izinVarMi;
  final Future<bool> Function() _izinSor;

  String? _il;
  bool? _izinli;
  bool _esitlenemedi = false;
  Future<void>? _suren;
  bool _yeniden = false;
  bool _kapandi = false;

  /// Telefonun bildirim izni; henüz sorulmadıysa boş.
  bool? get izinli => _izinli;

  /// Son denemede abonelikler tercihlere uydurulamadı (ağ yok).
  bool get esitlenemedi => _esitlenemedi;

  /// Zam ya da indirim uygulanınca bildir.
  bool get gerceklesen => _tercihler.getBool(_gerceklesenAnahtari) ?? true;

  /// Zam ya da indirim haberi çıkınca bildir.
  bool get beklenen => _tercihler.getBool(_beklenenAnahtari) ?? true;

  /// Bildirim istenen yakıtlar; seçim yapılmadıysa kullanıcının yakıtı.
  Set<String> get yakitlar =>
      _tercihler.getStringList(_yakitlarAnahtari)?.toSet() ??
      {_tercihler.getString('defaultFuel') ?? 'Kursunsuz 95'};

  /// Fiyatlar'daki "bildirimleri aç" kartı gösterilsin mi.
  bool get davetGoster =>
      _izinli == false && !(_tercihler.getBool(_davetAnahtari) ?? false);

  Set<String> get _istenenKonular => {
        // Android 12 ve öncesinde izin baştan verilidir; kullanıcı ilk
        // açılışta seçimini yapmadan abone olunmaz.
        if ((_izinli ?? false) &&
            (_tercihler.getBool(ilkAcilisAnahtari) ?? false))
          for (final yakit in yakitlar) ...[
            if (gerceklesen)
              if (_il case final il?) ilKonusu(il, yakit),
            if (beklenen) beklentiKonusu(yakit),
          ],
      };

  /// Uygulama açılınca ve öne gelince: izin telefon ayarlarından değişmiş
  /// olabilir, yarım kalan abonelik tamamlanır.
  Future<void> yenile() async {
    _izinli = await _izinVarMi();
    _bildir();
    await _esitle();
  }

  /// Android'in izin penceresini açar. Kullanıcı daha önce iki kez
  /// reddettiyse pencere çıkmaz ve sonuç `false`'tur.
  Future<bool> izinIste() async {
    final verildi = await _izinSor();
    _izinli = await _izinVarMi();
    _bildir();
    // Abonelik ağ bekler; izni isteyen ekran beklemesin.
    unawaited(_esitle());
    return verildi;
  }

  Future<void> gerceklesenSec(bool acik) =>
      _kaydet(() => _tercihler.setBool(_gerceklesenAnahtari, acik));

  Future<void> beklenenSec(bool acik) =>
      _kaydet(() => _tercihler.setBool(_beklenenAnahtari, acik));

  Future<void> yakitlariSec(Set<String> yakitlar) => _kaydet(
      () => _tercihler.setStringList(_yakitlarAnahtari, yakitlar.toList()));

  Future<void> davetiKapat() async {
    await _tercihler.setBool(_davetAnahtari, true);
    _bildir();
  }

  Future<void> _kaydet(Future<bool> Function() yaz) async {
    await yaz();
    _bildir();
    await _esitle();
  }

  void _ilDegistiMi() {
    if (_fiyatlar.il == _il) return;
    _il = _fiyatlar.il;
    unawaited(_esitle());
  }

  /// Aynı anda tek eşitleme koşar; koşarken gelen değişiklik için bir tur
  /// daha atılır.
  Future<void> _esitle() {
    _yeniden = true;
    return _suren ??= _turlar().whenComplete(() => _suren = null);
  }

  Future<void> _turlar() async {
    while (_yeniden) {
      _yeniden = false;
      try {
        await _birTur();
        _esitlenemedi = false;
      } on Object catch (hata) {
        appLog('Bildirim aboneliği eşitlenemedi: $hata');
        _esitlenemedi = true;
      }
      _bildir();
    }
  }

  Future<void> _birTur() async {
    final istenen = _istenenKonular;
    final olasi = _oku(_olasiAnahtari);
    // İzin hiç verilmediyse Firebase'e hiç gidilmez, belirteç de üretilmez.
    if (istenen.isEmpty && olasi.isEmpty) return;

    final belirtec = await _abonelik.belirtec();
    final kesin = _tercihler.getString(_belirtecAnahtari) == belirtec
        ? _oku(_kesinAnahtari)
        : <String>{};
    await _yaz(_kesinAnahtari, kesin);
    await _tercihler.setString(_belirtecAnahtari, belirtec);

    // Seçim yapmamış kullanıcı Fiyatlar'da başka yakıta bakınca bildirimi
    // değişmesin: ilk abonelikte yakıtı sabitlenir.
    if (!_tercihler.containsKey(_yakitlarAnahtari)) {
      await _tercihler.setStringList(_yakitlarAnahtari, yakitlar.toList());
    }

    for (final konu in olasi.difference(istenen)) {
      await _abonelik.birak(konu);
      await _yaz(_kesinAnahtari, kesin..remove(konu));
      await _yaz(_olasiAnahtari, olasi..remove(konu));
    }
    for (final konu in istenen.difference(kesin)) {
      await _yaz(_olasiAnahtari, olasi..add(konu));
      await _abonelik.abone(konu);
      await _yaz(_kesinAnahtari, kesin..add(konu));
    }
  }

  Set<String> _oku(String anahtar) => {...?_tercihler.getStringList(anahtar)};

  Future<void> _yaz(String anahtar, Set<String> konular) =>
      _tercihler.setStringList(anahtar, konular.toList());

  void _bildir() {
    if (!_kapandi) notifyListeners();
  }

  @override
  void dispose() {
    _kapandi = true;
    _fiyatlar.removeListener(_ilDegistiMi);
    super.dispose();
  }
}
