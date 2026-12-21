import 'package:flutter/material.dart';

import 'pano.dart';

/// Eski (1.0.x) ekranların renkleri. Tema artık Pano'dan (pano.dart) gelir;
/// ekranlar yeniden kuruldukça (F4) `context.pano`'ya geçer ve bu sınıf silinir.
/// Yeni kodda kullanılmaz.
abstract final class FulColors {
  // --- Marka Rengi ---
  static const primary = Color(0xFF0D9488); // Derin Teal
  static const primaryDark = Color(0xFF0A7167);
  static const primaryLight = Color(0xFF14B8A6);

  // --- Sıralama Renkleri ---
  static const logical = Color(0xFF0D9488); // En mantıklı → Derin Teal
  static const cheapest = Color(0xFF3B82F6); // En ucuz → Mavi
  static const nearest = Color(0xFFF59E0B); // En yakın → Amber

  // --- Fiyat Durumu ---
  static const priceFresh = Color(0xFF22C55E); // Taze fiyat
  static const priceStale = Color(0xFFF59E0B); // Eski fiyat
  static const priceUnknown = Color(0xFF9CA3AF); // Bilinmiyor

  // --- Light Tema ---
  static const lightBackground = Color(0xFFF8FAFC);
  static const lightSurface = Color(0xFFFFFFFF);
  static const lightCard = Color(0xFFF1F5F9);
  static const lightBorder = Color(0xFFE2E8F0);
  static const lightText = Color(0xFF0F172A);
  static const lightTextMuted = Color(0xFF64748B);

  // --- Dark Tema ---
  static const darkBackground = Color(0xFF0B0F19);
  static const darkSurface = Color(0xFF141925);
  static const darkCard = Color(0xFF1E2535);
  static const darkBorder = Color(0xFF2A3348);
  static const darkText = Color(0xFFF1F5F9);
  static const darkTextMuted = Color(0xFF94A3B8);

  // --- Marka Renkleri ---
  static const shell = Color(0xFFFFCC00);
  static const shellRed = Color(0xFFD6001C);
  static const opet = Color(0xFF004797);
  static const petrolOfisi = Color(0xFFE30613);
  static const bp = Color(0xFF009B3A);
  static const totalEnergies = Color(0xFF005BBB);
  static const tp = Color(0xFF00A3A3);
  static const aytemiz = Color(0xFFFF7A00);

  // --- Semantik ---
  static const success = Color(0xFF22C55E);
  static const danger = Color(0xFFEF4444);
  static const warning = Color(0xFFF59E0B);
  static const info = Color(0xFF3B82F6);
}

/// Eski çağrılar için köprü: tema ve harita stilleri Pano'dan gelir.
abstract final class FulTheme {
  static ThemeData light() => PanoTema.acik();

  static ThemeData dark() => PanoTema.koyu();

  static String get darkMapStyle => PanoTema.haritaStili(PanoRenkleri.koyu, koyu: true);

  static String get lightMapStyle => PanoTema.haritaStili(PanoRenkleri.acik, koyu: false);
}

/// Marka rengi yardımcısı
Color brandColorFor(String brand) {
  switch (brand.trim()) {
    case 'Shell':
      return FulColors.shell;
    case 'Opet':
      return FulColors.opet;
    case 'Petrol Ofisi':
      return FulColors.petrolOfisi;
    case 'BP':
      return FulColors.bp;
    case 'TotalEnergies':
      return FulColors.totalEnergies;
    case 'Türkiye Petrolleri':
    case 'TP':
      return FulColors.tp;
    case 'Aytemiz':
      return FulColors.aytemiz;
    default:
      return FulColors.primary;
  }
}
