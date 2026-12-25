import 'package:flutter/material.dart';

import '../../theme/pano.dart';
import '../../utils/brand_utils.dart';
import '../../utils/turkce_bicim.dart';
import 'harita_konumu.dart';

/// Durum şeridindeki düğmenin yaptığı iş.
enum SeritEylemi {
  istasyonlariYenile('Yeniden dene'),
  surusuBaslat('Yeniden dene'),
  konumuBul('Yeniden dene'),
  surusIzniIste('İzin ver'),
  konumIzniIste('İzin ver'),
  uygulamaAyarlari('Ayarlar'),
  konumAyarlari('Konumu aç');

  const SeritEylemi(this.etiket);

  final String etiket;
}

/// Haritanın üstünde söylenecek şey; öncelik veri hatası, sürüş hatası, sonra
/// konum. Söylenecek bir şey yoksa `null`. [kaydirOner] kapalıysa haritayı
/// kaydırma önerisi yazılmaz.
({String metin, SeritEylemi eylem})? haritaDurumu({
  required bool istasyonHatasi,
  required String? surusHatasi,
  required KonumDurumu konum,
  bool kaydirOner = true,
}) {
  if (istasyonHatasi) {
    return (
      metin: 'İstasyonlar yenilenemedi.',
      eylem: SeritEylemi.istasyonlariYenile,
    );
  }
  final kaydir =
      kaydirOner ? ' Haritayı kaydırarak istasyon arayabilirsin.' : '';
  if (surusHatasi != null) {
    return switch (konum) {
      KonumDurumu.serviceOff => (
          metin: 'Sürüş takibi için telefonun konumunu aç.',
          eylem: SeritEylemi.konumAyarlari,
        ),
      KonumDurumu.denied => (
          metin: 'Sürüş takibi için konum izni gerekli.',
          eylem: SeritEylemi.surusIzniIste,
        ),
      KonumDurumu.kaliciRed => (
          metin: 'Sürüş takibi için konum iznini ayarlardan aç.',
          eylem: SeritEylemi.uygulamaAyarlari,
        ),
      _ => (metin: surusHatasi, eylem: SeritEylemi.surusuBaslat),
    };
  }
  return switch (konum) {
    KonumDurumu.serviceOff => (
        metin: 'Telefonun konumu kapalı.$kaydir',
        eylem: SeritEylemi.konumAyarlari,
      ),
    KonumDurumu.denied => (
        metin: 'Konum izni yok.$kaydir',
        eylem: SeritEylemi.konumIzniIste,
      ),
    KonumDurumu.kaliciRed => (
        metin: 'Konum izni kapalı.$kaydir',
        eylem: SeritEylemi.uygulamaAyarlari,
      ),
    KonumDurumu.bulunamadi => (
        metin: 'Konumun bulunamadı.$kaydir',
        eylem: SeritEylemi.konumuBul,
      ),
    KonumDurumu.checking || KonumDurumu.precise || KonumDurumu.fallback => null,
  };
}

/// Üst paneldeki durum şeridi: ne olduğu ve çözümünün düğmesi. Büyük yazıda
/// düğme metnin altına geçer.
class HaritaDurumSeridi extends StatelessWidget {
  const HaritaDurumSeridi({
    super.key,
    required this.metin,
    required this.eylem,
    required this.basildi,
  });

  final String metin;
  final SeritEylemi eylem;
  final VoidCallback basildi;

  @override
  Widget build(BuildContext context) {
    final pano = context.pano;
    final veri = eylem == SeritEylemi.istasyonlariYenile;
    final altAlta = context.buyukYazi;
    final yazi = Semantics(
      liveRegion: true,
      child: Text(metin, style: Theme.of(context).textTheme.bodyMedium),
    );
    final dugme = TextButton(
      onPressed: basildi,
      // Metnin altındayken onunla aynı hizada başlar.
      style: altAlta
          ? TextButton.styleFrom(
              padding: EdgeInsets.zero, alignment: Alignment.centerLeft)
          : null,
      child: Text(eylem.etiket),
    );
    return Card(
      margin: const EdgeInsets.symmetric(horizontal: PanoOlcu.kenar),
      child: Padding(
        padding: const EdgeInsets.fromLTRB(14, 4, 4, 4),
        child: Row(
          children: [
            Icon(veri ? Icons.cloud_off : Icons.location_off_outlined,
                size: 20, color: veri ? pano.hata : pano.soluk),
            const SizedBox(width: 10),
            Expanded(
              child: altAlta
                  ? Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [yazi, dugme],
                    )
                  : yazi,
            ),
            if (!altAlta) dugme,
          ],
        ),
      ),
    );
  }
}

