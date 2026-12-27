package com.fullet.app

import android.content.Context
import android.view.accessibility.AccessibilityManager
import io.flutter.plugin.common.EventChannel

/** Ekran okuyucunun dokunarak gezinmesi açık mı; değiştikçe yeniden bildirir. */
internal class DokunarakGezinme(context: Context) : EventChannel.StreamHandler {
    private val yonetici = context.getSystemService(AccessibilityManager::class.java)
    private var dinleyici: AccessibilityManager.TouchExplorationStateChangeListener? = null

    override fun onListen(arguments: Any?, events: EventChannel.EventSink) {
        dinleyici = AccessibilityManager.TouchExplorationStateChangeListener { events.success(it) }
            .also(yonetici::addTouchExplorationStateChangeListener)
        events.success(yonetici.isTouchExplorationEnabled)
    }

    override fun onCancel(arguments: Any?) = birak()

    fun birak() {
        dinleyici?.let(yonetici::removeTouchExplorationStateChangeListener)
        dinleyici = null
    }
}
