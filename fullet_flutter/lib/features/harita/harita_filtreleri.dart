import 'package:flutter/material.dart';

import '../../theme/ful_theme.dart';
import '../../utils/brand_utils.dart';

/// Haritanın üstündeki yakıt seçimi: Benzin, Motorin, LPG. Çip etiketi
/// kısa ad, [onFuelSelected]'a giden değer ise tercihlerdeki yakıt anahtarı.
class YakitSecimCubugu extends StatelessWidget {
  final String selectedFuel;
  final bool isDark;
  final ValueChanged<String> onFuelSelected;

  const YakitSecimCubugu({
    super.key,
    required this.selectedFuel,
    required this.isDark,
    required this.onFuelSelected,
  });

  @override
  Widget build(BuildContext context) {
    const fuels = [
      ('Benzin', 'Kursunsuz 95'),
      ('Motorin', 'Motorin'),
      ('LPG', 'LPG'),
      // 'Şarj' (Elektrik) çipi 1.0.6'da kaldırıldı: hiçbir bot şarj fiyatı
      // toplamıyor ve backend_health_check Elektrik satırını geçersiz sayıyor.
      // Çip her zaman boş harita döndürüyordu (24 Kasım 2026 denetimi).
    ];

    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 16),
      child: Row(
        children: fuels.map((fuel) {
          final (label, fuelKey) = fuel;
          final isSelected = selectedFuel == fuelKey;
          return Expanded(
            child: GestureDetector(
              onTap: () => onFuelSelected(fuelKey),
              child: AnimatedContainer(
                duration: const Duration(milliseconds: 180),
                margin: const EdgeInsets.symmetric(horizontal: 4),
                padding: const EdgeInsets.symmetric(vertical: 8),
                decoration: BoxDecoration(
                  color: isSelected
                      ? FulColors.primary
                      : (isDark
                          ? FulColors.darkSurface.withValues(alpha: 0.95)
                          : Colors.white.withValues(alpha: 0.95)),
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(
                    color: isSelected
                        ? FulColors.primary
                        : (isDark
                            ? FulColors.darkBorder
                            : FulColors.lightBorder),
                    width: 1.2,
                  ),
                  boxShadow: isSelected
                      ? [
                          BoxShadow(
                            color: FulColors.primary.withValues(alpha: 0.4),
                            blurRadius: 8,
                            offset: const Offset(0, 2),
                          )
                        ]
                      : [
                          BoxShadow(
                            color: Colors.black.withValues(alpha: 0.04),
                            blurRadius: 4,
                            offset: const Offset(0, 2),
                          )
                        ],
                ),
                child: Center(
                  child: Text(
                    label,
                    style: TextStyle(
                      fontFamily: 'Outfit',
                      fontSize: 12,
                      fontWeight:
                          isSelected ? FontWeight.w800 : FontWeight.w600,
                      color: isSelected
                          ? Colors.white
                          : (isDark ? FulColors.darkText : FulColors.lightText),
                      letterSpacing: -0.3,
                    ),
                  ),
                ),
              ),
            ),
          );
        }).toList(),
      ),
    );
  }
}

/// Yatay kayan marka filtresi: "Tümü" ve her marka için bir çip. Birden çok
/// marka seçilebilir; verisi olmayan marka soluk görünür.
class MarkaFiltreCubugu extends StatelessWidget {
  final Set<String> selectedBrands;

  /// Ülke genelinde şu anda verisi olan markalar; `null` bilinmiyor demek ve
  /// o durumda hiçbir çip soluklaşmaz.
  final Set<String>? availableBrandKeys;
  final bool isDark;
  final VoidCallback onClear;
  final ValueChanged<String> onToggle;

  const MarkaFiltreCubugu({
    super.key,
    required this.selectedBrands,
    required this.availableBrandKeys,
    required this.isDark,
    required this.onClear,
    required this.onToggle,
  });

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      height: 36,
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
        padding: const EdgeInsets.symmetric(horizontal: 16),
        itemCount: brandOptions.length + 1,
        separatorBuilder: (_, __) => const SizedBox(width: 7),
        itemBuilder: (context, index) {
          if (index == 0) {
            return _MarkaCipi(
              label: 'Tümü',
              isSelected: selectedBrands.isEmpty,
              isDark: isDark,
              onTap: onClear,
            );
          }
          final brand = brandOptions[index - 1];
          return _MarkaCipi(
            label: brand.displayLabel,
            isSelected: selectedBrands.contains(brand.key),
            isDark: isDark,
            isUnavailable:
                isBrandDataUnavailable(brand.key, availableBrandKeys),
            onTap: () => onToggle(brand.key),
          );
        },
      ),
    );
  }
}

class _MarkaCipi extends StatelessWidget {
  final String label;
  final bool isSelected;
  final bool isDark;
  final VoidCallback onTap;

  /// Markanın şu anda hiç verisi yok. Çip GİZLENMİYOR, soluklaştırılıyor:
  /// gizlemek "Shell nereye gitti?" sorusunu cevapsız bırakır, soluk çip ise
  /// durumu dokunmadan önce anlatır. Dokunulduğunda sebep SnackBar'da söylenir
  /// ve filtre uygulanmaz (bkz. harita ekranındaki `_toggleBrandFilter`).
  final bool isUnavailable;

  const _MarkaCipi({
    required this.label,
    required this.isSelected,
    required this.isDark,
    required this.onTap,
    this.isUnavailable = false,
  });

  @override
  Widget build(BuildContext context) {
    final baseTextColor = isSelected
        ? Colors.white
        : (isDark ? FulColors.darkText : FulColors.lightText);
    // Soluk ama okunur: 0.38 Material'in "disabled" opaklığı ve her iki temada
    // kontrast eşiğini geçiyor. Tamamen devre dışı bir görünüm vermiyoruz
    // çünkü çip HÂLÂ dokunulabilir — dokunmak açıklamayı getiriyor.
    final textColor =
        isUnavailable ? baseTextColor.withValues(alpha: 0.38) : baseTextColor;
    final border = isSelected
        ? FulColors.primary
        : (isDark ? FulColors.darkBorder : FulColors.lightBorder)
            .withValues(alpha: isUnavailable ? 0.45 : 1.0);

    // Soluklaştırma GÖRSEL bir sinyal; ekran okuyucu kullanan biri için hiçbir
    // anlam taşımaz. Durum bu yüzden ayrıca sözle söyleniyor.
    return Semantics(
      button: true,
      selected: isSelected,
      label: isUnavailable ? '$label, şu anda veri yok' : label,
      excludeSemantics: true,
      child: GestureDetector(
        onTap: onTap,
        child: AnimatedContainer(
          duration: const Duration(milliseconds: 180),
          padding: const EdgeInsets.symmetric(horizontal: 12),
          alignment: Alignment.center,
          decoration: BoxDecoration(
            color: isSelected
                ? FulColors.primary
                : (isDark
                    ? FulColors.darkSurface.withValues(alpha: 0.94)
                    : Colors.white.withValues(alpha: 0.94)),
            borderRadius: BorderRadius.circular(999),
            border: Border.all(color: border, width: 1.1),
            boxShadow: [
              BoxShadow(
                color: Colors.black.withValues(alpha: 0.05),
                blurRadius: 5,
                offset: const Offset(0, 2),
              ),
            ],
          ),
          child: Text(
            label,
            style: TextStyle(
              fontFamily: 'Outfit',
              fontSize: 12,
              fontWeight: FontWeight.w800,
              color: textColor,
            ),
          ),
        ),
      ),
    );
  }
}