/// Ekran okuyucu açıkken haritanın yerinde duran kart.
class HaritaYerineArama extends StatelessWidget {
  const HaritaYerineArama({super.key});

  @override
  Widget build(BuildContext context) {
    final yazilar = Theme.of(context).textTheme;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(PanoOlcu.kenar),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text('Ekran okuyucu açıkken harita gösterilmiyor',
                textAlign: TextAlign.center, style: yazilar.titleMedium),
            const SizedBox(height: 4),
            Text(
                'Yukarıdaki aramadan istasyon seçince fiyatları ve yol tarifi '
                'açılır.',
                textAlign: TextAlign.center,
                style: yazilar.bodyMedium),
          ],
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
      child: SizedBox(
        width: 120,
        child: LinearProgressIndicator(
            minHeight: 3, semanticsLabel: 'İstasyonlar yükleniyor'),
      ),
    );
  }
}

/// Haritada çizilecek istasyon kalmadığında ortadaki kart. Metin nedene göre
/// değişir; "haritayı kaydır" yalnızca kaydırmak işe yarayacaksa söylenir.
class BosHaritaKarti extends StatelessWidget {
  const BosHaritaKarti({
    super.key,
    required this.istasyonHatasi,
    required this.istasyonVar,
    required this.selectedBrands,
    required this.availableBrandKeys,
    required this.selectedFuel,
    required this.yenidenDene,
    required this.filtreyiTemizle,
  });

  /// İstasyonlar okunamadı.
  final bool istasyonHatasi;

  /// Süzgece uyan istasyon var ama seçili yakıtın fiyatı bilinmiyor.
  final bool istasyonVar;
  final Set<String> selectedBrands;
  final Set<String>? availableBrandKeys;
  final String selectedFuel;
  final VoidCallback yenidenDene;
  final VoidCallback filtreyiTemizle;

  (String, String) get _metin {
    final marka = brandFilterSummary(selectedBrands);
    final yakit = yakitAdiCumlede(selectedFuel);
    if (istasyonHatasi) {
      return (
        'İstasyonlar okunamadı',
        'İnternetin açıksa biraz sonra yeniden dene.',
      );
    }
    if (selectedBrands.isEmpty) {
      return istasyonVar
          ? (
              'Buradaki istasyonların $yakit fiyatını bilmiyoruz',
              'Başka bir yakıt seçebilirsin.',
            )
          : (
              'Bu bölgede istasyon bulamadık',
              'Haritayı kaydırarak başka yere bakabilirsin.',
            );
    }
    // Hepsinin kaynağı kapalıysa kaydırmak hiçbir yerde sonuç vermez.
    if (unavailableBrandsAmong(selectedBrands, availableBrandKeys).length ==
        selectedBrands.length) {
      return (
        '$marka fiyatlarını şu an alamıyoruz',
        'Filtreyi temizleyince diğer markalar görünür.',
      );
    }
    return istasyonVar
        ? (
            '$marka istasyonlarının $yakit fiyatını bilmiyoruz',
            'Filtreyi temizleyince fiyatını bildiğimiz istasyonlar görünür.',
          )
        : (
            'Bu bölgede $marka istasyonu bulamadık',
            'Haritayı kaydırabilir ya da filtreyi temizleyebilirsin.',
          );
  }

  @override
  Widget build(BuildContext context) {
    final yazilar = Theme.of(context).textTheme;
    final (baslik, aciklama) = _metin;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(PanoOlcu.kenar),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Semantics(
              liveRegion: true,
              child: Column(
                children: [
                  Text(baslik,
                      textAlign: TextAlign.center, style: yazilar.titleMedium),
                  const SizedBox(height: 4),
                  Text(aciklama,
                      textAlign: TextAlign.center, style: yazilar.bodyMedium),
                ],
              ),
            ),
            if (istasyonHatasi) ...[
              const SizedBox(height: 12),
              FilledButton(
                  onPressed: yenidenDene, child: const Text('Yeniden dene')),
            ] else if (selectedBrands.isNotEmpty) ...[
              const SizedBox(height: 12),
              FilledButton(
                  onPressed: filtreyiTemizle,
                  child: const Text('Filtreyi temizle')),
            ],
          ],
        ),
      ),
    );
  }
}
