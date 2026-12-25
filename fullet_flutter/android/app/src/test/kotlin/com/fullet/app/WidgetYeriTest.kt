package com.fullet.app

import org.junit.Assert.assertEquals
import org.junit.Test

class WidgetYeriTest {
    private val taze = listOf(AltSatir.DEGISIM to 17f, AltSatir.DOGRULAMA to 29f)

    @Test
    fun `yer daralınca önce sondaki satır gizlenir`() {
        assertEquals(setOf(AltSatir.DEGISIM, AltSatir.DOGRULAMA), sigdir(46f, taze))
        assertEquals(setOf(AltSatir.DEGISIM), sigdir(45f, taze))
        assertEquals(emptySet<AltSatir>(), sigdir(16f, taze))
        assertEquals("fiyata bile yetmiyor", emptySet<AltSatir>(), sigdir(-5f, taze))
    }

    @Test
    fun `eski fiyatta doğrulama kalır, son değişim gider`() {
        assertEquals(setOf(AltSatir.DOGRULAMA), sigdir(45f, taze.reversed()))
        // Uzun uyarı sığmazsa kısa satır yine yazılır; uyarı başlığa geçer.
        assertEquals(setOf(AltSatir.DEGISIM), sigdir(20f, taze.reversed()))
    }

    @Test
    fun `eski fiyatın uyarısı satırda ya da başlıkta hep vardır`() {
        assertEquals(false, uyariBaslikta(taze = false, setOf(AltSatir.DOGRULAMA)))
        assertEquals(true, uyariBaslikta(taze = false, setOf(AltSatir.DEGISIM)))
        assertEquals(true, uyariBaslikta(taze = false, emptySet()))
        assertEquals("taze fiyatta uyarı olmaz", false, uyariBaslikta(taze = true, emptySet()))
    }

    @Test
    fun `değişim satırı dar yerde kısa yazılışa geçer`() {
        val yazilislar = listOf("uzun" to 130f, "kısa" to 100f)
        assertEquals("uzun", ilkSigan(130f, yazilislar))
        assertEquals("kısa", ilkSigan(129f, yazilislar))
        assertEquals("kısa", ilkSigan(50f, yazilislar))
    }
}
