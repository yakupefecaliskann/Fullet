import 'package:firebase_analytics/firebase_analytics.dart';
import 'package:flutter/foundation.dart';

import '../utils/app_log.dart';

enum NotificationChoice { granted, denied, declined }

class AnalyticsService {
  static final FirebaseAnalytics _analytics = FirebaseAnalytics.instance;

  /// Testler olayları burada görür; Firebase testte kurulu değildir.
  @visibleForTesting
  static void Function(String name, Map<String, Object>? parameters)? onEvent;

  static Future<void> _log(
    String name, [
    Map<String, Object>? parameters,
  ]) async {
    onEvent?.call(name, parameters);
    try {
      await _analytics.logEvent(name: name, parameters: parameters);
    } catch (e) {
      appLog('Analytics event failed ($name): $e');
    }
  }

  static Future<void> logAppOpen() async {
    try {
      await _analytics.logAppOpen();
    } catch (e) {
      appLog('Analytics app_open failed: $e');
    }
  }

  static Future<void> logStationTapped({
    required String stationId,
    required String brand,
    required String selectedFuel,
    required double? price,
  }) =>
      _log('station_tapped', {
        'station_id': stationId,
        'brand': brand,
        'fuel_type': selectedFuel,
        'price': price ?? 0.0,
      });

  static Future<void> logFuelTypeChanged(String fuelType) =>
      _log('fuel_type_changed', {'fuel_type': fuelType});

  static Future<void> logDirectionsRequested({
    required String stationId,
    required String brand,
  }) =>
      _log('directions_requested', {
        'station_id': stationId,
        'brand': brand,
      });

  /// Aranan metin gönderilmez: kişisel olabilir.
  static Future<void> logSearchPerformed() => _log('search_performed');

  static Future<void> logFavoriteToggled({
    required String stationId,
    required bool isFavorited,
  }) =>
      _log('favorite_toggled', {
        'station_id': stationId,
        'is_favorited': isFavorited.toString(),
      });

  static Future<void> logBrandFilterChanged(List<String> brands) =>
      _log('brand_filter_changed', {
        'brands': brands.join(','),
        'count': brands.length,
      });

  static Future<void> logOnboardingCompleted() => _log('onboarding_completed');

  static Future<void> logTabOpened(String tab) =>
      _log('tab_opened', {'tab': tab});

  /// Bildirim izni oranı. `declined`: kullanıcı istemedi, izin sorulmadı.
  static Future<void> logNotificationChoice(NotificationChoice choice) =>
      _log('notification_choice', {'choice': choice.name});

  /// Dolumun içeriği (tutar, litre, marka) gönderilmez: Defter telefonda kalır.
  static Future<void> logRefuelAdded() => _log('refuel_added');

  static Future<void> logNotificationOpened({
    required int notificationId,
    required String payload,
  }) =>
      _log('notification_opened', {
        'notification_id': notificationId,
        'payload': payload,
      });
}
