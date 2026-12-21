import 'package:flutter/material.dart';

/// Pano tasarım dili (F2): istasyondaki fiyat panosu gibi önce rakam, yüksek
/// kontrast, güneş altında da okunur. Kehribar dikkati çeker; zam turuncu,
/// indirim mavi.
///
/// Renkler, yazı tipleri ve ölçüler yalnızca buradan okunur:
/// `context.pano.zam`, `PanoYazi.rakam(32)`, `PanoOlcu.kose`. Durum (iyi, uyarı,
/// kötü) hiçbir yerde yalnızca renkle anlatılmaz: ikon ve yazıyla birlikte
/// verilir. Aynı değerler durum uygulamasında (admin_panel/src/styles.css) da
/// kullanılır; biri değişirse öbürü de değişmeli.
@immutable
class PanoRenkleri extends ThemeExtension<PanoRenkleri> {
  const PanoRenkleri({
    required this.zemin,
    required this.yuzey,
    required this.bolum,
    required this.murekkep,
    required this.soluk,
    required this.cizgi,
    required this.kehribar,
    required this.kehribarUstu,
    required this.zam,
    required this.indirim,
    required this.indirimZemin,
    required this.harita,
    required this.yol,
    required this.iyi,
    required this.uyari,
    required this.kotu,
  });

  /// Ekranın zemini.
  final Color zemin;

  /// Kart ve sayfa yüzeyi.
  final Color yuzey;

  /// Bölüm, çip ve seçici zemini.
  final Color bolum;

  /// Ana yazı ve ikon.
  final Color murekkep;

  /// İkincil yazı (zemin ve yüzey üstünde en az 4,5:1).
  final Color soluk;

  /// Ayraç ve kenar çizgisi (yazı için değil).
  final Color cizgi;

  /// Marka rengi ve dikkat; üstündeki yazı [kehribarUstu].
  final Color kehribar;
  final Color kehribarUstu;

  /// Zam (fiyat arttı). Yazı olarak zemin ve yüzey üstünde okunur.
  final Color zam;

  /// İndirim (fiyat düştü); [indirimZemin] üstünde de okunur.
  final Color indirim;
  final Color indirimZemin;

  /// Harita zemini ve yolları.
  final Color harita;
  final Color yol;

  /// Durum işaretinin zemini (üstünde ikon); yazı rengi olarak kullanılmaz.
  final Color iyi;
  final Color uyari;
  final Color kotu;

  static const acik = PanoRenkleri(
    zemin: Color(0xFFF4F4F0),
    yuzey: Color(0xFFFFFFFF),
    bolum: Color(0xFFE9E9E3),
    murekkep: Color(0xFF111111),
    soluk: Color(0xFF5C5C57),
    cizgi: Color(0xFFDEDED8),
    kehribar: Color(0xFFFFB000),
    kehribarUstu: Color(0xFF111111),
    zam: Color(0xFFB83E0B), // #C2410C bölüm zemininde 4,25:1 kalıyordu
    indirim: Color(0xFF1D4ED8),
    indirimZemin: Color(0xFFE3EAFD),
    harita: Color(0xFFECECE6),
    yol: Color(0xFFFFFFFF),
    iyi: Color(0xFF0AAC23),
    uyari: Color(0xFFFBB315),
    kotu: Color(0xFFDC3C3D),
  );

  static const koyu = PanoRenkleri(
    zemin: Color(0xFF0B0B0C),
    yuzey: Color(0xFF17171A),
    bolum: Color(0xFF232327),
    murekkep: Color(0xFFF5F5F2),
    soluk: Color(0xFFA1A19A),
    cizgi: Color(0xFF2A2A2E),
    kehribar: Color(0xFFFFB000),
    kehribarUstu: Color(0xFF111111),
    zam: Color(0xFFFB923C),
    indirim: Color(0xFF60A5FA),
    indirimZemin: Color(0xFF16243B),
    harita: Color(0xFF131315),
    yol: Color(0xFF26262A),
    iyi: Color(0xFF0AAC23),
    uyari: Color(0xFFFBB315),
    kotu: Color(0xFFDC3C3D),
  );

  /// Bir fiyat farkının rengi: artış zam, düşüş indirim, değişmeyen soluk.
  Color farkRengi(num fark) => fark > 0 ? zam : (fark < 0 ? indirim : soluk);

