package com.fullet.app

import android.app.job.JobInfo
import android.app.job.JobParameters
import android.app.job.JobScheduler
import android.app.job.JobService
import android.content.ComponentName
import android.content.Context
import android.util.Log
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.util.Locale
import kotlin.concurrent.thread

/**
 * Widget'ın yayınını indirir. Widget'ın kendi alıcısı bunu yapamaz: Android 15
 * arka plandaki uygulamanın ağını keser, telefon açılırken de ağ henüz yoktur.
 * Görev ağ gelince çalışır.
 */
class WidgetYenileme : JobService() {
    override fun onStartJob(params: JobParameters): Boolean {
        val tercihler = Tercihler(this)
        val il = tercihler.il ?: return false
        thread {
            // Hatada eldeki kopya ekranda kalır; doğrulama zamanı eskiliğini söyler.
            val yenidenDene = try {
                val yayin = indir(il)
                if (yayin != null && tercihler.yayiniYaz(il, yayin)) FiyatWidget.ciz(this)
                false
            } catch (hata: IOException) {
                Log.i(ETIKET, "Widget yenilenemedi: $hata")
                true
            }
            jobFinished(params, yenidenDene)
        }
        return true
    }

    /** Yarıda kesildi (ör. ağ gitti): yeniden planlansın. */
    override fun onStopJob(params: JobParameters) = true

    /** Yayın sunucudan okunamıyorsa `null`: sıradaki yenileme beklenir. */
    private fun indir(il: String): String? {
        val baglanti = URL("${KOK}il/${il.lowercase(Locale.ROOT)}.json").openConnection() as HttpURLConnection
        try {
            baglanti.connectTimeout = ZAMAN_ASIMI_MS
            baglanti.readTimeout = ZAMAN_ASIMI_MS
            if (baglanti.responseCode != 200) {
                Log.i(ETIKET, "Widget yenilenemedi: HTTP ${baglanti.responseCode}")
                return null
            }
            return baglanti.inputStream.use { it.readBytes().toString(Charsets.UTF_8) }
        } finally {
            baglanti.disconnect()
        }
    }

    companion object {
        private const val ETIKET = "FulletWidget"
        private const val GOREV = 1
        private const val ZAMAN_ASIMI_MS = 15_000

        // lib/data/yayin/yayin_deposu.dart `varsayilanKok` ile aynı.
        private const val KOK = "https://yakupefecaliskann.github.io/Fullet/veri/v1/"

        fun planla(context: Context) {
            context.getSystemService(JobScheduler::class.java).schedule(
                JobInfo.Builder(GOREV, ComponentName(context, WidgetYenileme::class.java))
                    .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                    .build(),
            )
        }
    }
}
