import 'dart:async';

import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

class UserPreferencesProvider extends ChangeNotifier {
  String selectedFuel = 'Kursunsuz 95';
  Set<String> favoriteStationIds = {};
  List<String> recentStationIds = [];

  /// Uygulamanın fiyat gösterebildiği yakıtlar. 1.0.5'e kadar 'Elektrik' de
  /// seçilebiliyordu ama hiçbir zaman verisi olmadı; o seçimle kalan kullanıcı
  /// çip kaldırıldıktan sonra da boş haritaya açılırdı.
  static const supportedFuels = {'Kursunsuz 95', 'Motorin', 'LPG'};

  /// Kayıtlı yakıt artık desteklenmiyorsa ya da yoksa benzin.
  static String supportedFuel(String? stored) =>
      supportedFuels.contains(stored) ? stored! : 'Kursunsuz 95';

  bool _isLoaded = false;
  bool get isLoaded => _isLoaded;

  final Completer<void> _readyCompleter = Completer<void>();
  Future<void> get ready => _readyCompleter.future;

  UserPreferencesProvider() {
    _loadPreferences();
  }

  Future<void> _loadPreferences() async {
    final prefs = await SharedPreferences.getInstance();
    selectedFuel = supportedFuel(prefs.getString('defaultFuel'));
    favoriteStationIds =
        (prefs.getStringList('favoriteStationIds') ?? const []).toSet();
    recentStationIds = prefs.getStringList('recentStationIds') ?? const [];
    _isLoaded = true;
    if (!_readyCompleter.isCompleted) _readyCompleter.complete();
    notifyListeners();
  }

  // Anlık güncelleme (chip bar için) — arka planda kaydeder
  void setSelectedFuel(String fuel) {
    selectedFuel = fuel;
    notifyListeners();
    SharedPreferences.getInstance()
        .then((p) => p.setString('defaultFuel', fuel));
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
    final prefs = await SharedPreferences.getInstance();
    await prefs.setStringList(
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
    final prefs = await SharedPreferences.getInstance();
    await prefs.setStringList('recentStationIds', recentStationIds);
    notifyListeners();
  }
}
