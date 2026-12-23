import 'dart:collection';
import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

/// Harita işaretçilerinin resimleri. Ölçüler dp'dir; resim, ekranın piksel
/// yoğunluğunda ([yogunluk]) çizilir ki yazı her telefonda aynı boyda okunsun.
class MarkerIconFactory {
  /// Anahtar fiyatı, markayı ve seçili olup olmadığını içerir: harita gezildikçe
  /// sürekli yeni ikon üretilir, sınırsız önbellek uzun bir sürüşte büyüdükçe
  /// büyürdü. 300 giriş birkaç ekran dolusu işaretçiyi (bkz. `SeyreltmeAyari`)
  /// hazır tutar.
  static const int _maxCacheEntries = 300;

  /// `LinkedHashMap` ekleme sırasını korur; erişimde girişi silip yeniden
  /// eklemek onu "en yeni" konuma taşır, böylece `keys.first` daima en uzun
  /// süredir kullanılmayan giriştir (LRU).
  static final LinkedHashMap<String, BitmapDescriptor> _cache =
      LinkedHashMap<String, BitmapDescriptor>();

  static BitmapDescriptor? _cacheGet(String key) {
    final cached = _cache.remove(key);
    if (cached != null) {
      _cache[key] = cached;
    }
    return cached;
  }

  static void _cachePut(String key, BitmapDescriptor descriptor) {
    _cache.remove(key);
    _cache[key] = descriptor;
    while (_cache.length > _maxCacheEntries) {
      _cache.remove(_cache.keys.first);
    }
  }

  /// Yalnızca testler için: önbelleği ve sayacını sıfırlar.
  @visibleForTesting
  static void resetCacheForTest() => _cache.clear();

  @visibleForTesting
  static int get cacheLength => _cache.length;

  @visibleForTesting
  static int get maxCacheEntries => _maxCacheEntries;

  @visibleForTesting
  static void putForTest(String key, BitmapDescriptor descriptor) =>
      _cachePut(key, descriptor);

  @visibleForTesting
  static BitmapDescriptor? getForTest(String key) => _cacheGet(key);

  static Future<BitmapDescriptor> stationPrice({
    required String brand,
    required String priceText,
    required bool hasPrice,
    required String priceStatus,
    required bool compact,
    required double yogunluk,
    bool isSelected = false,
    bool isLowPriority = false,
  }) async {
    final key =
        'price|$yogunluk|$brand|$priceText|$hasPrice|$priceStatus|$compact|$isSelected|$isLowPriority';
    final cached = _cacheGet(key);
    if (cached != null) return cached;

    var palette = _paletteFor(
      brand: brand,
      hasPrice: hasPrice,
      priceStatus: priceStatus,
    );
    // `low_priority` = 7 gündür doğrulanmamış kayıt: fiyatı hâlâ doğru
    // olabilir, gizlenmez ama soluk çizilir.
    if (isLowPriority) {
      palette = palette.dimmed();
    }

    final bytes = await _drawPriceMarker(
      text: hasPrice ? priceText : '-',
      palette: palette,
      compact: compact,
      isSelected: isSelected,
      yogunluk: yogunluk,
    );
    final descriptor = BitmapDescriptor.bytes(bytes, imagePixelRatio: yogunluk);
    _cachePut(key, descriptor);
    return descriptor;
  }

  static Future<BitmapDescriptor> cluster({
    required int count,
    required double yogunluk,
  }) async {
    final key = 'cluster|$yogunluk|$count';
    final cached = _cacheGet(key);
    if (cached != null) return cached;

    final bytes = await _drawClusterMarker(count: count, yogunluk: yogunluk);
    final descriptor = BitmapDescriptor.bytes(bytes, imagePixelRatio: yogunluk);
    _cachePut(key, descriptor);
    return descriptor;
  }

