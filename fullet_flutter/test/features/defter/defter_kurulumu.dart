import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fullet_flutter/data/defter/dolum.dart';
import 'package:fullet_flutter/data/defter/dolum_deposu.dart';
import 'package:fullet_flutter/data/yayin/yayin_deposu.dart';
import 'package:fullet_flutter/features/defter/defter_denetleyicisi.dart';
import 'package:fullet_flutter/features/defter/defter_dosyalari.dart';
import 'package:fullet_flutter/features/defter/defter_ekrani.dart';
import 'package:fullet_flutter/features/fiyatlar/fiyatlar_denetleyicisi.dart';
import 'package:fullet_flutter/features/puan/puan_istegi.dart';
import 'package:fullet_flutter/providers/user_preferences_provider.dart';
import 'package:fullet_flutter/theme/pano.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../data/defter/ornek_dolum.dart';
import '../../data/yayin/ornek_yayin.dart';
import '../../data/yayin/sahte_sunucu.dart';

/// Örnek yayının doğrulamasından iki saat sonrası; Türkiye'de 22 Aralık.
final ornekSimdi = DateTime.utc(2026, 12, 22, 5, 25);

/// Sistemin dosya penceresi yerine: kaydedileni tutar, [secilecek]i verir.
class SahteDosyalar implements DefterDosyalari {
  final kaydedilenler = <String, Uint8List>{};
  Uint8List? secilecek;
  bool vazgec = false;
  Exception? hata;

  @override
  Future<bool> kaydet(String ad, Uint8List icerik,
      {String tur = 'text/csv'}) async {
    if (hata case final hata?) throw hata;
    if (!vazgec) kaydedilenler[ad] = icerik;
    return !vazgec;
  }

  @override
  Future<Uint8List?> sec() async {
    if (hata case final hata?) throw hata;
    return secilecek;
  }
}

/// Defter ekranını kurar. Dolumlar [tercihler]de; fiyatlar örnek yayından
/// (İstanbul: Motorin Opet 61,89 ve TP 61,50, LPG Petrol Ofisi 29,49).
Future<DefterDenetleyicisi> defteriKur(
  WidgetTester tester, {
  List<Dolum> dolumlar = const [],
  DolabilenTercihler? tercihler,
  DefterDosyalari? dosyalar,
  String yakit = 'Motorin',
  bool fiyatVar = true,
  bool ilSecili = true,
  DateTime? simdi,
  ThemeData? tema,
  double yazi = 1,
  PuanIstegi? puan,
}) async {
  SharedPreferences.setMockInitialValues(
      {'defaultFuel': yakit, if (ilSecili) 'seciliIl': 'ISTANBUL'});
  final prefs = await SharedPreferences.getInstance();
  final depo = DolumDeposu(tercihler ?? DolabilenTercihler());
  if (dolumlar.isNotEmpty) await depo.yaz(dolumlar);
  final fiyatlar = FiyatlarDenetleyicisi(
    depo: YayinDeposu(
        istemci: SahteSunucu({
          if (fiyatVar) ...{
            'ozet.json': ornekOzet(),
            'il/istanbul.json': ornekIl(),
          }
        }).istemci,
        tercihler: prefs,
        kok: ornekKok),
    tercihler: prefs,
  );
  await fiyatlar.yenile();
  final defter = DefterDenetleyicisi(depo: depo);
  await tester.pumpWidget(MultiProvider(
    providers: [
      Provider.value(value: puan ?? PuanIstegi(tercihler: prefs)),
      ChangeNotifierProvider(create: (_) => UserPreferencesProvider(prefs)),
      ChangeNotifierProvider(create: (_) => fiyatlar),
      ChangeNotifierProvider(create: (_) => defter),
    ],
    child: MaterialApp(
      debugShowCheckedModeBanner: false,
      theme: tema ?? PanoTema.acik(),
      builder: (context, child) => MediaQuery.withClampedTextScaling(
          minScaleFactor: yazi, maxScaleFactor: yazi, child: child!),
      home: Scaffold(
        body: DefterEkrani(
          saat: () => simdi ?? ornekSimdi,
          dosyalar: dosyalar ?? SahteDosyalar(),
        ),
      ),
    ),
  ));
  await tester.pumpAndSettle();
  return defter;
}

/// Text.rich dahil, metni [parca] içeren yazı.
Finder iceren(String parca) => find.textContaining(parca, findRichText: true);
