import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/providers/user_preferences_provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../destek/olaylar.dart';

void main() {
  test('yakıt değişince kaydedilir ve ölçülür; aynısı sayılmaz', () async {
    TestWidgetsFlutterBinding.ensureInitialized();
    SharedPreferences.setMockInitialValues({});
    final olaylar = olaylariIzle();
    final kayit = await SharedPreferences.getInstance();
    UserPreferencesProvider(kayit)
      ..setSelectedFuel('LPG')
      ..setSelectedFuel('LPG');
    await pumpEventQueue();
    expect(kayit.getString('defaultFuel'), 'LPG');
    expect(olaylar, ['fuel_type_changed {fuel_type: LPG}']);
  });
}
