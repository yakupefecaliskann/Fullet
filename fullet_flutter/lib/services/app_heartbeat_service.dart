import 'dart:async';
import 'dart:math';

import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../utils/app_log.dart';
import '../utils/app_version.dart';
import 'supabase_istemcisi.dart';

/// Kullanım sayacı: uygulama ekrandayken açılışta, öne gelince ve 15 dakikada
/// bir. Arka planda durur, yoksa uygulamayı açmayan telefon etkin sayılırdı.
class AppHeartbeatService {
  static const _installIdKey = 'fullet_install_id';
  static const _heartbeatInterval = Duration(minutes: 15);
  static Timer? _timer;
  static AppLifecycleListener? _yasam;
  static bool _isSending = false;

  static void start() {
    _yasam ??=
        AppLifecycleListener(onShow: _baslat, onHide: () => _timer?.cancel());
    // Açılıştan hemen sonra arka plana alınmış olabilir.
    if (WidgetsBinding.instance.lifecycleState != AppLifecycleState.hidden &&
        WidgetsBinding.instance.lifecycleState != AppLifecycleState.paused) {
      _baslat();
    }
  }

  static void _baslat() {
    unawaited(sendHeartbeat());
    _timer?.cancel();
    _timer =
        Timer.periodic(_heartbeatInterval, (_) => unawaited(sendHeartbeat()));
  }

  static Future<void> sendHeartbeat() async {
    if (_isSending) return;
    _isSending = true;
    try {
      final istemci = await SupabaseIstemcisi.al();
      await istemci.rpc('record_app_heartbeat', params: {
        'p_install_id': await installId(),
        'p_app_version': AppVersion.current,
        'p_platform': defaultTargetPlatform.name,
      }).timeout(const Duration(seconds: 10));
    } catch (error) {
      appLog('App heartbeat skipped: $error');
    } finally {
      _isSending = false;
    }
  }

  /// Bu kurulumun anonim kimliği. Ayarlar'da görünür: kullanıcı kayıtlarının
  /// silinmesini isterken bunu yazar.
  static Future<String> installId() async {
    final prefs = await SharedPreferences.getInstance();
    final existing = prefs.getString(_installIdKey);
    if (existing != null && existing.isNotEmpty) {
      return existing;
    }
    final generated = _uuidV4();
    await prefs.setString(_installIdKey, generated);
    return generated;
  }

  static String _uuidV4() {
    final random = Random.secure();
    final bytes = List<int>.generate(16, (_) => random.nextInt(256));
    bytes[6] = (bytes[6] & 0x0f) | 0x40;
    bytes[8] = (bytes[8] & 0x3f) | 0x80;
    final hex =
        bytes.map((byte) => byte.toRadixString(16).padLeft(2, '0')).join();
    return [
      hex.substring(0, 8),
      hex.substring(8, 12),
      hex.substring(12, 16),
      hex.substring(16, 20),
      hex.substring(20),
    ].join('-');
  }
}
