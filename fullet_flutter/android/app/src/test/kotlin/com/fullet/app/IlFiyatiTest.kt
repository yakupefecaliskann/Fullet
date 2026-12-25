package com.fullet.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.time.Instant

class IlFiyatiTest {
    /** Üreticinin (scraper) yazdığı dosya; Dart sözleşme testi de bunu okur. */
    private val sozlesme = File("../../test/data/yayin/sozlesme/istanbul.json").readText()

    private fun dosya(vararg markalar: String, surum: Int = 1) =
        """{"surum":$surum,"olusturma":"2026-12-22T03:31:05Z","il":"ISTANBUL","ad":"İstanbul",
            "yakitlar":{"Motorin":[${markalar.joinToString(",")}]}}"""

    private fun marka(fiyat: Double, dogrulama: String? = null, fark: Double? = null, tarih: String? = null) =
        """{"marka":"M","fiyat":$fiyat,"son_dogrulama":${dogrulama?.let { "\"$it\"" }},
            "son_degisim":${fark?.let { """{"fark":$it,"tarih":"$tarih"}""" }}}"""

    @Test
    fun `üreticinin dosyası okunur`() {
        val motorin = IlFiyati.coz(sozlesme, "Motorin")!!
        assertEquals("İstanbul", motorin.ilAdi)
        assertEquals(87.0..87.9, motorin.fiyat)
        assertEquals(2.1, motorin.degisim!!.fark, 0.0)
        assertNull(IlFiyati.coz(sozlesme, "Bilinmeyen")!!.fiyat)
    }

    @Test
    fun `en eski doğrulama ve son günün alt medyan farkı`() {
        val ozet = IlFiyati.coz(
            dosya(
                marka(61.5),
                marka(61.89, "2026-12-22T03:24:41Z", 1.2, "2026-12-20T21:00:00Z"),
                marka(61.8, "2026-12-22T01:00:00Z", 1.19, "2026-12-21T09:00:00Z"),
                marka(61.7, null, -5.0, "2026-12-08T09:00:00Z"),
            ),
            "Motorin",
        )!!
        assertEquals(61.5..61.89, ozet.fiyat)
        assertEquals(Instant.parse("2026-12-22T01:00:00Z"), ozet.dogrulama)
        // 20 Aralık 21.00Z Türkiye'de 21 Aralık'tır: iki değişim aynı gün.
        assertEquals(IlFiyati.Degisim(1.19, Instant.parse("2026-12-21T09:00:00Z")), ozet.degisim)
    }

    @Test
    fun `bozuk ya da başka sürüm dosya yok sayılır`() {
        assertNull(IlFiyati.coz("<html>", "Motorin"))
        assertNull(IlFiyati.coz(dosya(surum = 2), "Motorin"))
        assertNull(IlFiyati.coz(dosya(marka(61.5, "dün")), "Motorin"))
        assertNull(IlFiyati.coz("""{"surum":1}""", "Motorin"))
    }

    @Test
    fun `18 saatten eski ya da bilinmeyen doğrulama taze değil`() {
        val an = Instant.parse("2026-12-22T00:00:00Z")
        val ozet = IlFiyati.coz(dosya(marka(61.5, "$an")), "Motorin")!!
        assertTrue(ozet.tazeMi(an.plusSeconds(18 * 3600)))
        assertFalse(ozet.tazeMi(an.plusSeconds(18 * 3600 + 1)))
        assertFalse(IlFiyati.coz(dosya(marka(61.5)), "Motorin")!!.tazeMi(an))
    }

    @Test
    fun `metinler uygulamadakiyle aynı biçimde`() {
        assertEquals("74,67–75,00 TL", fiyatMetni(74.67..75.0))
        assertEquals("46,50 TL", fiyatMetni(46.5..46.5))
        val an = Instant.parse("2026-12-31T21:05:00Z")
        assertEquals("1 Oca", gunMetni(an))
        assertEquals("1 Oca 00:05", anMetni(an))
        assertEquals("Benzin", yakitAdi("Kursunsuz 95"))
    }

    @Test
    fun `değişim uzundan kısaya yazılır`() {
        val an = Instant.parse("2026-12-23T21:29:00Z")
        assertEquals(
            listOf("▲ 2,30 TL zam · 24 Ara", "▲ 2,30 TL · 24 Ara"),
            degisimMetinleri(IlFiyati.Degisim(2.3, an)),
        )
        assertEquals(
            listOf("▼ 1,05 TL indirim · 24 Ara", "▼ 1,05 TL · 24 Ara"),
            degisimMetinleri(IlFiyati.Degisim(-1.05, an)),
        )
    }
}
