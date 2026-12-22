import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/services/analytics_service.dart';

/// Test boyunca gönderilen analitik olaylar: `ad {ayrıntı}`.
List<String> olaylariIzle() {
  final olaylar = <String>[];
  AnalyticsService.onEvent =
      (ad, ayrinti) => olaylar.add(ayrinti == null ? ad : '$ad $ayrinti');
  addTearDown(() => AnalyticsService.onEvent = null);
  return olaylar;
}
