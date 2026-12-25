import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:http/http.dart' as http;
import 'package:provider/provider.dart';
import 'package:flutter/services.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'data/defter/dolum_deposu.dart';
import 'data/yayin/yayin_deposu.dart';
import 'features/acilis/acilis_ekrani.dart';
import 'features/acilis/ilk_acilis.dart';
import 'features/bildirimler/bildirim_denetleyicisi.dart';
import 'features/bildirimler/bildirimler_ekrani.dart';
import 'features/bildirimler/gelen_bildirimler.dart';
import 'features/bildirimler/konu_aboneligi.dart';
import 'features/defter/defter_denetleyicisi.dart';
import 'features/fiyatlar/fiyatlar_denetleyicisi.dart';
import 'features/kabuk/ana_kabuk.dart';
import 'features/puan/puan_istegi.dart';
import 'providers/tema_tercihi.dart';
import 'providers/user_preferences_provider.dart';
import 'services/analytics_service.dart';
import 'services/app_heartbeat_service.dart';
import 'services/firebase_servisi.dart';
import 'services/notification_service.dart';
import 'theme/pano.dart';
import 'utils/app_version.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  FirebaseServisi.hatalariBildir();
  _yaziTipiLisanslariniKaydet();
  // Android 15+ (API 35) edge-to-edge'i zorunlu kılıyor, API 36'da opt-out
  // tamamen kaldırıldı. Modu açıkça talep etmek, davranışın eski sürümlerde de
  // aynı olmasını sağlar. Çubukların rengi temaya bağlı: FulletApp.build.
  SystemChrome.setEnabledSystemUIMode(SystemUiMode.edgeToEdge);

  // İlk kareyi yalnızca cihazdaki kayıt bekletir: tema, il, yakıt ve son
  // okunan fiyatlar onun içinde. Ağ ve eklentiler ilk kareden sonra kurulur.
  final tercihler = await SharedPreferences.getInstance();
  final temaTercihi = await TemaTercihi.yukle();
  final depo = YayinDeposu(istemci: http.Client(), tercihler: tercihler);

  runApp(
    MultiProvider(
      providers: [
        ChangeNotifierProvider(
            create: (_) => UserPreferencesProvider(tercihler)),
        ChangeNotifierProvider.value(value: temaTercihi),
        Provider.value(value: depo),
        Provider(create: (_) => PuanIstegi(tercihler: tercihler)),
        ChangeNotifierProvider(
          create: (_) =>
              FiyatlarDenetleyicisi(depo: depo, tercihler: tercihler),
        ),
        ChangeNotifierProvider(
          create: (context) => BildirimDenetleyicisi(
            tercihler: tercihler,
            fiyatlar: context.read<FiyatlarDenetleyicisi>(),
            abonelik: const FirebaseKonuAboneligi(),
            izinVarMi: NotificationService.areNotificationsEnabled,
            izinSor: NotificationService.requestPermission,
            kanalKapaliMi: NotificationService.zamKanaliKapali,
          ),
        ),
        ChangeNotifierProvider(
          create: (_) => DefterDenetleyicisi(depo: DolumDeposu(tercihler)),
        ),
      ],
      child: FulletApp(
          ilkAcilis: !(tercihler.getBool(ilkAcilisAnahtari) ?? false)),
    ),
  );

  await WidgetsBinding.instance.waitUntilFirstFrameRasterized;
  unawaited(AnalyticsService.logAppOpen());
  unawaited(NotificationService.initialize());
  // Sürüm heartbeat'ten ÖNCE okunur: app_heartbeats.app_version kohort
  // analizini besliyor, yanlış kohort verisi haftalar sonra fark edilir.
  unawaited(AppVersion.init().then((_) => AppHeartbeatService.start()));
}

class FulletApp extends StatefulWidget {
  const FulletApp({super.key, required this.ilkAcilis});

  final bool ilkAcilis;

  @override
  State<FulletApp> createState() => _FulletAppState();
}

class _FulletAppState extends State<FulletApp> {
  final _gezgin = GlobalKey<NavigatorState>();
  late final AppLifecycleListener _yasam;

  @override
  void initState() {
    super.initState();
    final bildirimler = context.read<BildirimDenetleyicisi>();
    final puan = context.read<PuanIstegi>();
    void goruldu() {
      unawaited(bildirimler.yenile());
      unawaited(puan.kullanildi());
    }

    _yasam = AppLifecycleListener(onShow: goruldu);
    // Firebase'i kuran işler ilk kare ekrana basılınca başlar.
    WidgetsBinding.instance.waitUntilFirstFrameRasterized.then((_) {
      if (!mounted) return;
      goruldu();
      gelenBildirimleriDinle(
        geldi: context.read<FiyatlarDenetleyicisi>().yenile,
        dokunuldu: () async {
          unawaited(context.read<FiyatlarDenetleyicisi>().yenile());
          if (_gezgin.currentState case final gezgin?) {
            await BildirimlerEkrani.ac(gezgin);
            // Üstte hâlâ ekran varsa kullanıcı işini bitirmedi (ör. ikinci bir
            // bildirime dokundu).
            if (!gezgin.canPop()) await puan.uygunsaIste();
          }
        },
      );
    });
  }

  @override
  void dispose() {
    _yasam.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Fullet',
      navigatorKey: _gezgin,
      locale: const Locale('tr'),
      supportedLocales: const [Locale('tr')],
      localizationsDelegates: GlobalMaterialLocalizations.delegates,
      debugShowCheckedModeBanner: false,
      theme: PanoTema.acik(),
      darkTheme: PanoTema.koyu(),
      themeMode: context.watch<TemaTercihi>().mod,
      home: widget.ilkAcilis ? const AcilisEkrani() : const AnaKabuk(),
      builder: (context, child) {
        // Contrast enforcement kapatılmazsa sistem gezinme çubuğuna yarı saydam
        // bir katman çizer ve harita üstünde gri bir bant gibi görünür.
        final isDark = Theme.of(context).brightness == Brightness.dark;
        return AnnotatedRegion<SystemUiOverlayStyle>(
          value: isDark
              ? const SystemUiOverlayStyle(
                  statusBarColor: Colors.transparent,
                  statusBarIconBrightness: Brightness.light,
                  systemNavigationBarColor: Colors.transparent,
                  systemNavigationBarIconBrightness: Brightness.light,
                  systemNavigationBarContrastEnforced: false,
                )
              : const SystemUiOverlayStyle(
                  statusBarColor: Colors.transparent,
                  statusBarIconBrightness: Brightness.dark,
                  systemNavigationBarColor: Colors.transparent,
                  systemNavigationBarIconBrightness: Brightness.dark,
                  systemNavigationBarContrastEnforced: false,
                ),
          child: child!,
        );
      },
    );
  }
}

/// Gömülü yazı tiplerinin lisansları (SIL OFL 1.1, dağıtımda birlikte verilmesi
/// şart) uygulamanın lisans sayfasına eklenir.
void _yaziTipiLisanslariniKaydet() {
  LicenseRegistry.addLicense(() async* {
    for (final (ad, dosya) in const [
      ('Inter', 'OFL_Inter.txt'),
      ('Space Grotesk', 'OFL_SpaceGrotesk.txt')
    ]) {
      yield LicenseEntryWithLineBreaks(
          [ad], await rootBundle.loadString('assets/lisanslar/$dosya'));
    }
  });
}
