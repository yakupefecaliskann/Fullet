import 'package:package_info_plus/package_info_plus.dart';

import 'app_log.dart';

/// Uygulamanın sürümü (ör. `1.1.0`); tek kaynağı `pubspec.yaml`.
///
/// Açılışta bir kez [init] ile okunur; okuyanlar (kullanım sayacı, Ayarlar)
/// bekleyemediği için saklanır. Okunamazsa boş kalır: sayaç yanlış sürüm
/// yazmaktansa hiç yazmasın.
class AppVersion {
  static String? _current;

  static String? get current => _current;

  static Future<void> init() async {
    try {
      final surum = (await PackageInfo.fromPlatform()).version;
      if (surum.isNotEmpty) _current = surum;
    } on Object catch (hata) {
      appLog('Sürüm okunamadı: $hata');
    }
  }
}