  @override
  PanoRenkleri copyWith({
    Color? zemin,
    Color? yuzey,
    Color? bolum,
    Color? murekkep,
    Color? soluk,
    Color? cizgi,
    Color? kehribar,
    Color? kehribarUstu,
    Color? zam,
    Color? indirim,
    Color? indirimZemin,
    Color? harita,
    Color? yol,
    Color? iyi,
    Color? uyari,
    Color? kotu,
  }) {
    return PanoRenkleri(
      zemin: zemin ?? this.zemin,
      yuzey: yuzey ?? this.yuzey,
      bolum: bolum ?? this.bolum,
      murekkep: murekkep ?? this.murekkep,
      soluk: soluk ?? this.soluk,
      cizgi: cizgi ?? this.cizgi,
      kehribar: kehribar ?? this.kehribar,
      kehribarUstu: kehribarUstu ?? this.kehribarUstu,
      zam: zam ?? this.zam,
      indirim: indirim ?? this.indirim,
      indirimZemin: indirimZemin ?? this.indirimZemin,
      harita: harita ?? this.harita,
      yol: yol ?? this.yol,
      iyi: iyi ?? this.iyi,
      uyari: uyari ?? this.uyari,
      kotu: kotu ?? this.kotu,
    );
  }

  @override
  PanoRenkleri lerp(ThemeExtension<PanoRenkleri>? other, double t) {
    if (other is! PanoRenkleri) return this;
    Color ara(Color a, Color b) => Color.lerp(a, b, t)!;
    return PanoRenkleri(
      zemin: ara(zemin, other.zemin),
      yuzey: ara(yuzey, other.yuzey),
      bolum: ara(bolum, other.bolum),
      murekkep: ara(murekkep, other.murekkep),
      soluk: ara(soluk, other.soluk),
      cizgi: ara(cizgi, other.cizgi),
      kehribar: ara(kehribar, other.kehribar),
      kehribarUstu: ara(kehribarUstu, other.kehribarUstu),
      zam: ara(zam, other.zam),
      indirim: ara(indirim, other.indirim),
      indirimZemin: ara(indirimZemin, other.indirimZemin),
      harita: ara(harita, other.harita),
      yol: ara(yol, other.yol),
      iyi: ara(iyi, other.iyi),
      uyari: ara(uyari, other.uyari),
      kotu: ara(kotu, other.kotu),
    );
  }
}

/// Yazı tipleri uygulamaya gömülüdür (assets/fonts, SIL OFL 1.1; üretici
/// tool/font_uret.py). Başlık ve rakam Space Grotesk, metin Inter.
abstract final class PanoYazi {
  static const baslik = 'SpaceGrotesk';
  static const metin = 'Inter';

  /// Fiyat ve sayı: eşit genişlikli rakamlar, satır satır hizalı durur.
  static TextStyle rakam(double boyut, {FontWeight agirlik = FontWeight.w700, Color? renk}) {
    return TextStyle(
      fontFamily: baslik,
      fontSize: boyut,
      fontWeight: agirlik,
      color: renk,
      height: 1.05,
      letterSpacing: boyut >= 24 ? -0.02 * boyut : 0,
      fontFeatures: const [FontFeature.tabularFigures()],
    );
  }
}

/// Ölçüler: köşe yarıçapı, boşluk adımı ve en küçük dokunma alanı.
abstract final class PanoOlcu {
  static const double kose = 16;
  static const double koseKucuk = 10;
  static const double bosluk = 8;
  static const double kenar = 16;

  /// Android erişilebilirlik yönergesi: dokunulan her öğe en az 48 dp.
  static const double dokunma = 48;
}

extension PanoBaglam on BuildContext {
  /// Etkin temanın Pano renkleri.
  PanoRenkleri get pano => Theme.of(this).extension<PanoRenkleri>() ?? PanoRenkleri.acik;
}

/// Uygulamanın açık ve koyu teması; Material bileşenleri de Pano renklerini
/// kullanır. Ana eylem kehribar zeminde siyah yazı (iki temada da 10:1);
/// metin düğmeleri ve ikonlar mürekkep rengindedir: kehribar açık zeminde
/// yazı olarak okunmaz (1,8:1).
abstract final class PanoTema {
  static ThemeData acik() => _tema(PanoRenkleri.acik, Brightness.light);

  static ThemeData koyu() => _tema(PanoRenkleri.koyu, Brightness.dark);

