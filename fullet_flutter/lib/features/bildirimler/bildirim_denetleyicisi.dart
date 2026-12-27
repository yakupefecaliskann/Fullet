import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../providers/user_preferences_provider.dart';
import '../../services/analytics_service.dart';
import '../../utils/app_log.dart';
import '../fiyatlar/fiyatlar_denetleyicisi.dart';
import 'bildirim_konulari.dart';
import 'konu_aboneligi.dart';

/// Zam bildirimlerinin tercihleri ve onlara uyan konu abonelikleri.
///
/// İl, Fiyatlar'da seçili ildir. Kullanıcı istemeden (izin baştan verili olsa
/// bile) ya da izin yokken hiçbir konuya abone olunmaz.
/// Abonelik ağ ister: düşerse [esitlenemedi] olur, sonraki [yenile] yeniden
/// dener.
class BildirimDenetleyicisi extends ChangeNotifier {
  BildirimDenetleyicisi({
    required SharedPreferences tercihler,
    required FiyatlarDenetleyicisi fiyatlar,
    required KonuAboneligi abonelik,
    required Future<bool> Function() izinVarMi,
    required Future<bool> Function() izinSor,
    required Future<bool> Function() kanalKapaliMi,
  })  : _tercihler = tercihler,
        _fiyatlar = fiyatlar,
        _abonelik = abonelik,
        _izinVarMi = izinVarMi,
        _izinSor = izinSor,
        _kanalKapaliMi = kanalKapaliMi {
    _il = fiyatlar.il;
    fiyatlar.addListener(_ilDegistiMi);
  }

  static const _gerceklesenAnahtari = 'bildirimGerceklesen';
  static const _beklenenAnahtari = 'bildirimBeklenen';
  static const _yakitlarAnahtari = 'bildirimYakitlari';
  static const _davetAnahtari = 'bildirimDavetiKapandi';

  /// Bildirimler bir ara çalışıyordu: izin sonradan giderse (yeni telefona
  /// yedekten dönüş, Android'in uzun süre açılmayan uygulamadan geri alması)
  /// kullanıcıya söylenir.
  static const _calisiyorduAnahtari = 'bildirimCalisiyordu';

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
  final Future<bool> Function() _kanalKapaliMi;

  String? _il;
  bool? _izinli;
  bool _kanalKapali = false;
  bool _esitlenemedi = false;
  Future<void>? _suren;
  Future<bool>? _surenIstek;
  bool _yeniden = false;
  bool _kapandi = false;

  /// Telefonun bildirim izni; henüz sorulmadıysa boş.
  bool? get izinli => _izinli;

  /// İzin açık ama kullanıcı telefonda zam bildirimlerinin kanalını kapattı:
  /// bildirim gelmez.
  bool get kanalKapali => (_izinli ?? false) && _kanalKapali;

  /// Son denemede abonelikler tercihlere uydurulamadı (çoğunlukla ağ yok).
  bool get esitlenemedi => _esitlenemedi;

  /// Zam ya da indirim uygulanınca bildir.
  bool get gerceklesen => _tercihler.getBool(_gerceklesenAnahtari) ?? false;

  /// Zam ya da indirim haberi çıkınca bildir.
  bool get beklenen => _tercihler.getBool(_beklenenAnahtari) ?? false;

  /// Bildirim istenen yakıtlar; seçim yapılmadıysa kullanıcının yakıtı.
  Set<String> get yakitlar =>
      _tercihler.getStringList(_yakitlarAnahtari)?.toSet() ??
      {
        UserPreferencesProvider.supportedFuel(
            _tercihler.getString(UserPreferencesProvider.yakitAnahtari))
      };

  /// Fiyatlar'daki "bildirimleri aç" kartı gösterilsin mi: kullanıcı bildirim
  /// isteyip istemediğini henüz söylemedi (1.0.x'ten güncelleyenler).
  bool get davetGoster => !(_tercihler.getBool(_davetAnahtari) ?? false);

