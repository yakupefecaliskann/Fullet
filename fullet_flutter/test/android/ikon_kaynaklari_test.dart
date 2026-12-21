import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/services/notification_service.dart';

const _res = 'android/app/src/main/res';

/// '@drawable/ad' ya da '@color/ad' başvurusunun karşılığı olan dosya var mı.
bool _kaynakVar(String bavuru) {
  final eslesme = RegExp(r'^@(drawable|mipmap|color)/(\w+)$').firstMatch(bavuru);
  if (eslesme == null) return false;
  final (tur, ad) = (eslesme[1]!, eslesme[2]!);
  if (tur == 'color') {
    return Directory(_res).listSync().whereType<Directory>().where((d) => d.path.contains('values')).any((d) =>
        d.listSync().whereType<File>().any((f) => f.readAsStringSync().contains('<color name="$ad">')));
  }
  return Directory(_res)
      .listSync()
      .whereType<Directory>()
      .where((d) => d.uri.pathSegments.where((s) => s.isNotEmpty).last.startsWith(tur))
      .any((d) => File('${d.path}/$ad.xml').existsSync() || File('${d.path}/$ad.png').existsSync());
}

void main() {
  test('bildirim ikonu var ve tek renk vektör', () {
    expect(_kaynakVar(bildirimIkonu), isTrue, reason: bildirimIkonu);
    final xml = File('$_res/drawable/ic_stat_fullet.xml').readAsStringSync();
    expect(RegExp(r'android:(fill|stroke)Color="([^"]+)"').allMatches(xml).map((m) => m[2]).toSet(), {'#FFFFFF'});
  });

  test('bildirim ikonu shrinkResources ile silinmez', () {
    expect(File('$_res/raw/keep.xml').readAsStringSync(), contains(bildirimIkonu));
  });

  test('uyarlanabilir ikonun her katmanı var', () {
    final xml = File('$_res/mipmap-anydpi-v26/ic_launcher.xml').readAsStringSync();
    final katmanlar = RegExp(r'<(background|foreground|monochrome) android:drawable="([^"]+)"')
        .allMatches(xml)
        .map((m) => (m[1]!, m[2]!))
        .toList();
    expect(katmanlar.map((k) => k.$1), ['background', 'foreground', 'monochrome']);
    for (final (katman, bavuru) in katmanlar) {
      expect(_kaynakVar(bavuru), isTrue, reason: '$katman: $bavuru');
    }
  });

  test('Android 7 için her yoğunlukta PNG ikon var', () {
    for (final y in ['mdpi', 'hdpi', 'xhdpi', 'xxhdpi', 'xxxhdpi']) {
      expect(File('$_res/mipmap-$y/ic_launcher.png').existsSync(), isTrue, reason: y);
    }
  });
}
