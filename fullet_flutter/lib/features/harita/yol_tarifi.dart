import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../models/station.dart';
import '../../services/analytics_service.dart';
import '../../utils/app_log.dart';

/// İstasyona yol tarifini Google Haritalar uygulamasında, uygulama yoksa
/// tarayıcıda açar. Açarken hata olursa [acilamadi] çağrılır.
Future<void> yolTarifiniAc(
  Station station, {
  required VoidCallback acilamadi,
}) async {
  unawaited(AnalyticsService.logDirectionsRequested(
    stationId: station.id,
    brand: station.brand,
  ));
  final latitude = station.latitude;
  final longitude = station.longitude;
  if (latitude == null || longitude == null) return;

  final uri = Uri.parse('google.navigation:q=$latitude,$longitude&mode=d');
  try {
    if (await canLaunchUrl(uri)) {
      await launchUrl(uri, mode: LaunchMode.externalApplication);
      return;
    }
    final webUri = Uri.parse(
      'https://www.google.com/maps/dir/?api=1&destination=$latitude,$longitude',
    );
    await launchUrl(webUri, mode: LaunchMode.externalApplication);
  } on Object catch (hata) {
    appLog('Yol tarifi açılamadı: $hata');
    acilamadi();
  }
}
