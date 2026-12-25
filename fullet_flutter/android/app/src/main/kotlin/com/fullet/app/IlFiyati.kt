package com.fullet.app

import org.json.JSONException
import org.json.JSONObject
import java.time.Duration
import java.time.Instant
import java.time.ZoneOffset
import java.time.format.DateTimeParseException
import java.util.Locale
import kotlin.math.abs

/**
 * Yayındaki il dosyasından (`il/<il>.json`) bir yakıtın widget'ta görünen
 * özeti. Okuma ve biçim kuralları lib/data/yayin/yayin_modelleri.dart ve
 * lib/utils/turkce_bicim.dart ile aynı.
 */
data class IlFiyati(
    val ilAdi: String,
    val olusturma: Instant,
    /** Markalar arasındaki en düşük ve en yüksek fiyat; yakıt yoksa boş. */
    val fiyat: ClosedFloatingPointRange<Double>?,
    /** Doğrulaması bilinen markaların en eskisi; hiçbiri bilinmiyorsa boş. */
    val dogrulama: Instant?,
    val degisim: Degisim?,
) {
    data class Degisim(val fark: Double, val an: Instant)

    fun tazeMi(simdi: Instant): Boolean =
        dogrulama != null && Duration.between(dogrulama, simdi) <= TAZE_SURESI

    companion object {
        /** lib/features/fiyatlar/il_fiyat_listesi.dart `tazeSuresi` ile aynı. */
        val TAZE_SURESI: Duration = Duration.ofHours(18)

        private const val SURUM = 1

        /** Dosya okunamıyorsa (bozuk ya da başka sürüm) boş. */
        fun coz(metin: String, yakit: String): IlFiyati? = try {
            val kok = JSONObject(metin)
            if (kok.getInt("surum") != SURUM) null else coz(kok, yakit)
        } catch (_: JSONException) {
            null
        } catch (_: DateTimeParseException) {
            null
        }

        private fun coz(kok: JSONObject, yakit: String): IlFiyati {
            val markalar = kok.getJSONObject("yakitlar").optJSONArray(yakit)
                ?.let { dizi -> List(dizi.length()) { dizi.getJSONObject(it) } }
                .orEmpty()
            val fiyatlar = markalar.map { it.getDouble("fiyat") }
            return IlFiyati(
                ilAdi = kok.getString("ad"),
                olusturma = Instant.parse(kok.getString("olusturma")),
                fiyat = if (fiyatlar.isEmpty()) null else fiyatlar.min()..fiyatlar.max(),
                dogrulama = markalar
                    .filterNot { it.isNull("son_dogrulama") }
                    .minOfOrNull { Instant.parse(it.getString("son_dogrulama")) },
                degisim = sonDegisim(markalar),
            )
        }

        /**
         * En son değişim günü ve o gün değiştiren markaların farklarının alt
         * medyanı: her zaman gerçek bir markanın farkı.
         */
        private fun sonDegisim(markalar: List<JSONObject>): Degisim? {
            val degisimler = markalar.mapNotNull { it.optJSONObject("son_degisim") }
                .map { Degisim(it.getDouble("fark"), Instant.parse(it.getString("tarih"))) }
            val son = degisimler.maxOfOrNull { it.an } ?: return null
            val oGun = degisimler.filter { gun(it.an) == gun(son) }.sortedBy { it.fark }
            return oGun[(oGun.size - 1) / 2].copy(an = son)
        }

        private fun gun(an: Instant) = an.atOffset(TSI).toLocalDate()
    }
}

/** Türkiye 2016'dan beri sürekli UTC+3; telefonun saat dilimi kullanılmaz. */
private val TSI: ZoneOffset = ZoneOffset.ofHours(3)

private val AYLAR = listOf(
    "Oca", "Şub", "Mar", "Nis", "May", "Haz",
    "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara",
)

/** `76.8` → `76,80`. */
fun tlMetni(tutar: Double): String =
    String.format(Locale.ROOT, "%.2f", tutar).replace('.', ',')

/** `74,67–75,00 TL`; markalar aynıysa `46,50 TL`. */
fun fiyatMetni(fiyat: ClosedFloatingPointRange<Double>): String {
    val (alt, ust) = tlMetni(fiyat.start) to tlMetni(fiyat.endInclusive)
    return if (alt == ust) "$alt TL" else "$alt–$ust TL"
}

/**
 * `▲ 2,30 TL zam · 24 Ara` ve kısası `▲ 2,30 TL · 24 Ara`, uzundan kısaya: dar
 * widget'ta tarih kesilmesin diye sözcük düşer, ok ve renk kalır.
 */
fun degisimMetinleri(degisim: IlFiyati.Degisim): List<String> {
    val (ok, sozcuk) = if (degisim.fark > 0) "▲" to "zam" else "▼" to "indirim"
    val tutar = "$ok ${tlMetni(abs(degisim.fark))} TL"
    val gun = gunMetni(degisim.an)
    return listOf("$tutar $sozcuk · $gun", "$tutar · $gun")
}

/** Türkiye saatiyle gün: `3 Ara`. */
fun gunMetni(an: Instant): String =
    an.atOffset(TSI).let { "${it.dayOfMonth} ${AYLAR[it.monthValue - 1]}" }

/** Türkiye saatiyle `3 Ara 09:05`. Widget seyrek çizilir, "12 dk önce" eskirdi. */
fun anMetni(an: Instant): String =
    gunMetni(an) + an.atOffset(TSI).let { String.format(Locale.ROOT, " %02d:%02d", it.hour, it.minute) }

/** Veritabanındaki yakıt adı → ekrandaki adı. */
fun yakitAdi(yakit: String): String = if (yakit == "Kursunsuz 95") "Benzin" else yakit
