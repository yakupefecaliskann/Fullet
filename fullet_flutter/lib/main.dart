import 'dart:async';
import 'dart:ui';

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_dotenv/flutter_dotenv.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:http/http.dart' as http;
import 'package:provider/provider.dart';
import 'package:supabase_flutter/supabase_flutter.dart';
import 'package:flutter/services.dart';
import 'package:firebase_auth/firebase_auth.dart' as firebase_auth;
import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_crashlytics/firebase_crashlytics.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'firebase_options.dart';

import 'data/yayin/yayin_deposu.dart';
import 'features/acilis/acilis_ekrani.dart';
import 'features/acilis/ilk_acilis.dart';
import 'features/bildirimler/bildirim_denetleyicisi.dart';
import 'features/bildirimler/bildirimler_ekrani.dart';
import 'features/bildirimler/gelen_bildirimler.dart';
import 'features/bildirimler/konu_aboneligi.dart';
import 'features/fiyatlar/fiyatlar_denetleyicisi.dart';
import 'features/kabuk/ana_kabuk.dart';
import 'providers/tema_tercihi.dart';
import 'providers/user_preferences_provider.dart';
import 'services/analytics_service.dart';
import 'services/app_heartbeat_service.dart';
import 'services/notification_service.dart';
import 'theme/pano.dart';
import 'utils/app_log.dart';
import 'utils/app_version.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  _yaziTipiLisanslariniKaydet();
  // Sürümü heartbeat'ten ÖNCE oku: app_heartbeats.app_version kohort
  // analizini besliyor, yanlış kohort verisi haftalar sonra fark edilir.
  await AppVersion.init();
  // Android 15+ (API 35) edge-to-edge'i zorunlu kılıyor, API 36'da opt-out
  // tamamen kaldırıldı. Modu açıkça talep etmek, davranışın eski sürümlerde de
  // aynı olmasını sağlar. systemNavigationBarColor API 35+'te no-op olduğu için
  // çubuk şeffaf bırakılır; contrast enforcement kapatılmazsa sistem yarı
  // saydam bir katman çizer ve harita üstünde gri bir bant gibi görünür.
  SystemChrome.setEnabledSystemUIMode(SystemUiMode.edgeToEdge);
  SystemChrome.setSystemUIOverlayStyle(const SystemUiOverlayStyle(
    statusBarColor: Colors.transparent,
    statusBarIconBrightness: Brightness.dark,
    statusBarBrightness: Brightness.light,
    systemNavigationBarColor: Colors.transparent,
    systemNavigationBarIconBrightness: Brightness.dark,
    systemNavigationBarContrastEnforced: false,
  ));

  try {
    await Firebase.initializeApp(
      options: DefaultFirebaseOptions.currentPlatform,
    );
    FlutterError.onError = FirebaseCrashlytics.instance.recordFlutterFatalError;
    // H4: `FlutterError.onError` yalnızca widget ağacı içindeki hataları yakalar.
    // Future zincirlerinde ve platform kanallarında oluşan yakalanmamış async
    // hatalar hiçbir zaman raporlanmıyordu — crash görünürlüğünde kör noktaydı.
    PlatformDispatcher.instance.onError = (error, stack) {
      FirebaseCrashlytics.instance.recordError(error, stack, fatal: true);
      return true;
    };
    await AnalyticsService.logAppOpen();
  } catch (e) {
    appLog('Firebase init failed (missing config): $e');
  }

  // .env pubspec.yaml'da asset olarak listeli ama .gitignore'da: temiz bir
  // checkout + build'de dosya YOKTUR. dotenv.load o durumda fırlatır, runApp
  // hiç çağrılmaz ve kullanıcı beyaz ekran görür — hata mesajı bile yok.
  // Aşağıdaki "yüklendi ama boş" kontrolü bu asıl riskli durumu yakalamıyordu.
  try {
    await dotenv.load(fileName: '.env');
  } catch (e) {
    appLog('dotenv.load failed (.env asset missing?): $e');
  }

  // dotenv.env, load başarısız olduysa NotInitializedError FIRLATIR
  // (flutter_dotenv 6.0.1, dotenv.dart:39). Yalnızca load'ı try/catch'e almak
  // çökmeyi bir satır aşağı taşırdı; isInitialized kontrolü şart.
  final supabaseUrl = dotenv.isInitialized ? dotenv.env['SUPABASE_URL'] : null;
  // Supabase eski `anon` JWT anahtarlarını 2026 sonunda kaldırıyor (kesin gün
  // açıklanmadı). Yeni `sb_publishable_` anahtarı varsa o kullanılır; eski
  // anahtar yalnızca geçiş döneminde geri düşüş olarak okunur.
  final supabaseAnonKey = dotenv.isInitialized
      ? _firstNonEmpty([
          dotenv.env['SUPABASE_PUBLISHABLE_KEY'],
          dotenv.env['SUPABASE_ANON_KEY'],
        ])
      : null;
  if (supabaseUrl == null ||
      supabaseUrl.isEmpty ||
      supabaseAnonKey == null ||
      supabaseAnonKey.isEmpty) {
    runApp(const _ConfigurationErrorApp());
    return;
  }

  await Supabase.initialize(
    url: supabaseUrl,
    publishableKey: supabaseAnonKey,
    // Firebase, Supabase'de "Third Party Auth" sağlayıcısı olarak kayıtlı
    // olduğunda bu callback, giriş yapmış kullanıcının Firebase ID token'ını
    // her PostgREST/RPC isteğine iliştirir; auth.jwt()->>'sub' gerçek
    // firebase_uid'i döndürür ve RLS politikaları buna göre çalışabilir.
    // Giriş yapılmamışsa null döner, istek anon rolünde devam eder.
    accessToken: () async =>
        await firebase_auth.FirebaseAuth.instance.currentUser?.getIdToken(),
  );
  AppHeartbeatService.start();
  await NotificationService.initialize();
  final temaTercihi = await TemaTercihi.yukle();
  final tercihler = await SharedPreferences.getInstance();
  final depo = YayinDeposu(istemci: http.Client(), tercihler: tercihler);

  runApp(
    MultiProvider(
      providers: [
        ChangeNotifierProvider(create: (_) => UserPreferencesProvider()),
        ChangeNotifierProvider.value(value: temaTercihi),
        Provider.value(value: depo),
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
          ),
        ),
      ],
      child: const FulletApp(),
    ),
  );
}

