import 'package:flutter/material.dart';

import '../../theme/ful_theme.dart';
import '../../utils/brand_utils.dart';
import 'harita_konumu.dart';

/// Durum şeridinin metni; öncelik veri hatası, sürüş hatası, sonra konum.
/// Gösterilecek bir şey yoksa `null`. `fallback` sessiz geçer; konum hiç
/// bulunamayıp harita Türkiye geneline düştüğünde de `fallback` döner ve
/// şerit çıkmaz (1.0.x davranışı).
String? haritaDurumMesaji({
  required String? stationLoadError,
  required String? drivingError,
  required KonumDurumu locationState,
}) {
  if (stationLoadError != null) return stationLoadError;
  if (drivingError != null) return drivingError;
  switch (locationState) {
    case KonumDurumu.serviceOff:
      return 'Konum servisi kapalı — haritayı kaydırarak istasyon ara.';
    case KonumDurumu.denied:
      return 'Konum izni verilmedi — haritayı kaydırarak istasyon ara.';
    case KonumDurumu.fallback:
      return null;
    case KonumDurumu.checking:
    case KonumDurumu.precise:
      return null;
  }
}

/// Üst paneldeki durum şeridi: konum izni ya da servis kapalıyken bilgi,
/// veri veya canlı konum alınamazken hata. Hatada "Tekrar dene" görünür.
class HaritaDurumSeridi extends StatelessWidget {
  final String message;
  final bool isError;
  final VoidCallback onRetry;

  const HaritaDurumSeridi({
    super.key,
    required this.message,
    required this.isError,
    required this.onRetry,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      margin: const EdgeInsets.symmetric(horizontal: 22),
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 9),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: 0.94),
        borderRadius: BorderRadius.circular(18),
        border: Border.all(
          color: isError ? const Color(0xFFFECACA) : const Color(0xFFE5E7EB),
        ),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(alpha: 0.10),
            offset: const Offset(0, 4),
            blurRadius: 12,
          ),
        ],
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(
            isError ? Icons.cloud_off_rounded : Icons.location_off_rounded,
            size: 16,
            color: isError ? const Color(0xFFDC2626) : const Color(0xFF6B7280),
          ),
          const SizedBox(width: 8),
          Flexible(
            child: Text(
              message,
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(
                color: Color(0xFF374151),
                fontSize: 12,
                fontWeight: FontWeight.w800,
              ),
            ),
          ),
          if (isError) ...[
            const SizedBox(width: 10),
            GestureDetector(
              onTap: onRetry,
              child: const Text(
                'Tekrar dene',
                style: TextStyle(
                  color: Color(0xFFFF5A5F),
                  fontSize: 12,
                  fontWeight: FontWeight.w900,
                ),
              ),
            ),
          ],
        ],
      ),
    );
  }
}

/// İstasyonlar yüklenirken üst panelin altında görünen ince çizgi.
class IstasyonYuklemeCizgisi extends StatelessWidget {
  const IstasyonYuklemeCizgisi({super.key});

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Container(
        width: 120,
        height: 3,
        clipBehavior: Clip.hardEdge,
        decoration: BoxDecoration(
          color: Colors.white.withValues(alpha: 0.3),
          borderRadius: BorderRadius.circular(999),
        ),
        child: const LinearProgressIndicator(
          backgroundColor: Colors.transparent,
          color: FulColors.primary,
        ),
      ),
    );
  }
}

/// Haritada çizilecek istasyon kalmadığında ortadaki kart. Metin nedene göre
/// değişir: veri hatası, kaynağı kapalı marka, bu bölgede olmayan marka ya da
/// fiyatı olmayan bölge.
class BosHaritaKarti extends StatelessWidget {
  final bool hasError;
  final Set<String> selectedBrands;
  final Set<String>? availableBrandKeys;
  final String selectedFuel;
  final VoidCallback onRetry;
  final VoidCallback onClearFilters;

