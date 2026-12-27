import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/data/yayin/yayin_deposu.dart';
import 'package:fullet_flutter/data/yayin/yayin_modelleri.dart';
import 'package:fullet_flutter/features/fiyatlar/fiyatlar_denetleyicisi.dart';
import 'package:fullet_flutter/features/fiyatlar/il_fiyat_listesi.dart';
import 'package:fullet_flutter/providers/tema_tercihi.dart';
import 'package:fullet_flutter/providers/user_preferences_provider.dart';
import 'package:fullet_flutter/theme/pano.dart';
import 'package:fullet_flutter/utils/iller.dart';

const _uygulama = 'android/app/src/main';

String _kotlin(String ad) =>
    File('$_uygulama/kotlin/com/fullet/app/$ad.kt').readAsStringSync();

/// Ana ekran widget'ı Kotlin'dedir ve uygulamanın kayıtlarını okur; iki tarafın
/// aynı anahtar, adres ve kuralları kullandığını bu testler gösterir.
void main() {
  test('yayın adresi ve önbellek anahtarı', () {
    final widget = _kotlin('FiyatWidget');
    expect(_kotlin('WidgetYenileme'),
        contains('KOK = "${YayinDeposu.varsayilanKok}"'));
    expect(widget, contains('"flutter.yayin_v$yayinSurumu:il/'));
    expect(_kotlin('IlFiyati'), matches(RegExp('SURUM = $yayinSurumu\\b')));
  });

  test('widget yenileme görevi manifest\'te kayıtlı', () {
    expect(
        File('$_uygulama/AndroidManifest.xml').readAsStringSync(),
        matches(RegExp(r'<service\s+android:name="\.WidgetYenileme"[^>]*'
            r'android:permission="android\.permission\.BIND_JOB_SERVICE"')));
  });

  test('il, yakıt ve tazelik kuralı', () {
    final widget = _kotlin('FiyatWidget');
    expect(widget, contains('"flutter.${FiyatlarDenetleyicisi.ilAnahtari}"'));
    expect(
        widget, contains('"flutter.${UserPreferencesProvider.yakitAnahtari}"'));
    expect(widget, contains('IL_KIMLIGI = Regex("[A-Z]+")'));
    expect(iller.keys, everyElement(matches(RegExp(r'^[A-Z]+$'))));
    final yakitlar = {
      UserPreferencesProvider.supportedFuel(null),
      ...UserPreferencesProvider.supportedFuels,
    };
    expect(
        widget,
        contains(
            'YAKITLAR = listOf(${yakitlar.map((y) => '"$y"').join(', ')})'));
    expect(
        _kotlin('IlFiyati'),
        contains(
            'TAZE_SURESI: Duration = Duration.ofHours(${tazeSuresi.inHours})'));
  });

  test('açılış ekranının tema kanalı', () {
    final etkinlik = _kotlin('MainActivity');
    expect(etkinlik, contains('"${TemaTercihi.kanal.name}"'));
    expect(etkinlik,
        contains('"${ThemeMode.dark.name}" -> UiModeManager.MODE_NIGHT_YES'));
    expect(etkinlik,
        contains('"${ThemeMode.light.name}" -> UiModeManager.MODE_NIGHT_NO'));
  });

  for (final (klasor, tema) in [
    ('values', PanoTema.acik()),
    ('values-night', PanoTema.koyu()),
  ]) {
    test('renkler Pano ile aynı: $klasor', () {
      final xml = File('$_uygulama/res/$klasor/pano.xml').readAsStringSync();
      final pano = tema.extension<PanoRenkleri>()!;
      for (final MapEntry(key: ad, value: renk) in <String, Color>{
        'yuzey': pano.yuzey,
        'murekkep': pano.murekkep,
        'soluk': pano.soluk,
        'zam': pano.zam,
        'indirim': pano.indirim,
      }.entries) {
        expect(
            xml, contains('<color name="pano_$ad">${panoHex(renk)}</color>'));
      }
    });
  }

  test('Firebase bildirimi de marka mavisiyle gelir', () {
    expect(
        File('$_uygulama/AndroidManifest.xml').readAsStringSync(),
        contains(RegExp(r'default_notification_color"\s+'
            r'android:resource="@color/pano_marka"')));
    expect(
        File('$_uygulama/res/values/pano.xml').readAsStringSync(),
        contains('<color name="pano_marka">'
            '${panoHex(PanoRenkleri.acik.marka)}</color>'));
  });
}