String? _firstNonEmpty(List<String?> values) {
  for (final value in values) {
    if (value != null && value.trim().isNotEmpty) return value.trim();
  }
  return null;
}

/// L6: `future:` her `build()` çağrısında yeni bir Future üretmemeli — yeniden
/// inşa edilen bir `FutureBuilder` baştan yükleme durumuna düşerdi. Future bir
/// kez, State oluşturulurken üretiliyor.
class FulletApp extends StatefulWidget {
  const FulletApp({super.key});

  @override
  State<FulletApp> createState() => _FulletAppState();
}

class _FulletAppState extends State<FulletApp> {
  late final Future<Widget> _initialScreen = _getInitialScreen();
  final _gezgin = GlobalKey<NavigatorState>();
  late final AppLifecycleListener _yasam;

  @override
  void initState() {
    super.initState();
    final bildirimler = context.read<BildirimDenetleyicisi>();
    unawaited(bildirimler.yenile());
    _yasam =
        AppLifecycleListener(onShow: () => unawaited(bildirimler.yenile()));
    WidgetsBinding.instance.addPostFrameCallback(
      (_) => gelenBildirimleriDinle(
        geldi: context.read<FiyatlarDenetleyicisi>().yenile,
        dokunuldu: () => _gezgin.currentState?.push(
            MaterialPageRoute<void>(builder: (_) => const BildirimlerEkrani())),
      ),
    );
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
      home: FutureBuilder<Widget>(
        future: _initialScreen,
        builder: (context, snapshot) {
          if (snapshot.hasData) return snapshot.data!;
          return const _StartupSplash();
        },
      ),
      builder: (context, child) {
        // Tema değişince status bar rengini güncelle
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

Future<Widget> _getInitialScreen() async {
  final prefs = await SharedPreferences.getInstance();
  final goruldu = prefs.getBool(ilkAcilisAnahtari) ?? false;
  return goruldu ? const AnaKabuk() : const AcilisEkrani();
}

class _StartupSplash extends StatelessWidget {
  const _StartupSplash();

  @override
  Widget build(BuildContext context) {
    // Zemin ve gösterge temadan: koyu temada beyaz bir an parlamasın.
    return const Scaffold(body: Center(child: CircularProgressIndicator()));
  }
}

class _ConfigurationErrorApp extends StatelessWidget {
  const _ConfigurationErrorApp();

  @override
  Widget build(BuildContext context) {
    return const MaterialApp(
      debugShowCheckedModeBanner: false,
      home: Scaffold(
        body: Center(
          child: Padding(
            padding: EdgeInsets.all(24),
            child: Text(
              'Fullet yapılandırması eksik. SUPABASE_URL ve SUPABASE_PUBLISHABLE_KEY kontrol edilmeli.',
              textAlign: TextAlign.center,
            ),
          ),
        ),
      ),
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
