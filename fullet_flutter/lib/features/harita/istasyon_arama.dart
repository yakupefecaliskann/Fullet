import 'dart:async';

import 'package:flutter/material.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

import '../../models/station.dart';
import '../../theme/ful_theme.dart';
import '../../utils/station_search.dart';
import 'istasyon_arama_sonucu.dart';

/// Haritanın üst çubuğundaki aramadan açılan alt sayfa: istasyonu adıyla,
/// markasıyla, iliyle ya da seçili yakıtın fiyatına göre bulur. Tüm aktif
/// istasyonlarda arar, haritada o an yüklü olanlarla sınırlı değildir.
class IstasyonAramaSayfasi extends StatefulWidget {
  final Future<List<Station>> stationsFuture;
  final LatLng location;
  final String selectedFuel;
  final Set<String> selectedBrands;
  final Set<String> favoriteStationIds;
  final List<String> recentStationIds;
  final bool isDark;
  final ValueChanged<String> onSearchSubmitted;
  final ValueChanged<Station> onStationSelected;

  const IstasyonAramaSayfasi({
    super.key,
    required this.stationsFuture,
    required this.location,
    required this.selectedFuel,
    required this.selectedBrands,
    required this.favoriteStationIds,
    required this.recentStationIds,
    this.isDark = false,
    required this.onSearchSubmitted,
    required this.onStationSelected,
  });

  @override
  State<IstasyonAramaSayfasi> createState() => _IstasyonAramaSayfasiState();
}

enum _AramaKipi { arama, fiyataGore }

class _IstasyonAramaSayfasiState extends State<IstasyonAramaSayfasi> {
  final TextEditingController _controller = TextEditingController();
  String _query = '';
  Timer? _debounce;
  _AramaKipi _mode = _AramaKipi.arama;

  @override
  void dispose() {
    _controller.dispose();
    _debounce?.cancel();
    super.dispose();
  }

  void _onSearch(String value) {
    _debounce?.cancel();
    _debounce = Timer(const Duration(milliseconds: 250), () {
      if (mounted) setState(() => _query = value);
      final query = value.trim();
      if (query.length >= 2) widget.onSearchSubmitted(query);
    });
  }

