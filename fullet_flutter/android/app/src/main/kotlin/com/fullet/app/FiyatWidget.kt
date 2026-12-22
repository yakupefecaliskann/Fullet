package com.fullet.app

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.util.Log
import android.view.View
import android.widget.RemoteViews
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.time.Instant
import java.util.Locale
import java.util.concurrent.ExecutionException
import java.util.concurrent.FutureTask
import java.util.concurrent.TimeUnit
import java.util.concurrent.TimeoutException
import kotlin.concurrent.thread
import kotlin.math.abs

/**
 * Ana ekran widget'ı: uygulamada seçili il ve yakıtın fiyatı, son değişimi ve
 * doğrulama zamanı. Uygulama kapalıyken de yayından kendisi yenilenir
 * (res/xml/fiyat_widget.xml, üç saatte bir).
 */
class FiyatWidget : AppWidgetProvider() {
    override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) {
        ciz(context)
        val il = Tercihler(context).il ?: return
        val bekleyen = goAsync()
        val indirme = FutureTask { indir(il) }
        thread { indirme.run() }
        thread {
            // Hatada eldeki kopya ekranda kalır; doğrulama zamanı eskiliğini söyler.
            try {
                if (Tercihler(context).yayiniYaz(il, indirme.get(SURE_SN, TimeUnit.SECONDS))) ciz(context)
            } catch (hata: ExecutionException) {
                Log.i(ETIKET, "Widget yenilenemedi: $hata")
            } catch (hata: TimeoutException) {
                Log.i(ETIKET, "Widget yenilenemedi: $hata")
            } finally {
                bekleyen.finish()
            }
        }
    }

    companion object {
        private const val ETIKET = "FulletWidget"

        // lib/data/yayin/yayin_deposu.dart `varsayilanKok` ile aynı.
        private const val KOK = "https://yakupefecaliskann.github.io/Fullet/veri/v1/"

        /**
         * Yayının alıcısı 10 saniyede kapanmalı (BroadcastReceiver sınırı).
         * Bağlantının kendi zaman aşımı yetmez: ad çözümünü kapsamaz ve her
         * IP adresi için yeniden işler.
         */
        private const val SURE_SN = 8L
        private const val ZAMAN_ASIMI_MS = 4000

        /** Bütün widget'ları cihazdaki en yeni kopyadan çizer; ağa gitmez. */
        fun ciz(context: Context) {
            val yonetici = AppWidgetManager.getInstance(context) ?: return
            val kimlikler = yonetici.getAppWidgetIds(ComponentName(context, FiyatWidget::class.java))
            if (kimlikler.isEmpty()) return
            yonetici.updateAppWidget(kimlikler, gorunum(context, Instant.now()))
        }

        private fun gorunum(context: Context, simdi: Instant): RemoteViews {
            val tercihler = Tercihler(context)
            val yakit = tercihler.yakit
            val ozet = tercihler.il?.let { tercihler.enYeniKopya(it, yakit) }
            return RemoteViews(context.packageName, R.layout.fiyat_widget).apply {
                setOnClickPendingIntent(R.id.widget_kok, uygulamayiAc(context))
                fun yaz(id: Int, metin: String?) {
                    setTextViewText(id, metin.orEmpty())
                    setViewVisibility(id, if (metin == null) View.GONE else View.VISIBLE)
                }
                val degisim = ozet?.takeIf { it.fiyat != null }?.degisim
                fun degisimMetni(sozcuk: String) =
                    degisim?.let { "${tlMetni(abs(it.fark))} TL $sozcuk · ${gunMetni(it.an)}" }

                yaz(R.id.widget_baslik, listOfNotNull(ozet?.ilAdi, yakitAdi(yakit)).joinToString(" · "))
                yaz(
                    R.id.widget_fiyat,
                    when {
                        ozet?.fiyat != null -> fiyatMetni(ozet.fiyat)
                        ozet != null -> context.getString(R.string.widget_fiyat_yok)
                        tercihler.il == null -> context.getString(R.string.widget_il_sec)
                        else -> context.getString(R.string.widget_okunamadi)
                    },
                )
                yaz(R.id.widget_zam, if ((degisim?.fark ?: 0.0) > 0) "▲ ${degisimMetni("zam")}" else null)
                yaz(R.id.widget_indirim, if ((degisim?.fark ?: 0.0) < 0) "▼ ${degisimMetni("indirim")}" else null)
                yaz(
                    R.id.widget_dogrulama,
                    ozet?.takeIf { it.fiyat != null }?.let {
                        val an = it.dogrulama
                        when {
                            an == null -> context.getString(R.string.widget_dogrulama_yok)
                            it.tazeMi(simdi) -> context.getString(R.string.widget_dogrulandi, anMetni(an))
                            else -> context.getString(R.string.widget_eski, anMetni(an))
                        }
                    },
                )
            }
        }

        private fun uygulamayiAc(context: Context): PendingIntent = PendingIntent.getActivity(
            context,
            0,
            Intent(context, MainActivity::class.java)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )

        private fun indir(il: String): String {
            val baglanti = URL("${KOK}il/${il.lowercase(Locale.ROOT)}.json").openConnection() as HttpURLConnection
            try {
                baglanti.connectTimeout = ZAMAN_ASIMI_MS
                baglanti.readTimeout = ZAMAN_ASIMI_MS
                if (baglanti.responseCode != 200) throw IOException("HTTP ${baglanti.responseCode}")
                return baglanti.inputStream.use { it.readBytes().toString(Charsets.UTF_8) }
            } finally {
                baglanti.disconnect()
            }
        }
    }
}

/** Uygulamanın (shared_preferences) ve widget'ın kendi kayıtları. */
private class Tercihler(context: Context) {
    // Eklentinin dosyası ve anahtar öneki. Yalnızca okunur: uygulama açıkken
    // eklenti kendi bellekteki kopyasını kullanır.
    private val uygulama = context.getSharedPreferences("FlutterSharedPreferences", Context.MODE_PRIVATE)
    private val kendi = context.getSharedPreferences("fiyat_widget", Context.MODE_PRIVATE)

    val il: String? get() = uygulama.getString("flutter.seciliIl", null)?.takeIf(IL_KIMLIGI::matches)

    /** UserPreferencesProvider.supportedFuel ile aynı kural. */
    val yakit: String
        get() = uygulama.getString("flutter.defaultFuel", null)?.takeIf(YAKITLAR::contains) ?: YAKITLAR.first()

    /** Okunamayan yayın eldeki iyi kopyanın yerine geçmez; o zaman `false`. */
    fun yayiniYaz(il: String, metin: String): Boolean {
        if (IlFiyati.coz(metin, yakit) == null) return false
        kendi.edit().putString("il", il).putString("yayin", metin).apply()
        return true
    }

    /** Uygulamanın önbelleğindeki ve widget'ın indirdiği kopyalardan yenisi. */
    fun enYeniKopya(il: String, yakit: String): IlFiyati? = listOfNotNull(
        uygulama.getString("flutter.yayin_v1:il/${il.lowercase(Locale.ROOT)}.json", null),
        kendi.getString("yayin", null).takeIf { kendi.getString("il", null) == il },
    ).mapNotNull { IlFiyati.coz(it, yakit) }.maxByOrNull { it.olusturma }

    private companion object {
        val IL_KIMLIGI = Regex("[A-Z]+")
        val YAKITLAR = listOf("Kursunsuz 95", "Motorin", "LPG")
    }
}
