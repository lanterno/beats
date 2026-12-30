package com.beats.beats_companion

import io.flutter.embedding.android.FlutterActivity

class MainActivity : FlutterActivity() {
    /**
     * Since Flutter 3.50 a release build ignores the `route` extra of an intent
     * the app did not send itself, so that no other app can push it to a screen.
     * The emulator smoke test (smoke-test.sh) is such a sender. It is let through
     * for sample data alone, which reads no account and which anybody can open
     * from the pairing screen (_launchSample in lib/main.dart).
     */
    override fun getInitialRoute(): String? = sampleRoute() ?: super.getInitialRoute()

    private fun sampleRoute(): String? =
        // Another app's extras can fail to unpack; that is no route, not a crash.
        runCatching { intent?.getStringExtra("route") }.getOrNull()
            ?.takeIf { it == "/sample" || it.startsWith("/sample/") }
}