  static ThemeData _tema(PanoRenkleri r, Brightness parlaklik) {
    final sema = ColorScheme(
      brightness: parlaklik,
      primary: r.murekkep,
      onPrimary: r.zemin,
      secondary: r.kehribar,
      onSecondary: r.kehribarUstu,
      error: r.kotu,
      onError: const Color(0xFFFFFFFF),
      surface: r.yuzey,
      onSurface: r.murekkep,
      onSurfaceVariant: r.soluk,
      surfaceContainerLowest: r.zemin,
      surfaceContainerLow: r.zemin,
      surfaceContainer: r.yuzey,
      surfaceContainerHigh: r.yuzey,
      surfaceContainerHighest: r.bolum,
      outline: r.soluk,
      outlineVariant: r.cizgi,
      surfaceTint: Colors.transparent,
    );
    final yazilar = _yazilar(r);
    final kose = BorderRadius.circular(PanoOlcu.kose);
    const enAz = Size(PanoOlcu.dokunma, PanoOlcu.dokunma);
    final dugmeYazisi = yazilar.labelLarge;
    return ThemeData(
      useMaterial3: true,
      brightness: parlaklik,
      colorScheme: sema,
      scaffoldBackgroundColor: r.zemin,
      canvasColor: r.zemin,
      fontFamily: PanoYazi.metin,
      textTheme: yazilar,
      extensions: [r],
      dividerTheme: DividerThemeData(color: r.cizgi, thickness: 1, space: 1),
      appBarTheme: AppBarTheme(
        backgroundColor: r.zemin,
        foregroundColor: r.murekkep,
        surfaceTintColor: Colors.transparent,
        elevation: 0,
        scrolledUnderElevation: 0,
        centerTitle: false,
        titleTextStyle: yazilar.titleLarge,
      ),
      cardTheme: CardThemeData(
        color: r.yuzey,
        surfaceTintColor: Colors.transparent,
        elevation: 0,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(borderRadius: kose),
      ),
      bottomSheetTheme: BottomSheetThemeData(
        backgroundColor: r.yuzey,
        surfaceTintColor: Colors.transparent,
        showDragHandle: true,
        dragHandleColor: r.cizgi,
        shape: const RoundedRectangleBorder(
          borderRadius: BorderRadius.vertical(top: Radius.circular(PanoOlcu.kose)),
        ),
      ),
      drawerTheme: DrawerThemeData(backgroundColor: r.yuzey, surfaceTintColor: Colors.transparent),
      dialogTheme: DialogThemeData(
        backgroundColor: r.yuzey,
        surfaceTintColor: Colors.transparent,
        shape: RoundedRectangleBorder(borderRadius: kose),
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: r.yuzey,
        surfaceTintColor: Colors.transparent,
        indicatorColor: r.kehribar,
        height: 68,
        labelTextStyle: WidgetStateProperty.resolveWith(
          (d) => yazilar.labelMedium?.copyWith(
            color: r.murekkep,
            fontWeight: d.contains(WidgetState.selected) ? FontWeight.w700 : FontWeight.w500,
          ),
        ),
        iconTheme: WidgetStateProperty.resolveWith(
          (d) => IconThemeData(color: d.contains(WidgetState.selected) ? r.kehribarUstu : r.murekkep),
        ),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          backgroundColor: r.kehribar,
          foregroundColor: r.kehribarUstu,
          minimumSize: enAz,
          textStyle: dugmeYazisi,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(PanoOlcu.koseKucuk)),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          foregroundColor: r.murekkep,
          minimumSize: enAz,
          textStyle: dugmeYazisi,
          side: BorderSide(color: r.soluk),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(PanoOlcu.koseKucuk)),
        ),
      ),
      textButtonTheme: TextButtonThemeData(
        style: TextButton.styleFrom(foregroundColor: r.murekkep, minimumSize: enAz, textStyle: dugmeYazisi),
      ),
      iconButtonTheme: IconButtonThemeData(
        style: IconButton.styleFrom(foregroundColor: r.murekkep, minimumSize: enAz),
      ),
      chipTheme: ChipThemeData(
        backgroundColor: r.bolum,
        selectedColor: r.kehribar,
        labelStyle: yazilar.labelLarge?.copyWith(color: r.murekkep),
        secondaryLabelStyle: yazilar.labelLarge?.copyWith(color: r.kehribarUstu),
        side: BorderSide.none,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(PanoOlcu.koseKucuk)),
        checkmarkColor: r.kehribarUstu,
      ),
      switchTheme: SwitchThemeData(
        thumbColor: WidgetStateProperty.resolveWith(
          (d) => d.contains(WidgetState.selected) ? r.kehribarUstu : r.soluk,
        ),
        trackColor: WidgetStateProperty.resolveWith(
          (d) => d.contains(WidgetState.selected) ? r.kehribar : r.bolum,
        ),
        trackOutlineColor: WidgetStateProperty.resolveWith(
          (d) => d.contains(WidgetState.selected) ? r.kehribar : r.soluk,
        ),
      ),
      progressIndicatorTheme: ProgressIndicatorThemeData(color: r.murekkep, linearTrackColor: r.bolum),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: r.yuzey,
        hintStyle: yazilar.bodyLarge?.copyWith(color: r.soluk),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(PanoOlcu.koseKucuk),
          borderSide: BorderSide(color: r.soluk),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(PanoOlcu.koseKucuk),
          borderSide: BorderSide(color: r.soluk),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(PanoOlcu.koseKucuk),
          borderSide: BorderSide(color: r.murekkep, width: 2),
        ),
      ),
      snackBarTheme: SnackBarThemeData(
        backgroundColor: r.murekkep,
        contentTextStyle: yazilar.bodyMedium?.copyWith(color: r.zemin),
        actionTextColor: r.kehribar,
        behavior: SnackBarBehavior.floating,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(PanoOlcu.koseKucuk)),
      ),
    );
  }

  static TextTheme _yazilar(PanoRenkleri r) {
    TextStyle baslik(double boyut, FontWeight agirlik, {double? sikilik}) => TextStyle(
          fontFamily: PanoYazi.baslik,
          fontSize: boyut,
          fontWeight: agirlik,
          height: 1.1,
          letterSpacing: sikilik,
          color: r.murekkep,
        );
    TextStyle metin(double boyut, FontWeight agirlik, Color renk, {double yukseklik = 1.45}) => TextStyle(
          fontFamily: PanoYazi.metin,
          fontSize: boyut,
          fontWeight: agirlik,
          height: yukseklik,
          color: renk,
        );
    return TextTheme(
      displayLarge: baslik(52, FontWeight.w700, sikilik: -1),
      displayMedium: baslik(40, FontWeight.w700, sikilik: -0.8),
      displaySmall: baslik(32, FontWeight.w700, sikilik: -0.6),
      headlineLarge: baslik(28, FontWeight.w700, sikilik: -0.4),
      headlineMedium: baslik(24, FontWeight.w700, sikilik: -0.3),
      headlineSmall: baslik(20, FontWeight.w700),
      titleLarge: baslik(20, FontWeight.w700),
      titleMedium: metin(16, FontWeight.w600, r.murekkep, yukseklik: 1.3),
      titleSmall: metin(14, FontWeight.w600, r.murekkep, yukseklik: 1.3),
      bodyLarge: metin(16, FontWeight.w400, r.murekkep),
      bodyMedium: metin(14, FontWeight.w400, r.murekkep),
      bodySmall: metin(13, FontWeight.w400, r.soluk),
      labelLarge: metin(15, FontWeight.w600, r.murekkep, yukseklik: 1.2),
      labelMedium: metin(13, FontWeight.w500, r.murekkep, yukseklik: 1.2),
      labelSmall: metin(12, FontWeight.w500, r.soluk, yukseklik: 1.2),
    );
  }

  /// Google Haritalar stilleri: Pano'nun harita ve yol renkleri, ilgi
  /// noktaları ve toplu taşıma kapalı (istasyon pinleri öne çıksın).
  static String haritaStili(PanoRenkleri r, {required bool koyu}) {
    String hex(Color c) => '#${(c.toARGB32() & 0xFFFFFF).toRadixString(16).padLeft(6, '0').toUpperCase()}';
    final su = koyu ? '#0E1A26' : '#D7E3EC';
    return '''
[
  {"elementType": "geometry", "stylers": [{"color": "${hex(r.harita)}"}]},
  {"elementType": "labels.text.fill", "stylers": [{"color": "${hex(r.soluk)}"}]},
  {"elementType": "labels.text.stroke", "stylers": [{"color": "${hex(r.harita)}"}]},
  {"featureType": "road", "elementType": "geometry", "stylers": [{"color": "${hex(r.yol)}"}]},
  {"featureType": "road", "elementType": "geometry.stroke", "stylers": [{"color": "${hex(r.cizgi)}"}]},
  {"featureType": "road", "elementType": "labels.icon", "stylers": [{"visibility": "off"}]},
  {"featureType": "water", "elementType": "geometry", "stylers": [{"color": "$su"}]},
  {"featureType": "poi", "stylers": [{"visibility": "off"}]},
  {"featureType": "transit", "stylers": [{"visibility": "off"}]},
  {"featureType": "administrative", "elementType": "geometry.stroke", "stylers": [{"color": "${hex(r.cizgi)}"}]}
]
''';
  }
}
