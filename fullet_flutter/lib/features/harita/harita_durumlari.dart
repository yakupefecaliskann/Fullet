import 'package:flutter/material.dart';

import '../../theme/pano.dart';
import '../../utils/brand_utils.dart';
import '../../utils/turkce_bicim.dart';
import 'harita_konumu.dart';

/// Durum şeridinin metni; öncelik veri hatası, sürüş hatası, sonra konum.
/// Gösterilecek bir şey yoksa `null`.
String? haritaDurumMesaji({
  required String? stationLoadError,
  required String? drivingError,
  required KonumDurumu locationState,
}) {
  if (stationLoadError != null) return stationLoadError;
  if (drivingError != null) return drivingError;
  switch (locationState) {
    case KonumDurumu.serviceOff:
      return 'Telefonun konumu kapalı. Haritayı kaydırarak istasyon arayabilirsin.';
    case KonumDurumu.denied:
      return 'Konum izni yok. Haritayı kaydırarak istasyon arayabilirsin.';
    case KonumDurumu.bulunamadi:
      return 'Konumun bulunamadı. Haritayı kaydırarak istasyon arayabilirsin.';
    case KonumDurumu.checking:
    case KonumDurumu.precise:
    case KonumDurumu.fallback:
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
    final pano = context.pano;
    return Card(
      margin: const EdgeInsets.symmetric(horizontal: PanoOlcu.kenar),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 4),
        child: ConstrainedBox(
          constraints: const BoxConstraints(minHeight: 40),
          child: Row(
            children: [
              Icon(isError ? Icons.cloud_off : Icons.location_off_outlined,
                  size: 20, color: isError ? pano.hata : pano.soluk),
              const SizedBox(width: 10),
              Expanded(
                child: Text(message,
                    style: Theme.of(context).textTheme.bodyMedium),
              ),
              if (isError)
                TextButton(
                    onPressed: onRetry, child: const Text('Tekrar dene')),
            ],
          ),
        ),
      ),
    );
  }
}

/// İstasyonlar yüklenirken üst panelin altında görünen ince çizgi.
class IstasyonYuklemeCizgisi extends StatelessWidget {
  const IstasyonYuklemeCizgisi({super.key});

  @override
  Widget build(BuildContext context) {
    return const Center(
      child: SizedBox(width: 120, child: LinearProgressIndicator(minHeight: 3)),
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
    final fuelText = yakitAdi(selectedFuel);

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
            ? '$selectedBrandText fiyat kaynağı şu anda yayında değil, bu yüzden hiçbir bölgede gösterilemiyor. Filtreyi temizleyip diğer markaları görebilirsin.'
            : hasBrandFilter
                ? '$selectedBrandText için $fuelText fiyatı bu harita alanında görünmüyor. Haritayı kaydırarak farklı bölgede ara veya filtreyi temizle.'
                : '$fuelText için doğrulanmış fiyat verisi görünmüyor.';
    final actionLabel = hasError
        ? 'Tekrar dene'
        : hasBrandFilter
            ? 'Filtreyi temizle'
            : null;

    final yazilar = Theme.of(context).textTheme;
    return Center(
      child: Card(
        child: Padding(
          padding: const EdgeInsets.all(PanoOlcu.kenar),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(title,
                  textAlign: TextAlign.center, style: yazilar.titleMedium),
              const SizedBox(height: 4),
              Text(description,
                  textAlign: TextAlign.center, style: yazilar.bodyMedium),
              if (actionLabel != null) ...[
                const SizedBox(height: 12),
                FilledButton(
                  onPressed: hasError ? onRetry : onClearFilters,
                  child: Text(actionLabel),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}
