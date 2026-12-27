import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/features/harita/dokunarak_gezinme.dart';

/// Telefonun ekran okuyucusu; kapalı başlar.
class SahteDokunarakGezinme {
  SahteDokunarakGezinme.kur(WidgetTester tester) {
    tester.binding.defaultBinaryMessenger.setMockStreamHandler(
        dokunarakGezinmeKanali,
        MockStreamHandler.inline(
          onListen: (_, olaylar) => (_olaylar = olaylar).success(false),
          onCancel: (_) => _olaylar = null,
        ));
  }

  MockStreamHandlerEventSink? _olaylar;

  /// Harita ekranı kanalı dinliyor.
  bool get dinleniyor => _olaylar != null;

  void bildir(bool acik) => _olaylar!.success(acik);
}
