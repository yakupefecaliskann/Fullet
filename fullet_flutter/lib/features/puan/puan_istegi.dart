import 'package:in_app_review/in_app_review.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../utils/app_log.dart';
import '../../utils/turkce_bicim.dart';

/// Google Play'in uygulama içi puan penceresini doğru anda ister.
///
/// Yalnızca uygulamayı [gerekenGun] ayrı gün kullanmış kişiye, bir işini
/// bitirdiği anda (dolum kaydetti, zam bildirimini okudu) ve [bekleme]de en çok
/// bir kez. Pencereden önce soru sorulmaz, Ayarlar'a düğme konmaz: Play ikisini
/// de istemiyor. Play kendi kotasıyla pencereyi göstermeyebilir ve bunu
/// bildirmez.
class PuanIstegi {
  PuanIstegi({
    required SharedPreferences tercihler,
    Future<void> Function()? pencereyiAc,
    DateTime Function() saat = DateTime.now,
  })  : _tercihler = tercihler,
        _pencereyiAc = pencereyiAc ?? _playPenceresi,
        _saat = saat;

  static const gerekenGun = 5;
  static const bekleme = Duration(days: 120);

  static const _gunSayisi = 'puanGunSayisi';
  static const _sonGun = 'puanSonGun';
  static const _sonIstek = 'puanSonIstek';

  final SharedPreferences _tercihler;
  final Future<void> Function() _pencereyiAc;
  final DateTime Function() _saat;

  static Future<void> _playPenceresi() async {
    final play = InAppReview.instance;
    if (await play.isAvailable()) await play.requestReview();
  }

  int get _gun => _tercihler.getInt(_gunSayisi) ?? 0;

  /// Uygulama açılınca ve öne gelince; aynı gün bir kez sayılır.
  Future<void> kullanildi() async {
    final bugun = turkiyeGunu(_saat()).toIso8601String();
    if (_gun >= gerekenGun || _tercihler.getString(_sonGun) == bugun) return;
    await _tercihler.setString(_sonGun, bugun);
    await _tercihler.setInt(_gunSayisi, _gun + 1);
  }

  /// Kullanıcı bir işini bitirdi; koşullar uygunsa pencere istenir.
  Future<void> uygunsaIste() async {
    if (_gun < gerekenGun) return;
    final son = DateTime.tryParse(_tercihler.getString(_sonIstek) ?? '');
    final simdi = _saat();
    if (son != null && simdi.difference(son).abs() < bekleme) return;
    // Pencere düşse de aynı kişi her işinde yeniden denenmesin.
    await _tercihler.setString(_sonIstek, simdi.toUtc().toIso8601String());
    try {
      await _pencereyiAc();
    } on Object catch (hata) {
      appLog('Puan penceresi açılamadı: $hata');
    }
  }
}
