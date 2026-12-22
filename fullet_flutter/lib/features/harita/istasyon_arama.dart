import 'dart:async';

import 'package:flutter/material.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

import '../../models/station.dart';
import '../../theme/pano.dart';
import '../../utils/station_search.dart';
import 'istasyon_arama_sonucu.dart';

/// Aramayı alt sayfada açar.
Future<void> istasyonAramasiniAc(
        BuildContext context, IstasyonAramaSayfasi sayfa) =>
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      builder: (_) => sayfa,
    );

/// Haritadaki arama: bütün etkin istasyonlarda ad, marka ve yere göre arar.
/// Henüz yazılmadıysa favoriler ve son bakılanlar listelenir.
class IstasyonAramaSayfasi extends StatefulWidget {
  final Future<List<Station>> Function() istasyonlariGetir;

  /// Kullanıcının konumu; bilinmiyorsa `null`, uzaklık gösterilmez.
  final LatLng? location;
  final String selectedFuel;
  final Set<String> selectedBrands;
  final Set<String> favoriteStationIds;
  final List<String> recentStationIds;
  final VoidCallback onSearchSubmitted;
  final ValueChanged<Station> onStationSelected;

  const IstasyonAramaSayfasi({
    super.key,
    required this.istasyonlariGetir,
    required this.location,
    required this.selectedFuel,
    required this.selectedBrands,
    required this.favoriteStationIds,
    required this.recentStationIds,
    required this.onSearchSubmitted,
    required this.onStationSelected,
  });

  @override
  State<IstasyonAramaSayfasi> createState() => _IstasyonAramaSayfasiState();
}

class _IstasyonAramaSayfasiState extends State<IstasyonAramaSayfasi> {
  final TextEditingController _controller = TextEditingController();
  String _query = '';
  Timer? _debounce;
  late Future<List<Station>> _istasyonlar = widget.istasyonlariGetir();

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
      if (value.trim().length >= 2) widget.onSearchSubmitted();
    });
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: FractionallySizedBox(
        heightFactor: 0.9,
        child: Padding(
          padding: const EdgeInsets.all(PanoOlcu.kenar),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Row(
                children: [
                  Expanded(
                    child: TextField(
                      controller: _controller,
                      autofocus: true,
                      textInputAction: TextInputAction.search,
                      onChanged: _onSearch,
                      decoration: const InputDecoration(
                        hintText: 'İstasyon, marka, il ya da ilçe',
                        prefixIcon: Icon(Icons.search),
                      ),
                    ),
                  ),
                  IconButton(
                    tooltip: 'Kapat',
                    icon: const Icon(Icons.close),
                    onPressed: () => Navigator.pop(context),
                  ),
                ],
              ),
              const SizedBox(height: PanoOlcu.bosluk),
              Expanded(
                child: FutureBuilder<List<Station>>(
                  future: _istasyonlar,
                  builder: (context, snapshot) => switch (snapshot) {
                    AsyncSnapshot(connectionState: != ConnectionState.done) =>
                      const Center(child: CircularProgressIndicator()),
                    AsyncSnapshot(:final data?) => _sonuclar(data),
                    _ => _Mesaj(
                        'İstasyonlar yüklenemedi. İnternetini kontrol et.',
                        yenidenDene: () => setState(() {
                          _istasyonlar = widget.istasyonlariGetir();
                        }),
                      ),
                  },
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _sonuclar(List<Station> stations) {
    final results = rankStationSearchResults(
      stations: stations,
      query: _query,
      selectedBrands: widget.selectedBrands,
      favoriteStationIds: widget.favoriteStationIds,
      recentStationIds: widget.recentStationIds,
      latitude: widget.location?.latitude,
      longitude: widget.location?.longitude,
    );
    if (results.isEmpty) {
      return _Mesaj(_query.trim().isEmpty
          ? 'Aramak için yazmaya başla.'
          : '"${_query.trim()}" için sonuç yok.');
    }
    return ListView.separated(
      itemCount: results.length,
      separatorBuilder: (_, __) => const Divider(height: 1),
      itemBuilder: (context, index) {
        final sonuc = results[index];
        return IstasyonAramaSonucu(
          station: sonuc.station,
          selectedFuel: widget.selectedFuel,
          distanceKm: sonuc.distanceKm,
          isFavorite: sonuc.isFavorite,
          isRecent: sonuc.isRecent,
          onTap: () {
            Navigator.pop(context);
            widget.onStationSelected(sonuc.station);
          },
        );
      },
    );
  }
}

class _Mesaj extends StatelessWidget {
  const _Mesaj(this.metin, {this.yenidenDene});

  final String metin;
  final VoidCallback? yenidenDene;

  @override
  Widget build(BuildContext context) => Center(
        // Klavye açıkken büyük yazıda sığmayabilir.
        child: SingleChildScrollView(
            child: Column(
          children: [
            Text(metin,
                textAlign: TextAlign.center,
                style: Theme.of(context).textTheme.bodyLarge),
            if (yenidenDene != null)
              TextButton(
                  onPressed: yenidenDene, child: const Text('Yeniden dene')),
          ],
        )),
      );
}
