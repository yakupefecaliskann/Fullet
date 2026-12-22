package com.fullet.app

import io.flutter.embedding.android.FlutterActivity

class MainActivity : FlutterActivity() {
    /** İl ya da yakıt değişmiş olabilir: ana ekrandaki widget'lar uysun. */
    override fun onStop() {
        super.onStop()
        FiyatWidget.ciz(this)
    }
}
