package com.fullet.app

import android.content.Context
import android.graphics.Paint
import android.graphics.Typeface
import kotlin.math.ceil

/** Fiyatın altındaki satırlar; yer daralınca gizlenebilirler. */
internal enum class AltSatir { DEGISIM, DOGRULAMA }

/**
 * Widget'ın verilen boyutunda (dp) hangi alt satırların ve değişim satırının
 * hangi yazılışının sığdığı. Telefonun yazı boyu hesaba katılır: yer önce fiyata
 * ayrılır, artanı alt satırlar alır.
 */
internal class WidgetYeri(context: Context, private val genislik: Int, private val yukseklik: Int) {
    private val kaynak = context.resources
    private val yogunluk = kaynak.displayMetrics.density

    /** [satirlar] önemlisi önce verilir. Başlatıcı boyutu bildirmediyse hepsi sığar. */
    fun siganlar(fiyat: String, satirlar: List<Pair<AltSatir, String>>): Set<AltSatir> {
        if (genislik <= 0 || yukseklik <= 0) return satirlar.map { it.first }.toSet()
        val bos = yukseklik * yogunluk - 2 * olcu(R.dimen.widget_dikey_bosluk) -
            yazi(R.dimen.widget_satir_yazisi).satirBoyu() -
            boy(fiyat, yazi(R.dimen.widget_fiyat_okunur, kalin = true))
        return sigdir(
            bos,
            satirlar.map { (satir, metin) ->
                satir to when (satir) {
                    AltSatir.DEGISIM -> yazi(R.dimen.widget_satir_yazisi).satirBoyu()
                    AltSatir.DOGRULAMA -> boy(metin, yazi(R.dimen.widget_dogrulama_yazisi))
                }
            },
        )
    }

    /** Değişim satırının kesilmeden sığan ilk yazılışı, yoksa en kısası; [yazilislar] uzundan kısaya. */
    fun degisimYazilisi(yazilislar: List<String>): String {
        if (genislik <= 0) return yazilislar.first()
        val yazi = yazi(R.dimen.widget_satir_yazisi, kalin = true)
        return ilkSigan(en, yazilislar.map { it to yazi.measureText(it) })
    }

    /** Metnin en çok iki satırda kapladığı yükseklik. */
    private fun boy(metin: String, yazi: Paint) =
        yazi.satirBoyu() * ceil(yazi.measureText(metin) / en).coerceIn(1f, 2f)

    /** Bir satırın yazıya kalan eni. */
    private val en get() = genislik * yogunluk - 2 * olcu(R.dimen.widget_yatay_bosluk)

    private fun olcu(kimlik: Int) = kaynak.getDimension(kimlik)

    private fun yazi(kimlik: Int, kalin: Boolean = false) = Paint().apply {
        textSize = olcu(kimlik)
        if (kalin) typeface = Typeface.DEFAULT_BOLD
    }

    private fun Paint.satirBoyu() = fontMetrics.run { bottom - top }
}

/** Eski fiyat hiçbir boyda uyarısız durmaz: doğrulama satırı sığmadıysa uyarı başlığa geçer. */
internal fun uyariBaslikta(taze: Boolean, siganlar: Set<AltSatir>) = !taze && AltSatir.DOGRULAMA !in siganlar

/** [en] genişliğe sığan ilk aday; hiçbiri sığmazsa sonuncusu. */
internal fun <T> ilkSigan(en: Float, adaylar: List<Pair<T, Float>>): T =
    (adaylar.firstOrNull { (_, genislik) -> genislik <= en } ?: adaylar.last()).first

/** [bos] yüksekliğe sığan satırlar; sığmayan atlanır, sonrakine bakılır. */
internal fun <T> sigdir(bos: Float, satirlar: List<Pair<T, Float>>): Set<T> {
    var kalan = bos
    return satirlar.filter { (_, boy) -> (boy <= kalan).also { if (it) kalan -= boy } }.map { it.first }.toSet()
}