  const BosHaritaKarti({
    super.key,
    required this.hasError,
    required this.selectedBrands,
    required this.availableBrandKeys,
    required this.selectedFuel,
    required this.onRetry,
    required this.onClearFilters,
  });

  @override
  Widget build(BuildContext context) {
    final hasBrandFilter = selectedBrands.isNotEmpty;
    final selectedBrandText = brandFilterSummary(selectedBrands);
    final fuelText = selectedFuel == 'Kursunsuz 95' ? 'Benzin' : selectedFuel;

    // Seçili markaların TAMAMI karanlıksa "haritayı kaydır" demek yalan olur:
    // kaydırmak hiçbir şey bulamaz. Kısmen karanlıksa kaydırma hâlâ anlamlı,
    // o yüzden ayrımı `every` ile yapıyoruz, `any` ile değil.
    final darkBrands =
        unavailableBrandsAmong(selectedBrands, availableBrandKeys);
    final allSelectedBrandsDark =
        hasBrandFilter && darkBrands.length == selectedBrands.length;

    final title = hasError
        ? 'Veri alınamadı'
        : allSelectedBrandsDark
            ? '$selectedBrandText şu anda güncellenemiyor'
            : hasBrandFilter
                ? 'Bu bölgede $selectedBrandText yok'
                : 'Bu bölgede fiyat bulunamadı';
    final description = hasError
        ? 'Bağlantıyı kontrol edip tekrar deneyebilirsin.'
        : allSelectedBrandsDark
            ? '$selectedBrandText fiyat kaynağı şu anda yayında değil, bu yüzden hiçbir bölgede gösterilemiyor. Haritayı kaydırmak sonucu değiştirmez — filtreyi temizleyip diğer markaları görebilirsin.'
            : hasBrandFilter
                ? '$selectedBrandText için $fuelText fiyatı bu harita alanında görünmüyor. Haritayı kaydırarak farklı bölgede ara veya filtreyi temizle.'
                : '$fuelText için doğrulanmış fiyat verisi görünmüyor.';
    final actionLabel = hasError
        ? 'Tekrar dene'
        : hasBrandFilter
            ? 'Filtreyi temizle'
            : null;

    return Center(
      child: Container(
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          color: Colors.white.withValues(alpha: 0.95),
          borderRadius: BorderRadius.circular(22),
          border: Border.all(color: const Color(0xFFE5E7EB)),
          boxShadow: [
            BoxShadow(
              color: Colors.black.withValues(alpha: 0.14),
              offset: const Offset(0, 8),
              blurRadius: 18,
            ),
          ],
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              hasError
                  ? Icons.cloud_off_rounded
                  : Icons.local_gas_station_outlined,
              color:
                  hasError ? const Color(0xFFDC2626) : const Color(0xFF6B7280),
              size: 28,
            ),
            const SizedBox(height: 8),
            Text(
              title,
              textAlign: TextAlign.center,
              style: const TextStyle(
                color: Color(0xFF111827),
                fontWeight: FontWeight.w900,
                fontSize: 15,
              ),
            ),
            const SizedBox(height: 4),
            Text(
              description,
              textAlign: TextAlign.center,
              style: const TextStyle(
                color: Color(0xFF6B7280),
                fontWeight: FontWeight.w700,
                fontSize: 12,
                height: 1.35,
              ),
            ),
            if (actionLabel != null) ...[
              const SizedBox(height: 12),
              GestureDetector(
                onTap: hasError ? onRetry : onClearFilters,
                child: Container(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 14, vertical: 9),
                  decoration: BoxDecoration(
                    color: const Color(0xFFFF5A5F),
                    borderRadius: BorderRadius.circular(999),
                  ),
                  child: Text(
                    actionLabel,
                    style: const TextStyle(
                      color: Colors.white,
                      fontWeight: FontWeight.w900,
                      fontSize: 12,
                    ),
                  ),
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}
