import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

import '../../utils/app_log.dart';
import 'yayin_modelleri.dart';

/// Yayın dosyası okunamadı (ağ, zaman aşımı ya da 200 dışı yanıt).
class YayinOkumaHatasi implements Exception {
  const YayinOkumaHatasi(this.dosya, this.neden, {this.durum});
  final String dosya;
  final String neden;

  /// HTTP durumu; ağ hatası ya da zaman aşımında boş.
  final int? durum;

  /// Dosya yayında yok; özet için bu, verinin hiç yayında olmaması demektir.
  bool get bulunamadi => durum == 404;

  @override
  String toString() => 'YayinOkumaHatasi($dosya): $neden';
}

/// /veri/v1 yayınını okur ve son iyi kopyasını cihazda tutar.
///
/// Ekran önce `onbellekteki…` ile açılır (soğuk açılışta ağ beklenmez), sonra
/// `…Getir` ile yenilenir. Bozuk ya da eski yanıt önbelleğe yazılmaz: GitHub
/// Pages CDN'i 10 dakikaya kadar eski kopya verebilir, farklı uçlar farklı
/// sürüm tutabilir; yeni kopya eldekinden eski üretildiyse eldeki kalır.
class YayinDeposu {
  YayinDeposu({
    required http.Client istemci,
    required SharedPreferences tercihler,
    Uri? kok,
    this.zamanAsimi = const Duration(seconds: 10),
  })  : _istemci = istemci,
        _tercihler = tercihler,
        _kok = kok ?? varsayilanKok;

  static final varsayilanKok =
      Uri.parse('https://yakupefecaliskann.github.io/Fullet/veri/v1/');
  static const ozetDosyasi = 'ozet.json';
  static const akisDosyasi = 'bildirimler.json';
  static const _onek = 'yayin_v$yayinSurumu:';

  // Üreticideki IL_KIMLIGI ile aynı: kimlik dosya yoluna girer.
  static final _ilKimligi = RegExp(r'^[A-Z]+$');

  final http.Client _istemci;
  final SharedPreferences _tercihler;
  final Uri _kok;

  /// Bir dosyanın yanıtı için en uzun bekleme.
  final Duration zamanAsimi;

  static String ilDosyasi(String il) {
    if (!_ilKimligi.hasMatch(il)) {
      throw ArgumentError.value(il, 'il', 'ASCII büyük harf il kimliği değil');
    }
    return 'il/${il.toLowerCase()}.json';
  }

  YayinOzeti? onbellektekiOzet() =>
      _onbellekten(ozetDosyasi, YayinOzeti.fromJson);

  /// Yalnızca en son getirilen il önbellektedir (bkz. [iliGetir]).
  IlFiyatlari? onbellektekiIl(String il) =>
      _onbellekten(ilDosyasi(il), IlFiyatlari.fromJson);

  BildirimAkisi? onbellektekiAkis() =>
      _onbellekten(akisDosyasi, BildirimAkisi.fromJson);

  /// Özet. 404 [YayinOkumaHatasi.bulunamadi] verir.
  Future<YayinOzeti> ozetiGetir() => _getir(
        ozetDosyasi,
        YayinOzeti.fromJson,
        uretim: (o) => o.olusturma,
      );

  /// İlin fiyatları. Önbellekte yalnızca en son getirilen il tutulur:
  /// SharedPreferences açılışta bütünüyle belleğe okunur.
  Future<IlFiyatlari> iliGetir(String il) async {
    final dosya = ilDosyasi(il);
    final fiyatlar = await _getir(
      dosya,
      IlFiyatlari.fromJson,
      uretim: (f) => f.olusturma,
    );
    final digerIller = _tercihler
        .getKeys()
        .where((k) => k.startsWith('${_onek}il/') && k != '$_onek$dosya');
    for (final anahtar in digerIller.toList()) {
      _arkada(_tercihler.remove(anahtar));
    }
    return fiyatlar;
  }

  /// Bildirim akışı. Dosya yoksa (404: o koşuda karar verilemedi ya da henüz
  /// yayın yok) eldeki akış, o da yoksa boş akış döner; eldeki silinmez.
  Future<BildirimAkisi> akisiGetir() async {
    try {
      return await _getir(
        akisDosyasi,
        BildirimAkisi.fromJson,
        // Yalnızca BildirimAkisi.bos'ta boş; okunan dosyada zorunlu alan.
        uretim: (a) => a.guncelleme!,
      );
    } on YayinOkumaHatasi catch (hata) {
      if (!hata.bulunamadi) rethrow;
      return onbellektekiAkis() ?? BildirimAkisi.bos;
    }
  }

  T? _onbellekten<T>(String dosya, T Function(Map<String, Object?>) coz) {
    final metin = _tercihler.getString('$_onek$dosya');
    if (metin == null) return null;
    try {
      return coz(_jsonNesnesi(metin));
    } on Object catch (hata) {
      // Önceki bir uygulama sürümünün yazdığı ya da bozulmuş kayıt: yok say.
      appLog('Önbellekteki $dosya okunamadı, silindi: $hata');
      _arkada(_tercihler.remove('$_onek$dosya'));
      return null;
    }
  }

  Future<T> _getir<T>(
    String dosya,
    T Function(Map<String, Object?>) coz, {
    required DateTime Function(T) uretim,
  }) async {
    final http.Response yanit;
    try {
      yanit = await _istemci.get(_kok.resolve(dosya)).timeout(zamanAsimi);
    } on TimeoutException {
      throw YayinOkumaHatasi(
          dosya, '${zamanAsimi.inSeconds} sn içinde yanıt yok');
    } on http.ClientException catch (hata) {
      throw YayinOkumaHatasi(dosya, hata.message);
    } on IOException catch (hata) {
      // http paketi TLS hatasını (ör. telefonun saati yanlışsa sertifika
      // geçersiz görünür) ve gövde okunurken kopan bağlantıyı
      // ClientException'a çevirmez.
      throw YayinOkumaHatasi(dosya, '$hata');
    }
    if (yanit.statusCode != 200) {
      throw YayinOkumaHatasi(dosya, 'HTTP ${yanit.statusCode}',
          durum: yanit.statusCode);
    }
    // JSON her zaman UTF-8'dir (RFC 8259); Content-Type'a bakılmaz. http
    // paketi başlık yoksa ya da JSON dışı bir türde charset yoksa latin1 sayar.
    final String metin;
    final T yeni;
    try {
      metin = utf8.decode(yanit.bodyBytes);
      yeni = coz(_jsonNesnesi(metin));
    } on FormatException catch (hata) {
      throw YayinBicimHatasi('$dosya: JSON değil (${hata.message})');
    } on YayinBicimHatasi catch (hata) {
      throw YayinBicimHatasi('$dosya: ${hata.mesaj}');
    }
    final eldeki = _onbellekten(dosya, coz);
    if (eldeki != null && uretim(yeni).isBefore(uretim(eldeki))) return eldeki;
    // Bellekteki kopya hemen değişir; ekran diske yazılmayı beklemesin.
    _arkada(_tercihler.setString('$_onek$dosya', metin));
    return yeni;
  }

  /// Disk beklenmez; yazılamazsa yalnızca bir sonraki açılış eski veriyle olur.
  static void _arkada(Future<bool> islem) => unawaited(islem.then((_) {},
      onError: (Object hata) => appLog('Önbellek yazılamadı: $hata')));

  static Map<String, Object?> _jsonNesnesi(String metin) {
    final deger = jsonDecode(metin);
    if (deger is Map<String, Object?>) return deger;
    throw const YayinBicimHatasi('kök JSON nesnesi değil');
  }
}