  static _MarkerPalette _paletteFor({
    required String brand,
    required bool hasPrice,
    required String priceStatus,
  }) {
    if (!hasPrice) {
      return _noPricePaletteFor(brand);
    }

    if (priceStatus == 'stale') {
      return const _MarkerPalette(
        background: Color(0xFFF59E0B),
        foreground: Color(0xFF451A03),
        border: Color(0xFF92400E),
      );
    }

    switch (brand) {
      case 'Shell':
        return const _MarkerPalette(
          background: Color(0xFFFFCC00),
          foreground: Color(0xFFD6001C),
          border: Color(0xFFD6001C),
        );
      case 'Opet':
        return const _MarkerPalette(
          background: Color(0xFF004797),
          foreground: Colors.white,
          border: Color(0xFFFFFFFF),
        );
      case 'Petrol Ofisi':
        return const _MarkerPalette(
          background: Color(0xFFDF1B25),
          foreground: Colors.white,
          border: Color(0xFFFFFFFF),
        );
      case 'TotalEnergies':
        return const _MarkerPalette(
          background: Color(0xFFED0000),
          foreground: Colors.white,
          border: Color(0xFFFFFFFF),
        );
      case 'Aytemiz':
        return const _MarkerPalette(
          background: Color(0xFFF37121),
          foreground: Colors.white,
          border: Color(0xFFFFFFFF),
        );
      case 'Türkiye Petrolleri':
      case 'Turkiye Petrolleri':
      case 'TP':
        return const _MarkerPalette(
          background: Color(0xFF003087),
          foreground: Colors.white,
          border: Color(0xFFFFFFFF),
        );
      default:
        return const _MarkerPalette(
          background: Color(0xFF111827),
          foreground: Colors.white,
          border: Color(0xFFFFFFFF),
        );
    }
  }

  static _MarkerPalette _noPricePaletteFor(String brand) {
    switch (brand) {
      case 'Shell':
        return const _MarkerPalette(
          background: Color(0xFFFFFBEB),
          foreground: Color(0xFFD6001C),
          border: Color(0xFFFFCC00),
        );
      case 'Opet':
        return const _MarkerPalette(
          background: Color(0xFFEFF6FF),
          foreground: Color(0xFF004797),
          border: Color(0xFF004797),
        );
      case 'Petrol Ofisi':
        return const _MarkerPalette(
          background: Color(0xFFFFF1F2),
          foreground: Color(0xFFDF1B25),
          border: Color(0xFFDF1B25),
        );
      case 'TotalEnergies':
        return const _MarkerPalette(
          background: Color(0xFFFFF1F2),
          foreground: Color(0xFFED0000),
          border: Color(0xFFED0000),
        );
      case 'Aytemiz':
        return const _MarkerPalette(
          background: Color(0xFFFFF7ED),
          foreground: Color(0xFFF37121),
          border: Color(0xFFF37121),
        );
      case 'Türkiye Petrolleri':
      case 'Turkiye Petrolleri':
      case 'TP':
        return const _MarkerPalette(
          background: Color(0xFFEFF6FF),
          foreground: Color(0xFF003087),
          border: Color(0xFF003087),
        );
      default:
        return const _MarkerPalette(
          background: Color(0xFFF3F4F6),
          foreground: Color(0xFF6B7280),
          border: Color(0xFFFFFFFF),
        );
    }
  }

  static Future<Uint8List> _drawPriceMarker({
    required String text,
    required _MarkerPalette palette,
    required bool compact,
    required bool isSelected,
    required double yogunluk,
  }) {
    final scale = isSelected ? 1.25 : 1.0;
    final width = (compact ? 54.0 : 64.0) * scale;
    final height = (compact ? 34.0 : 40.0) * scale;
    const kenar = 3.0;
    final bubbleRect = Rect.fromLTWH(
        kenar, kenar, width - 2 * kenar, (compact ? 21.0 : 25.0) * scale);
    final bubble = RRect.fromRectAndRadius(
        bubbleRect, Radius.circular((compact ? 6.0 : 8.0) * scale));
    final tipHalf = (compact ? 5.0 : 6.0) * scale;
    final tipPath = Path()
      ..moveTo(width / 2 - tipHalf, bubbleRect.bottom - 1.5 * scale)
      ..lineTo(width / 2, bubbleRect.bottom + (compact ? 7.0 : 9.0) * scale)
      ..lineTo(width / 2 + tipHalf, bubbleRect.bottom - 1.5 * scale)
      ..close();

    return _png(width, height, yogunluk, (canvas) {
      canvas.drawShadow(Path()..addRRect(bubble),
          Colors.black.withValues(alpha: 0.22), isSelected ? 4 : 2.5, true);

      final fill = Paint()..color = palette.background;
      final border = Paint()
        ..color = palette.border
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.5;
      canvas
        ..drawPath(tipPath, fill)
        ..drawPath(tipPath, border)
        ..drawRRect(bubble, fill)
        ..drawRRect(bubble, border);
      if (isSelected) {
        canvas.drawRRect(
          bubble.inflate(1.5),
          Paint()
            ..color = Colors.white
            ..style = PaintingStyle.stroke
            ..strokeWidth = 1.5,
        );
      }

      _drawCenteredText(
        canvas: canvas,
        text: text,
        color: palette.foreground,
        maxWidth: bubbleRect.width - 6 * scale,
        center: bubbleRect.center,
        startFontSize: (compact ? 13 : 15) * scale,
        minFontSize: 12,
      );
    });
  }

