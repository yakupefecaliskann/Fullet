import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/services/notification_service.dart';
import 'package:fullet_flutter/theme/pano.dart';

const _res = 'android/app/src/main/res';

/// '@drawable/ad', '@mipmap/ad' ya da '@color/ad' başvurusunun karşılığı olan
/// kaynak var mı (drawable ve mipmap için xml ya da png dosyası, color için
/// values klasörlerindeki tanım).
bool _kaynakVar(String basvuru) {
  final eslesme =
      RegExp(r'^@(drawable|mipmap|color)/(\w+)$').firstMatch(basvuru);
  if (eslesme == null) return false;
  final (tur, ad) = (eslesme[1]!, eslesme[2]!);
  if (tur == 'color') {
    return Directory(_res)
        .listSync()
        .whereType<Directory>()
        .where((d) => d.path.contains('values'))
        .any((d) => d
            .listSync()
            .whereType<File>()
            .any((f) => f.readAsStringSync().contains('<color name="$ad">')));
  }
  return Directory(_res)
      .listSync()
      .whereType<Directory>()
      .where((d) =>
          d.uri.pathSegments.where((s) => s.isNotEmpty).last.startsWith(tur))
      .any((d) =>
          File('${d.path}/$ad.xml').existsSync() ||
          File('${d.path}/$ad.png').existsSync());
}

void main() {
  test('bildirim ikonu var ve tek renk vektör', () {
    expect(_kaynakVar(bildirimIkonu), isTrue, reason: bildirimIkonu);
    final xml = File('$_res/drawable/ic_stat_fullet.xml').readAsStringSync();
    expect(
        RegExp(r'android:(fill|stroke)Color="([^"]+)"')
            .allMatches(xml)
            .map((m) => m[2])
            .toSet(),
        {'#FFFFFF'});
  });

  test('bildirim ikonu shrinkResources ile silinmez', () {
    expect(
        File('$_res/raw/keep.xml').readAsStringSync(), contains(bildirimIkonu));
  });

  test('uyarlanabilir ikonun her katmanı var', () {
    final xml =
        File('$_res/mipmap-anydpi-v26/ic_launcher.xml').readAsStringSync();
    final katmanlar = RegExp(
            r'<(background|foreground|monochrome) android:drawable="([^"]+)"')
        .allMatches(xml)
        .map((m) => (m[1]!, m[2]!))
        .toList();
    expect(
        katmanlar.map((k) => k.$1), ['background', 'foreground', 'monochrome']);
    for (final (katman, bavuru) in katmanlar) {
      expect(_kaynakVar(bavuru), isTrue, reason: '$katman: $bavuru');
    }
  });

  test('Android 7 için her yoğunlukta PNG ikon var', () {
    for (final y in ['mdpi', 'hdpi', 'xhdpi', 'xxhdpi', 'xxxhdpi']) {
      expect(File('$_res/mipmap-$y/ic_launcher.png').existsSync(), isTrue,
          reason: y);
    }
  });

  test('açılış ve pencere zemini Pano zemini (açık ve koyu)', () {
    String renk(String klasor) =>
        RegExp(r'<color name="acilis_zemini">#(\w{6})</color>').firstMatch(
            File('$_res/$klasor/acilis.xml').readAsStringSync())![1]!;
    String hex(Color c) => (c.toARGB32() & 0xFFFFFF)
        .toRadixString(16)
        .padLeft(6, '0')
        .toUpperCase();
    expect(renk('values'), hex(PanoRenkleri.acik.zemin));
    expect(renk('values-night'), hex(PanoRenkleri.koyu.zemin));
    for (final klasor in [
      'values',
      'values-night',
      'values-v31',
      'values-night-v31'
    ]) {
      final stil = File('$_res/$klasor/styles.xml').readAsStringSync();
      expect(
          stil,
          contains(
              '<item name="android:windowBackground">@color/acilis_zemini</item>'),
          reason: klasor);
    }
    for (final klasor in ['values-v31', 'values-night-v31']) {
      expect(File('$_res/$klasor/styles.xml').readAsStringSync(),
          contains('windowSplashScreenBackground">@color/acilis_zemini'));
    }
  });
}