  /// Kullanıcının açtığı bildirimler telefonun izni gittiği için gelmiyor. İzni
  /// kendisi reddeden kullanıcıda `false`: o zaten biliyor.
  bool get izinKayboldu =>
      _izinli == false &&
      (gerceklesen || beklenen) &&
      (_tercihler.getBool(_calisiyorduAnahtari) ?? false);

  Set<String> get _istenenKonular => {
        if (_izinli ?? false)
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
    _kanalKapali = await _kanalKapaliMi();
    if (_istenenKonular.isNotEmpty) {
      await _tercihler.setBool(_calisiyorduAnahtari, true);
    }
    _bildir();
    await _esitle();
  }

  /// Kullanıcı bildirim istedi: iki tür de kapalıysa ikisi de açılır, sonra
  /// Android'in izin penceresi. Daha önce iki kez reddettiyse pencere çıkmaz
  /// ve sonuç `false`'tur.
  /// Pencere açıkken gelen ikinci dokunuş aynı isteği bekler: eklenti üst üste
  /// istekte hata atar.
  Future<bool> bildirimleriAc() =>
      _surenIstek ??= _iste().whenComplete(() => _surenIstek = null);

  Future<bool> _iste() async {
    if (!gerceklesen && !beklenen) {
      await _tercihler.setBool(_gerceklesenAnahtari, true);
      await _tercihler.setBool(_beklenenAnahtari, true);
    }
    await _tercihler.setBool(_davetAnahtari, true);
    final verildi = await _izinSor();
    final izinli = _izinli = await _izinVarMi();
    await _tercihler.setBool(_calisiyorduAnahtari, izinli);
    unawaited(AnalyticsService.logNotificationChoice(
        izinli ? NotificationChoice.granted : NotificationChoice.denied));
    _bildir();
    // Abonelik ağ bekler; izni isteyen ekran beklemesin.
    unawaited(_esitle());
    return verildi;
  }

  Future<void> gerceklesenSec(bool acik) => _turSec(_gerceklesenAnahtari, acik);

  Future<void> beklenenSec(bool acik) => _turSec(_beklenenAnahtari, acik);

  Future<void> yakitlariSec(Set<String> yakitlar) async {
    await _tercihler.setStringList(_yakitlarAnahtari, yakitlar.toList());
    _bildir();
    await _esitle();
  }

  /// Kullanıcı kaybolan iznin uyarısını kapattı; izin geri gelene kadar yinelenmez.
  Future<void> izinUyarisiniKapat() async {
    await _tercihler.setBool(_calisiyorduAnahtari, false);
    _bildir();
  }

  /// Kullanıcı bildirim istemedi.
  Future<void> davetiKapat() async {
    unawaited(
        AnalyticsService.logNotificationChoice(NotificationChoice.declined));
    await _tercihler.setBool(_davetAnahtari, true);
    _bildir();
  }

  Future<void> _turSec(String anahtar, bool acik) async {
    await _tercihler.setBool(anahtar, acik);
    await _tercihler.setBool(_davetAnahtari, true);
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
    // Bildirim hiç istenmediyse Firebase'e hiç gidilmez, belirteç de
    // üretilmez.
    if (istenen.isEmpty && olasi.isEmpty) return;

    // Seçim yapmamış kullanıcı Fiyatlar'da başka yakıta bakınca bildirimi
    // değişmesin: ilk abonelikte yakıtı sabitlenir.
    if (!_tercihler.containsKey(_yakitlarAnahtari)) {
      await _tercihler.setStringList(_yakitlarAnahtari, yakitlar.toList());
    }

    final belirtec = await _abonelik.belirtec();
    final kesin = _tercihler.getString(_belirtecAnahtari) == belirtec
        ? _oku(_kesinAnahtari)
        : <String>{};
    await _yaz(_kesinAnahtari, kesin);
    await _tercihler.setString(_belirtecAnahtari, belirtec);

    for (final konu in olasi.difference(istenen)) {
      // İstekten önce silinir: yanıtı gelmeyen bırakma Firebase'in
      // kuyruğunda kalıp sonra uygulanabilir. Konu yeniden istenirse abonelik
      // yinelenmeli.
      await _yaz(_kesinAnahtari, kesin..remove(konu));
      await _abonelik.birak(konu);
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
