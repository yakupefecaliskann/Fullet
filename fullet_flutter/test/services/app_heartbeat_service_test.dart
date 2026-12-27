import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/services/app_heartbeat_service.dart';
import 'package:fullet_flutter/services/supabase_istemcisi.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:supabase/supabase.dart';

void main() {
  testWidgets('sinyal yalnızca uygulama ekrandayken gider', (tester) async {
    SharedPreferences.setMockInitialValues({});
    var sinyal = 0;
    await tester.runAsync(() async => SupabaseIstemcisi.testIcin(
            SupabaseClient('https://ornek.supabase.co', 'anahtar',
                httpClient: MockClient((istek) async {
          if (istek.url.path.endsWith('/record_app_heartbeat')) sinyal++;
          return http.Response('', 204, request: istek);
        }))));
    Future<void> gecsin(Duration sure) async {
      await tester.pump(sure);
      // İstek gerçek zamanda ilerler.
      for (var i = 0; i < 5; i++) {
        await tester.runAsync(
            () => Future<void>.delayed(const Duration(milliseconds: 20)));
        await tester.pump();
      }
    }

    void durum(AppLifecycleState yeni) =>
        tester.binding.handleAppLifecycleStateChanged(yeni);

    AppHeartbeatService.start();
    await gecsin(Duration.zero);
    expect(sinyal, 1);
    await gecsin(const Duration(minutes: 15));
    expect(sinyal, 2);

    durum(AppLifecycleState.inactive);
    durum(AppLifecycleState.hidden);
    durum(AppLifecycleState.paused);
    await gecsin(const Duration(hours: 1));
    expect(sinyal, 2);

    durum(AppLifecycleState.hidden);
    durum(AppLifecycleState.inactive);
    await gecsin(Duration.zero);
    expect(sinyal, 3);

    durum(AppLifecycleState.hidden); // zamanlayıcı testten sonra kalmasın
  });
}
