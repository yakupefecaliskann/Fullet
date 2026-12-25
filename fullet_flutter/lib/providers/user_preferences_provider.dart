import 'dart:async';

import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../services/analytics_service.dart';

class UserPreferencesProvider extends ChangeNotifier {
  /// Kayıt kurulurken okunur: ilk kare kullanıcının yakıtıyla çizilir.
  UserPreferencesProvider(this._tercihler)
      : selectedFuel = supportedFuel(_tercihler.getString(yakitAnahtari)),
        favoriteStationIds =
            (_tercihler.getStringList('favoriteStationIds') ?? const [])
                .toSet(),
        recentStationIds =
            _tercihler.getStringList('recentStationIds') ?? const [];

  final SharedPreferences _tercihler;
  String selectedFuel;
  Set<String> favoriteStationIds;
  List<String> recentStationIds;

  /// Uygulamanın fiyat gösterebildiği yakıtlar. 1.0.5'e kadar 'Elektrik' de
  /// seçilebiliyordu ama hiçbir zaman verisi olmadı; o seçimle kalan kullanıcı
  /// çip kaldırıldıktan sonra da boş haritaya açılırdı.
  static const supportedFuels = {'Kursunsuz 95', 'Motorin', 'LPG'};

  /// Ana ekran widget'ı da okur (FiyatWidget.kt).
  static const yakitAnahtari = 'defaultFuel';

  /// Kayıtlı yakıt artık desteklenmiyorsa ya da yoksa benzin.
  static String supportedFuel(String? stored) =>
      supportedFuels.contains(stored) ? stored! : 'Kursunsuz 95';

  // Anlık güncelleme (chip bar için) — arka planda kaydeder
  void setSelectedFuel(String fuel) {
    if (fuel == selectedFuel) return;
    selectedFuel = fuel;
    unawaited(AnalyticsService.logFuelTypeChanged(fuel));
    notifyListeners();
    unawaited(_tercihler.setString(yakitAnahtari, fuel));
  }

  bool isFavoriteStation(String stationId) {
    return stationId.isNotEmpty && favoriteStationIds.contains(stationId);
  }

  Future<void> toggleFavoriteStation(String stationId) async {
    if (stationId.isEmpty) return;
    final next = {...favoriteStationIds};
    final adding = !next.contains(stationId);
    if (adding) {
      next.add(stationId);
    } else {
      next.remove(stationId);
    }
    favoriteStationIds = next;
    await _tercihler.setStringList(
        'favoriteStationIds', favoriteStationIds.toList());
    notifyListeners();
  }

  Future<void> rememberStation(String stationId) async {
    if (stationId.isEmpty) return;
    final next = [
      stationId,
      ...recentStationIds.where((id) => id != stationId),
    ].take(12).toList(growable: false);
    recentStationIds = next;
    await _tercihler.setStringList('recentStationIds', recentStationIds);
    notifyListeners();
  }
}
