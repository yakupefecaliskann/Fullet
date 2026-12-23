package com.fullet.app

import android.app.UiModeManager
import android.os.Build
import android.os.Bundle
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            // Fiyatlar ilk karede hazır; açılış ekranının solma animasyonu
            // onları geciktirmesin.
            splashScreen.setOnExitAnimationListener { it.remove() }
        }
        super.onCreate(savedInstanceState)
    }

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        // lib/providers/tema_tercihi.dart
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "fullet/tema")
            .setMethodCallHandler { cagri, sonuc ->
                acilisTemasi(cagri.arguments as String)
                sonuc.success(null)
            }
    }

    /**
     * Seçilen temayı Android'e de bildirir; Android onu saklar ve sonraki
     * açılış ekranını ona göre çizer. Eski sürümlerde karşılığı yok: açılış
     * ekranı telefonun temasında kalır.
     */
    private fun acilisTemasi(secim: String) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.S) return
        getSystemService(UiModeManager::class.java).setApplicationNightMode(
            when (secim) {
                "dark" -> UiModeManager.MODE_NIGHT_YES
                "light" -> UiModeManager.MODE_NIGHT_NO
                else -> UiModeManager.MODE_NIGHT_AUTO // telefonun teması
            },
        )
    }

    /** İl ya da yakıt değişmiş olabilir: ana ekrandaki widget'lar uysun. */
    override fun onStop() {
        super.onStop()
        FiyatWidget.ciz(this)
    }
}
