import 'package:flutter/foundation.dart';

/// Kabuk ile harita arasındaki bağ.
class HaritaBagi {
  /// Kabuk geri tuşunda sekme değiştirmeden önce sorar: haritanın kapatacak bir
  /// şeyi varsa kapatır ve `true` döner.
  bool Function()? geri;

  /// Sürüş takibi başka sekmede de sürer; kabuk Harita sekmesinde gösterir.
  final surusAcik = ValueNotifier(false);
}
