import 'package:flutter/services.dart';

const dokunarakGezinmeKanali = EventChannel('fullet/dokunarak_gezinme');

/// Ekran okuyucunun dokunarak gezinmesi açık mı (DokunarakGezinme.kt): önce
/// şimdiki durum, sonra her değişiklik.
///
/// `MediaQuery.accessibleNavigation` bunun yerine geçmez. Android'de o bayrak,
/// ekranı okuyan herhangi bir erişilebilirlik hizmetiyle (ör. parola
/// yöneticisi) de açılır.
Stream<bool> dokunarakGezinme() =>
    dokunarakGezinmeKanali.receiveBroadcastStream().cast<bool>();
