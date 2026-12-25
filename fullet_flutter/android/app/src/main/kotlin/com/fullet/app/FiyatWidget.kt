package com.fullet.app

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetManager.OPTION_APPWIDGET_MAX_HEIGHT
import android.appwidget.AppWidgetManager.OPTION_APPWIDGET_MAX_WIDTH
import android.appwidget.AppWidgetManager.OPTION_APPWIDGET_MIN_HEIGHT
import android.appwidget.AppWidgetManager.OPTION_APPWIDGET_MIN_WIDTH
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.view.View
import android.widget.RemoteViews
import java.time.Instant
import java.util.Locale
import kotlin.math.abs

/**
 * Ana ekran widget'ı: uygulamada seçili il ve yakıtın fiyatı, son değişimi ve
 * doğrulama zamanı. Uygulama kapalıyken de üç saatte bir yayından yenilenir
 * (res/xml/fiyat_widget.xml, WidgetYenileme).
 */
class FiyatWidget : AppWidgetProvider() {
    override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) {
        ciz(context)
        WidgetYenileme.planla(context)
    }

    /** Kullanıcı widget'ı büyüttü ya da küçülttü. */
    override fun onAppWidgetOptionsChanged(context: Context, manager: AppWidgetManager, id: Int, boyut: Bundle) {
        ciz(context)
    }

    companion object {
        /**
         * Bütün widget'ları cihazdaki en yeni kopyadan çizer; ağa gitmez.
         * Sığan satırlar o anki yazı boyuna göredir: başlatıcı yazı boyu
         * değişince haber vermezse seçim sonraki çizime kadar eski kalır.
         */
        fun ciz(context: Context) {
            val yonetici = AppWidgetManager.getInstance(context) ?: return
            val kimlikler = yonetici.getAppWidgetIds(ComponentName(context, FiyatWidget::class.java))
            if (kimlikler.isEmpty()) return
            val icerik = icerik(context, Instant.now())
            for (kimlik in kimlikler) {
                val boyut = yonetici.getAppWidgetOptions(kimlik)
                fun gorunum(genislik: String, yukseklik: String) =
                    gorunum(context, icerik, WidgetYeri(context, boyut.getInt(genislik), boyut.getInt(yukseklik)))
                yonetici.updateAppWidget(
                    kimlik,
                    // Telefon yatayken widget daha geniş ve daha basıktır.
                    RemoteViews(
                        gorunum(OPTION_APPWIDGET_MAX_WIDTH, OPTION_APPWIDGET_MIN_HEIGHT),
                        gorunum(OPTION_APPWIDGET_MIN_WIDTH, OPTION_APPWIDGET_MAX_HEIGHT),
                    ),
                )
            }
        }

        private fun icerik(context: Context, simdi: Instant): Icerik {
            val tercihler = Tercihler(context)
            val yakit = tercihler.yakit
            val ozet = tercihler.il?.let { tercihler.enYeniKopya(it, yakit) }
            val baslik = listOfNotNull(ozet?.ilAdi, yakitAdi(yakit)).joinToString(" · ")
            if (ozet?.fiyat == null) {
                val neden = when {
                    ozet != null -> R.string.widget_fiyat_yok
                    tercihler.il == null -> R.string.widget_il_sec
                    else -> R.string.widget_okunamadi
                }
                return Icerik(baslik, context.getString(neden))
            }
            val an = ozet.dogrulama
            val taze = ozet.tazeMi(simdi)
            return Icerik(
                baslik,
                fiyatMetni(ozet.fiyat),
                ozet.degisim,
                when {
                    an == null -> context.getString(R.string.widget_dogrulama_yok)
                    taze -> context.getString(R.string.widget_dogrulandi, anMetni(an))
                    else -> context.getString(R.string.widget_eski, anMetni(an))
                },
                taze,
            )
        }

        private fun gorunum(context: Context, icerik: Icerik, yer: WidgetYeri): RemoteViews {
            val siganlar = yer.siganlar(icerik.fiyat, icerik.altSatirlar)
            val degisim = icerik.degisimYazilislari.takeIf { AltSatir.DEGISIM in siganlar }?.let(yer::degisimYazilisi)
            val zam = (icerik.degisim?.fark ?: 0.0) > 0
            return RemoteViews(context.packageName, R.layout.fiyat_widget).apply {
                setOnClickPendingIntent(R.id.widget_kok, uygulamayiAc(context))
                fun yaz(id: Int, metin: String?) {
                    setTextViewText(id, metin.orEmpty())
                    setViewVisibility(id, if (metin == null) View.GONE else View.VISIBLE)
                }
                yaz(
                    R.id.widget_baslik,
                    if (uyariBaslikta(icerik.taze, siganlar)) {
                        context.getString(R.string.widget_eski_baslik, icerik.baslik)
                    } else {
                        icerik.baslik
                    },
                )
                yaz(R.id.widget_fiyat, icerik.fiyat)
                yaz(R.id.widget_zam, degisim.takeIf { zam })
                yaz(R.id.widget_indirim, degisim.takeIf { !zam })
                // Kısa yazılışta sözcük yoktur; ekran okuyucu yine de tamamını okur.
                val okunan = icerik.degisimYazilislari?.first()
                setContentDescription(R.id.widget_zam, okunan)
                setContentDescription(R.id.widget_indirim, okunan)
                yaz(R.id.widget_dogrulama, icerik.dogrulama.takeIf { AltSatir.DOGRULAMA in siganlar })
            }
        }

        private fun uygulamayiAc(context: Context): PendingIntent = PendingIntent.getActivity(
            context,
            0,
            Intent(context, MainActivity::class.java)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
    }
}

/** Widget'ta yazanlar. Fiyat yoksa [fiyat] nedenini söyler, altı boştur. */
private class Icerik(
    val baslik: String,
    val fiyat: String,
    val degisim: IlFiyati.Degisim? = null,
    val dogrulama: String? = null,
    val taze: Boolean = true,
) {
    /** Uzundan kısaya: dar widget'ta tarih kesilmesin diye sözcük düşer, ok ve renk kalır. */
    val degisimYazilislari: List<String>? = degisim?.takeIf { it.fark != 0.0 }?.let {
        val (ok, sozcuk) = if (it.fark > 0) "▲" to "zam" else "▼" to "indirim"
        val tutar = "$ok ${tlMetni(abs(it.fark))} TL"
        val gun = gunMetni(it.an)
        listOf("$tutar $sozcuk · $gun", "$tutar · $gun")
    }

    /** Önemlisi önce: fiyat eskiyse bunu söylemek son zamdan önemlidir. */
    val altSatirlar: List<Pair<AltSatir, String>> = listOfNotNull(
        degisimYazilislari?.let { AltSatir.DEGISIM to it.first() },
        dogrulama?.let { AltSatir.DOGRULAMA to it },
    ).let { if (taze) it else it.reversed() }
}

/** Uygulamanın (shared_preferences) ve widget'ın kendi kayıtları. */
internal class Tercihler(context: Context) {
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
