import 'dart:typed_data';

import 'package:android_file_picker/android_file_picker.dart';

/// Sistemin kaydetme ve seçme penceresi (Depolama Erişim Çerçevesi: dosyayı
/// kullanıcı seçer, depolama izni gerekmez). Testler sahtesini verir.
class DefterDosyalari {
  const DefterDosyalari();

  /// Yüzlerce yıllık defter bile buna sığar; yanlış seçilen bir video bütünüyle
  /// belleğe okunmasın.
  static const enBuyukBoyut = 5 * 1024 * 1024;

  /// Kullanıcı vazgeçerse `false`; yazılamazsa hata atar.
  Future<bool> kaydet(String ad, Uint8List icerik, {String tur = 'text/csv'}) =>
      FilePickerAndroid()
          .saveFile(fileName: ad, bytes: icerik, mimeType: tur)
          .then((yer) => yer != null);

  /// Seçilen dosyanın içeriği; vazgeçilirse boş. Türe göre süzülmez: dosya
  /// yöneticileri CSV'ye farklı türler verir, süzgeç yedeği gizleyebilirdi.
  Future<Uint8List?> sec() async {
    final dosya = await FilePickerAndroid().pickFile();
    if (dosya == null) return null;
    final boyut = await dosya.length();
    if (boyut == null || boyut > enBuyukBoyut) {
      throw const FormatException('dosya bir defter için çok büyük');
    }
    return dosya.readAsBytes();
  }
}
