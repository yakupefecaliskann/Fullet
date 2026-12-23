import 'package:flutter/foundation.dart';
import 'package:flutter_dotenv/flutter_dotenv.dart';
import 'package:supabase/supabase.dart';

/// İstasyonların okunduğu Supabase istemcisi; ilk kullanan (harita ya da
/// kullanım sayacı) kurar, açılış beklemez.
///
/// `supabase_flutter` değil `supabase`: hesap yok, oturum saklama ve derin
/// bağlantı dinleme gerekmiyor.
abstract final class SupabaseIstemcisi {
  static Future<SupabaseClient>? _istemci;

  /// Kurulamadıysa atar ve sonraki çağrı yeniden dener.
  static Future<SupabaseClient> al() async {
    try {
      return await (_istemci ??= _kur());
    } catch (_) {
      _istemci = null;
      rethrow;
    }
  }

  @visibleForTesting
  static void testIcin(SupabaseClient istemci) =>
      _istemci = Future.value(istemci);

  static Future<SupabaseClient> _kur() async {
    // .env gitignore'da ama pubspec'te asset: dosya yoksa derleme kırılır,
    // boşsa ya da eksikse burada anlaşılır (scripts/release_check.ps1 bakar).
    await dotenv.load(isOptional: true);
    final url = _dolu('SUPABASE_URL');
    // Eski `anon` anahtarları 2027 başında kapanıyor; yalnızca geçiş için.
    final anahtar =
        _dolu('SUPABASE_PUBLISHABLE_KEY') ?? _dolu('SUPABASE_ANON_KEY');
    if (url == null || anahtar == null) {
      throw StateError('.env içinde SUPABASE_URL ya da '
          'SUPABASE_PUBLISHABLE_KEY yok');
    }
    return SupabaseClient(
      url,
      anahtar,
      authOptions: const AuthClientOptions(autoRefreshToken: false),
    );
  }

  static String? _dolu(String ad) {
    final deger = dotenv.env[ad]?.trim();
    return deger == null || deger.isEmpty ? null : deger;
  }
}