  @override
  Widget build(BuildContext context) {
    // `isDark` haritanın temasından geliyor. F2'den beri tema tercihi
    // `MaterialApp.themeMode`'da olduğu için bu değer
    // `Theme.of(context).brightness` ile aynı; parametre 1.0.x'ten kalma.
    final isDark = widget.isDark;
    final bottomInset = MediaQuery.of(context).viewInsets.bottom;
    return Padding(
      padding: EdgeInsets.only(bottom: bottomInset),
      child: Container(
        height: (MediaQuery.of(context).size.height * 0.88) - bottomInset,
        padding: const EdgeInsets.fromLTRB(18, 14, 18, 18),
        decoration: BoxDecoration(
          color: isDark ? FulColors.darkSurface : const Color(0xFFF9FAFB),
          borderRadius: const BorderRadius.only(
            topLeft: Radius.circular(26),
            topRight: Radius.circular(26),
          ),
        ),
        child: Column(
          children: [
            // Drag handle
            Center(
              child: Container(
                width: 44,
                height: 5,
                margin: const EdgeInsets.only(bottom: 16),
                decoration: BoxDecoration(
                  color:
                      isDark ? FulColors.darkBorder : const Color(0xFFD1D5DB),
                  borderRadius: BorderRadius.circular(999),
                ),
              ),
            ),
            Row(
              children: [
                Expanded(
                  child: Container(
                    decoration: BoxDecoration(
                      color: isDark ? FulColors.darkCard : Colors.white,
                      borderRadius: BorderRadius.circular(16),
                      border: Border.all(
                        color: isDark
                            ? FulColors.darkBorder
                            : const Color(0xFFE5E7EB),
                      ),
                    ),
                    child: TextField(
                      controller: _controller,
                      autofocus: true,
                      textInputAction: TextInputAction.search,
                      onChanged: _onSearch,
                      style: TextStyle(
                        fontFamily: 'Outfit',
                        color:
                            isDark ? FulColors.darkText : FulColors.lightText,
                        fontWeight: FontWeight.w600,
                      ),
                      decoration: InputDecoration(
                        hintText: 'İstasyon, marka, il veya ilçe ara...',
                        hintStyle: TextStyle(
                          fontFamily: 'Outfit',
                          color: isDark
                              ? FulColors.darkTextMuted
                              : FulColors.lightTextMuted,
                          fontWeight: FontWeight.w500,
                        ),
                        prefixIcon: Icon(
                          Icons.search_rounded,
                          color: isDark
                              ? FulColors.darkTextMuted
                              : FulColors.lightTextMuted,
                        ),
                        border: InputBorder.none,
                        contentPadding: const EdgeInsets.symmetric(
                            horizontal: 14, vertical: 14),
                      ),
                    ),
                  ),
                ),
                const SizedBox(width: 10),
                GestureDetector(
                  onTap: () => Navigator.pop(context),
                  child: Container(
                    width: 44,
                    height: 44,
                    decoration: BoxDecoration(
                      color: isDark ? FulColors.darkCard : Colors.white,
                      borderRadius: BorderRadius.circular(16),
                      border: Border.all(
                        color: isDark
                            ? FulColors.darkBorder
                            : const Color(0xFFE5E7EB),
                      ),
                    ),
                    child: Icon(
                      Icons.close_rounded,
                      color: isDark ? FulColors.darkText : FulColors.lightText,
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 10),
            Row(
              children: [
                Expanded(
                  child: _AramaKipiCipi(
                    label: 'Ara',
                    icon: Icons.search_rounded,
                    selected: _mode == _AramaKipi.arama,
                    isDark: isDark,
                    onTap: () => setState(() => _mode = _AramaKipi.arama),
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: _AramaKipiCipi(
                    label: 'Fiyata Göre',
                    icon: Icons.sort_rounded,
                    selected: _mode == _AramaKipi.fiyataGore,
                    isDark: isDark,
                    onTap: () => setState(() => _mode = _AramaKipi.fiyataGore),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            Expanded(
              child: FutureBuilder<List<Station>>(
                future: widget.stationsFuture,
                builder: (context, snapshot) {
                  if (snapshot.connectionState != ConnectionState.done) {
                    return const Center(
                      child:
                          CircularProgressIndicator(color: FulColors.primary),
                    );
                  }
                  final stations = snapshot.data ?? const <Station>[];
                  // Kullanıcı henüz bir şey yazmadıysa prompt göster (flicker engeli)
                  if (_mode == _AramaKipi.arama && _query.isEmpty) {
                    return Center(
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Icon(Icons.search_rounded,
                              size: 48,
                              color: isDark
                                  ? FulColors.darkTextMuted
                                  : const Color(0xFFD1D5DB)),
                          const SizedBox(height: 12),
                          Text(
                            'Arama yapın',
                            style: TextStyle(
                              fontFamily: 'Outfit',
                              fontWeight: FontWeight.w800,
                              fontSize: 17,
                              color: isDark
                                  ? FulColors.darkText
                                  : FulColors.lightText,
                            ),
                          ),
                          const SizedBox(height: 6),
                          Text(
                            'İstasyon adı, marka, il veya ilçe girin',
                            style: TextStyle(
                              fontFamily: 'Outfit',
                              fontSize: 13,
                              color: isDark
                                  ? FulColors.darkTextMuted
                                  : FulColors.lightTextMuted,
                            ),
                          ),
                        ],
                      ),
                    );
                  }
                  final results = _mode == _AramaKipi.fiyataGore
                      ? _priceSortedResults(stations)
                      : _searchResults(stations);
                  if (results.isEmpty) {
                    final message = _mode == _AramaKipi.fiyataGore
                        ? 'Bu bölgede fiyat bilgisi olan istasyon yok'
                        : '"$_query" için sonuç bulunamadı';
                    return Center(
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Icon(Icons.search_off_rounded,
                              size: 40,
                              color: isDark
                                  ? FulColors.darkTextMuted
                                  : const Color(0xFFD1D5DB)),
                          const SizedBox(height: 10),
                          Text(
                            message,
                            style: TextStyle(
                              fontFamily: 'Outfit',
                              fontWeight: FontWeight.w700,
                              fontSize: 14,
                              color: isDark
                                  ? FulColors.darkTextMuted
                                  : const Color(0xFF6B7280),
                            ),
                          ),
                        ],
                      ),
                    );
                  }
                  return ListView.separated(
                    itemCount: results.length,
                    separatorBuilder: (_, __) => const SizedBox(height: 8),
                    itemBuilder: (context, index) {
                      final station = results[index].station;
                      return IstasyonAramaSonucu(
                        station: station,
                        selectedFuel: widget.selectedFuel,
                        distanceKm: results[index].distanceKm,
                        isFavorite: results[index].isFavorite,
                        isRecent: results[index].isRecent,
                        onTap: () {
                          Navigator.pop(context);
                          widget.onStationSelected(station);
                        },
                      );
                    },
                  );
                },
              ),
            ),
          ],
        ),
      ),
    );
  }

  /// Sıralama/kırpma mantığı `utils/station_search.dart` içinde saf bir
  /// fonksiyona taşındı; M1 regresyon testi oraya yazıldı
  /// (`test/station_search_test.dart`).
  List<StationSearchResult> _searchResults(List<Station> stations) {
    return rankStationSearchResults(
      stations: stations,
      query: _query,
      selectedBrands: widget.selectedBrands,
      favoriteStationIds: widget.favoriteStationIds,
      recentStationIds: widget.recentStationIds,
      latitude: widget.location.latitude,
      longitude: widget.location.longitude,
    );
  }

  List<StationSearchResult> _priceSortedResults(List<Station> stations) {
    return rankStationsByPrice(
      stations: stations,
      selectedFuel: widget.selectedFuel,
      selectedBrands: widget.selectedBrands,
      favoriteStationIds: widget.favoriteStationIds,
      recentStationIds: widget.recentStationIds,
      latitude: widget.location.latitude,
      longitude: widget.location.longitude,
    );
  }
}

class _AramaKipiCipi extends StatelessWidget {
  final String label;
  final IconData icon;
  final bool selected;
  final bool isDark;
  final VoidCallback onTap;

  const _AramaKipiCipi({
    required this.label,
    required this.icon,
    required this.selected,
    required this.isDark,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    final unselectedBg = isDark ? FulColors.darkCard : Colors.white;
    const selectedFg = Colors.white;
    final unselectedFg = isDark ? FulColors.darkText : FulColors.lightText;
    return GestureDetector(
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 10),
        decoration: BoxDecoration(
          color: selected ? FulColors.primary : unselectedBg,
          borderRadius: BorderRadius.circular(12),
          border: Border.all(
            color: selected
                ? Colors.transparent
                : (isDark ? FulColors.darkBorder : const Color(0xFFE5E7EB)),
          ),
        ),
        child: Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(icon, size: 16, color: selected ? selectedFg : unselectedFg),
            const SizedBox(width: 6),
            Text(
              label,
              style: TextStyle(
                fontFamily: 'Outfit',
                fontWeight: FontWeight.w700,
                fontSize: 13,
                color: selected ? selectedFg : unselectedFg,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
