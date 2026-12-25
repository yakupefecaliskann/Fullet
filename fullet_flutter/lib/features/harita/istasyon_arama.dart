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

  /// Yalnızca yaklaşık konum izni var.
  final bool yaklasik;
  final String selectedFuel;
  final Set<String> favoriteStationIds;
  final List<String> recentStationIds;
  final VoidCallback onSearchSubmitted;
  final ValueChanged<Station> onStationSelected;

  const IstasyonAramaSayfasi({
    super.key,
    required this.istasyonlariGetir,
    required this.location,
    this.yaklasik = false,
    required this.selectedFuel,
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

  /// Klavye açılırken sayfa her karede yeniden kurulur; binlerce istasyon
  /// yalnızca aranan ya da liste değişince süzülür.
  (String, List<Station>, List<StationSearchResult>)? _suzulen;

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
                    child: Semantics(
                      label: 'İstasyon ara',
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
                      const Center(
                        child: CircularProgressIndicator(
                            semanticsLabel: 'İstasyonlar yükleniyor'),
                      ),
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

  List<StationSearchResult> _suz(List<Station> stations) {
    if (_suzulen case (final aranan, final liste, final sonuclar)
        when aranan == _query && identical(liste, stations)) {
      return sonuclar;
    }
    final sonuclar = rankStationSearchResults(
      stations: stations,
      query: _query,
      favoriteStationIds: widget.favoriteStationIds,
      recentStationIds: widget.recentStationIds,
      latitude: widget.location?.latitude,
      longitude: widget.location?.longitude,
    );
    _suzulen = (_query, stations, sonuclar);
    return sonuclar;
  }

  Widget _sonuclar(List<Station> stations) {
    final results = _suz(stations);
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
          yaklasik: widget.yaklasik,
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
            Semantics(
              liveRegion: true,
              child: Text(metin,
                  textAlign: TextAlign.center,
                  style: Theme.of(context).textTheme.bodyLarge),
            ),
            if (yenidenDene != null)
              TextButton(
                  onPressed: yenidenDene, child: const Text('Yeniden dene')),
          ],
        )),
      );
}
