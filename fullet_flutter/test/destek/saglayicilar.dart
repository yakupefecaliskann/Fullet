import 'package:flutter/widgets.dart';
import 'package:fullet_flutter/data/defter/dolum_deposu.dart';
import 'package:fullet_flutter/data/yayin/yayin_deposu.dart';
import 'package:fullet_flutter/features/acilis/ilk_acilis.dart';
import 'package:fullet_flutter/features/bildirimler/bildirim_denetleyicisi.dart';
import 'package:fullet_flutter/features/bildirimler/konu_aboneligi.dart';
import 'package:fullet_flutter/features/defter/defter_denetleyicisi.dart';
import 'package:fullet_flutter/features/fiyatlar/fiyatlar_denetleyicisi.dart';
import 'package:fullet_flutter/features/puan/puan_istegi.dart';
import 'package:fullet_flutter/providers/tema_tercihi.dart';
import 'package:fullet_flutter/providers/user_preferences_provider.dart';
import 'package:http/http.dart' as http;
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../data/yayin/sahte_sunucu.dart';
import '../features/bildirimler/sahte_abonelik.dart';

/// Telefonun bildirim izni; [sorulunca] izin penceresinin sonucu.
class SahteIzin {
  SahteIzin(
      {this.verildi = true, this.sorulunca = true, this.kanalKapali = false});

  bool verildi;

  /// İzin açık ama zam bildirimlerinin kanalı telefondan kapatılmış.
  final bool kanalKapali;
  final bool sorulunca;
}

/// Bildirimleri açmış kullanıcının kayıtlı tercihleri.
const bildirimAcik = {
  'bildirimGerceklesen': true,
  'bildirimBeklenen': true,
  'bildirimDavetiKapandi': true,
};

/// Uygulamanın main.dart'ta kurduğu sağlayıcılar, sahte ağ ve bellekteki
/// tercihlerle. İlk açılış bitmiş ve bildirimler açılmıştır; [bildirimSecildi]
/// kapalıysa kullanıcı bildirimi henüz yanıtlamamıştır (1.0.x'ten güncelleme).
Future<Widget> saglayicilarla(
  Widget child, {
  required http.Client istemci,
  Map<String, Object> tercihler = const {},
  DateTime Function() saat = DateTime.now,
  KonuAboneligi? abonelik,
  SahteIzin? izin,
  bool ilkAcilisTamam = true,
  bool bildirimSecildi = true,
  PuanIstegi? puan,
}) async {
  SharedPreferences.setMockInitialValues({
    if (ilkAcilisTamam) ilkAcilisAnahtari: true,
    if (ilkAcilisTamam && bildirimSecildi) ...bildirimAcik,
    ...tercihler,
  });
  final prefs = await SharedPreferences.getInstance();
  final depo = YayinDeposu(istemci: istemci, tercihler: prefs, kok: ornekKok);
  final telefon = izin ?? SahteIzin();
  final tema = await TemaTercihi.yukle();
  return MultiProvider(
    providers: [
      Provider.value(value: depo),
      Provider.value(value: puan ?? PuanIstegi(tercihler: prefs)),
      ChangeNotifierProvider(create: (_) => UserPreferencesProvider(prefs)),
      ChangeNotifierProvider.value(value: tema),
      ChangeNotifierProvider(
        create: (_) =>
            FiyatlarDenetleyicisi(depo: depo, tercihler: prefs, saat: saat),
      ),
      ChangeNotifierProvider(
        create: (context) => BildirimDenetleyicisi(
          tercihler: prefs,
          fiyatlar: context.read<FiyatlarDenetleyicisi>(),
          abonelik: abonelik ?? SahteAbonelik(),
          izinVarMi: () async => telefon.verildi,
          izinSor: () async => telefon.verildi = telefon.sorulunca,
          kanalKapaliMi: () async => telefon.kanalKapali,
        )..yenile(),
      ),
      ChangeNotifierProvider(
        create: (_) => DefterDenetleyicisi(depo: DolumDeposu(prefs)),
      ),
    ],
    child: child,
  );
}