  static Future<Uint8List> _drawClusterMarker({
    required int count,
    required double yogunluk,
  }) {
    const width = 62.0;
    const height = 50.0;
    const siyah = Color(0xFF111111);
    final bubble = RRect.fromRectAndRadius(
        const Rect.fromLTWH(3, 3, 56, 36), const Radius.circular(10));

    return _png(width, height, yogunluk, (canvas) {
      canvas
        ..drawShadow(Path()..addRRect(bubble),
            Colors.black.withValues(alpha: 0.22), 3, true)
        ..drawRRect(bubble, Paint()..color = Colors.white)
        ..drawRRect(
            bubble,
            Paint()
              ..color = siyah
              ..style = PaintingStyle.stroke
              ..strokeWidth = 1.5)
        ..drawPath(
            Path()
              ..moveTo(width / 2 - 5, 39)
              ..lineTo(width / 2, 47)
              ..lineTo(width / 2 + 5, 39)
              ..close(),
            Paint()..color = siyah);
      _drawCenteredText(
        canvas: canvas,
        text: count > 999 ? '999+' : count.toString(),
        color: siyah,
        maxWidth: 50,
        center: const Offset(width / 2, 15),
        startFontSize: 16,
        minFontSize: 12,
      );
      _drawCenteredText(
        canvas: canvas,
        text: 'istasyon',
        color: siyah,
        maxWidth: 50,
        center: const Offset(width / 2, 30),
        startFontSize: 11,
        minFontSize: 9,
      );
    });
  }

  /// [ciz]'in dp ile çizdiğini [yogunluk] katı pikselde PNG yapar.
  static Future<Uint8List> _png(double width, double height, double yogunluk,
      void Function(Canvas canvas) ciz) async {
    final recorder = ui.PictureRecorder();
    ciz(Canvas(recorder)..scale(yogunluk));
    final picture = recorder.endRecording();
    final image = await picture.toImage(
        (width * yogunluk).ceil(), (height * yogunluk).ceil());
    // Resmin belleği çöp toplayıcıyı beklemesin.
    picture.dispose();
    try {
      final bytes = await image.toByteData(format: ui.ImageByteFormat.png);
      return bytes!.buffer.asUint8List();
    } finally {
      image.dispose();
    }
  }

  static void _drawCenteredText({
    required Canvas canvas,
    required String text,
    required Color color,
    required double maxWidth,
    required Offset center,
    required double startFontSize,
    required double minFontSize,
  }) {
    var fontSize = startFontSize;
    late TextPainter painter;

    while (true) {
      painter = TextPainter(
        text: TextSpan(
          text: text,
          style: TextStyle(
            color: color,
            fontSize: fontSize,
            fontWeight: FontWeight.w900,
            height: 1,
          ),
        ),
        maxLines: 1,
        textDirection: TextDirection.ltr,
      )..layout(maxWidth: maxWidth);

      if (!painter.didExceedMaxLines || fontSize <= minFontSize) break;
      painter.dispose();
      fontSize -= 1;
    }

    painter.paint(
      canvas,
      Offset(center.dx - painter.width / 2, center.dy - painter.height / 2),
    );
    painter.dispose();
  }
}

class _MarkerPalette {
  final Color background;
  final Color foreground;
  final Color border;

  const _MarkerPalette({
    required this.background,
    required this.foreground,
    required this.border,
  });

  /// Marker'ı geri çeker: marka rengi tanınmaya devam eder ama dikkat çekmez.
  /// Renkleri gri tonuna doğru harmanlar; opaklık düşürmek yerine harmanlamak
  /// gerekiyor çünkü marker haritanın üstüne PNG olarak basılıyor ve şeffaf
  /// piksel zeminle karışıp okunaksız hale geliyordu.
  _MarkerPalette dimmed() => _MarkerPalette(
        background: Color.lerp(background, const Color(0xFF9CA3AF), 0.55)!,
        foreground: Color.lerp(foreground, const Color(0xFF6B7280), 0.35)!,
        border: Color.lerp(border, const Color(0xFF9CA3AF), 0.55)!,
      );
}
