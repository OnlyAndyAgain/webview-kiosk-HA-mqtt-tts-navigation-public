#!/usr/bin/env python3
"""Add native Android TTS and HA dashboard navigation to Webview Kiosk v0.26.26.

This script patches a freshly checked-out upstream source tree and rejects
unexpected source structure. Run: python3 apply_webview_kiosk_tts.py <upstream-dir>
"""
from pathlib import Path
import argparse
import sys

MODEL = Path("app/src/main/java/uk/nktnet/webviewkiosk/config/remote/inbound/InboundCommandMessage.kt")
HANDLER = Path("app/src/main/java/uk/nktnet/webviewkiosk/handlers/RemoteInboundHandler.kt")
MANAGER = Path("app/src/main/java/uk/nktnet/webviewkiosk/managers/NativeTtsManager.kt")
GRADLE = Path("app/build.gradle.kts")
SCREEN = Path("app/src/main/java/uk/nktnet/webviewkiosk/ui/screens/WebviewScreen.kt")

DISCOVERY = Path("app/src/main/java/uk/nktnet/webviewkiosk/config/mqtt/HomeAssistantDiscovery.kt")
CATALOG_TEST = Path("app/src/test/java/uk/nktnet/webviewkiosk/config/mqtt/HomeAssistantCatalogTest.kt")

DISCOVERY_TEST = Path("app/src/test/java/uk/nktnet/webviewkiosk/config/mqtt/HomeAssistantDiscoveryTest.kt")

MODEL_ADDITION = '''@Serializable
@SerialName("speak")
data class InboundSpeakCommand(
    override val messageId: String? = null,
    override val targetInstances: Set<String>? = null,
    override val targetUsernames: Set<String>? = null,
    // Speech should not count as a user interaction or wake the screen.
    override val interact: Boolean = false,
    override val wakeScreen: Boolean = false,
    val data: SpeakData,
) : InboundCommandMessage {
    @Serializable
    data class SpeakData(val text: String, val queue: Boolean = false)

    override fun toString() = "speak"
}

'''

NAV_MODEL_ADDITION = '''@Serializable
@SerialName("navigate")
data class InboundNavigateCommand(
    override val messageId: String? = null,
    override val targetInstances: Set<String>? = null,
    override val targetUsernames: Set<String>? = null,
    override val interact: Boolean = true,
    override val wakeScreen: Boolean = false,
    val data: NavigateData,
) : InboundCommandMessage {
    @Serializable data class NavigateData(val path: String)

    override fun toString() = "navigate"
}

'''

NAV_SCREEN_ADDITION = '''                    is InboundNavigateCommand -> {
                        // Only sibling dashboard views; never load a new document.
                        val path = command.data.path
                        val current = webView.url?.let {
                            runCatching { java.net.URI(it) }.getOrNull()
                        }
                        val dashboard = current?.path
                            ?.trim('/')
                            ?.substringBefore('/')
                            .orEmpty()
                        if (
                            current == null ||
                            current.scheme !in listOf("http", "https") ||
                            current.host == null ||
                            !dashboard.matches(Regex("[A-Za-z0-9_-]+")) ||
                            !path.startsWith("./") ||
                            !path.removePrefix("./").matches(Regex("[A-Za-z0-9_-]+"))
                        ) {
                            android.util.Log.w("KioskNavigate", "Invalid dashboard navigation")
                        } else {
                            val route = "/"+dashboard+"/"+path.removePrefix("./")
                            val target = java.net.URI(
                                current.scheme, current.authority, route, null, null
                            ).toString()
                            val blocked = getBlockInfo(
                                target, blacklistRegexes, whitelistRegexes, userSettings
                            ).second != null ||
                                WebViewBlocker.shouldBlockDocument(target, "GET", contentBlocker) ||
                                WebViewBlocker.documentUrl(target, "GET", contentBlocker) != target
                            if (blocked) {
                                android.util.Log.w("KioskNavigate", "Navigation blocked by policy")
                            } else {
                                val destination = org.json.JSONObject.quote(target)
                                // HA intercepts same-origin link clicks and calls its own
                                // navigate(), retaining its history and unsaved-edit guards.
                                val script = """
                                    (function () {
                                      var ha = document.querySelector('home-assistant');
                                      var url = new URL($destination);
                                      if (!ha || !ha.hass || !document.body ||
                                          url.origin !== location.origin ||
                                          url.pathname.split('/')[1] !== location.pathname.split('/')[1]) {
                                        return 'not-ready';
                                      }
                                      if (location.pathname === url.pathname &&
                                          !location.search && !location.hash) return 'already-there';
                                      var link = document.createElement('a');
                                      link.href = url.href;
                                      link.style.display = 'none';
                                      var handled = false;
                                      var event = new MouseEvent('click', {
                                        bubbles: true, cancelable: true, composed: true,
                                        button: 0
                                      });
                                      // HA's existing window listener runs first. Cancel
                                      // the browser fallback even if HA fails to intercept.
                                      function stopFallback(e) {
                                        if (e !== event) return;
                                        handled = e.defaultPrevented;
                                        e.preventDefault();
                                      }
                                      window.addEventListener('click', stopFallback);
                                      document.body.appendChild(link);
                                      try { link.dispatchEvent(event); }
                                      finally {
                                        window.removeEventListener('click', stopFallback);
                                        link.remove();
                                      }
                                      return handled ? 'dispatched' : 'not-handled';
                                    })()
                                """.trimIndent()
                                webView.evaluateJavascript(script) { result ->
                                    android.util.Log.d("KioskNavigate", "HA navigation: "+result)
                                }
                            }
                        }
                    }
'''

TTS_MANAGER = '''package uk.nktnet.webviewkiosk.managers

import android.content.Context
import android.os.Handler
import android.os.Looper
import android.speech.tts.TextToSpeech
import android.util.Log
import java.util.ArrayDeque
import java.util.UUID

/**
 * Synthesizes incoming MQTT text using the device's installed Android TTS engine.
 * It does not download audio files, alter the WebView, or wake the screen.
 */
object NativeTtsManager {
    private const val TAG = "NativeTtsManager"
    private const val MAX_PENDING = 10
    private val main = Handler(Looper.getMainLooper())
    private val pending = ArrayDeque<Pair<String, Boolean>>()
    private var engine: TextToSpeech? = null
    private var ready = false

    fun speak(context: Context, text: String, queue: Boolean = false) {
        val message = text.trim()
        if (message.isEmpty() || message.length > TextToSpeech.getMaxSpeechInputLength()) {
            Log.w(TAG, "Ignoring empty or overlong TTS message")
            return
        }
        main.post {
            if (ready) {
                speakNow(message, queue)
            } else {
                if (pending.size >= MAX_PENDING) pending.removeFirst()
                pending.addLast(message to queue)
                if (engine == null) initialize(context.applicationContext)
            }
        }
    }

    private fun initialize(context: Context) {
        // TTS can call onInit from another thread: marshal back to main.
        engine = TextToSpeech(context) { status ->
            main.post {
                if (status == TextToSpeech.SUCCESS && engine != null) {
                    ready = true
                    while (pending.isNotEmpty()) {
                        val (text, queue) = pending.removeFirst()
                        speakNow(text, queue)
                    }
                } else {
                    Log.e(TAG, "TTS initialization failed: $status")
                    pending.clear()
                    engine?.shutdown()
                    engine = null
                    ready = false
                }
            }
        }
    }

    private fun speakNow(text: String, queue: Boolean) {
        val tts = engine ?: return
        val mode = if (queue) TextToSpeech.QUEUE_ADD else TextToSpeech.QUEUE_FLUSH
        val result = tts.speak(text, mode, null, UUID.randomUUID().toString())
        if (result == TextToSpeech.ERROR) Log.e(TAG, "TTS speak() failed")
    }
}
'''

def replace_once(source: str, marker: str, replacement: str, path: Path) -> str:
    count = source.count(marker)
    if count != 1:
        raise ValueError(f"{path}: expected exactly one {marker!r}; found {count}")
    return source.replace(marker, replacement, 1)

def patch(root: Path, check_only: bool) -> None:
    paths = (MODEL, HANDLER, GRADLE, SCREEN, DISCOVERY, CATALOG_TEST, DISCOVERY_TEST)
    for path in paths:
        if not (root / path).is_file():
            raise FileNotFoundError(root / path)
    if (root / MANAGER).exists():
        raise ValueError("TTS manager already exists; refusing to double-patch")

    src = {p: (root / p).read_text(encoding="utf-8") for p in paths}
    dst = dict(src)
    dst[MODEL] = replace_once(
        src[MODEL],
        '@Serializable\n@SerialName("set_volume")',
        MODEL_ADDITION + '@Serializable\n@SerialName("set_volume")',
        MODEL,
    )
    dst[HANDLER] = replace_once(
        src[HANDLER],
        'import uk.nktnet.webviewkiosk.config.remote.inbound.InboundSetVolumeCommand',
        'import uk.nktnet.webviewkiosk.config.remote.inbound.InboundSpeakCommand\n'
        'import uk.nktnet.webviewkiosk.config.remote.inbound.InboundSetVolumeCommand',
        HANDLER,
    )
    dst[HANDLER] = replace_once(
        dst[HANDLER],
        'import uk.nktnet.webviewkiosk.managers.MqttManager',
        'import uk.nktnet.webviewkiosk.managers.MqttManager\n'
        'import uk.nktnet.webviewkiosk.managers.NativeTtsManager',
        HANDLER,
    )
    dst[HANDLER] = replace_once(
        dst[HANDLER],
        'is InboundSetVolumeCommand -> {',
        '''is InboundSpeakCommand -> {
                NativeTtsManager.speak(
                    context.applicationContext, command.data.text, command.data.queue
                )
            }
            is InboundSetVolumeCommand -> {''',
        HANDLER,
    )
    dst[MODEL] = replace_once(
        dst[MODEL],
        '@Serializable\n@SerialName("search")',
        NAV_MODEL_ADDITION + '@Serializable\n@SerialName("search")',
        MODEL,
    )
    dst[SCREEN] = replace_once(
        src[SCREEN],
        'import uk.nktnet.webviewkiosk.config.remote.inbound.InboundGoToUrlCommand',
        'import uk.nktnet.webviewkiosk.config.remote.inbound.InboundGoToUrlCommand\n'
        'import uk.nktnet.webviewkiosk.config.remote.inbound.InboundNavigateCommand',
        SCREEN,
    )
    dst[SCREEN] = replace_once(
        dst[SCREEN],
        '                    is InboundGoToUrlCommand -> customLoadUrl(command.data.url)\n',
        '                    is InboundGoToUrlCommand -> customLoadUrl(command.data.url)\n'
        + NAV_SCREEN_ADDITION,
        SCREEN,
    )
    # Distinct app ID allows installation alongside other kiosk variants.
    dst[GRADLE] = replace_once(
        src[GRADLE],
        'applicationId = "uk.nktnet.webviewkiosk"',
        'applicationId = "uk.nktnet.webviewkiosk.community"',
        GRADLE,
    )

    # Register the two new wire commands in Home Assistant MQTT discovery.
    dst[DISCOVERY] = replace_once(
        src[DISCOVERY],
        "                Triple(\"go_to_url\", \"Go to URL\", \"url\"),\n",
        "                Triple(\"go_to_url\", \"Go to URL\", \"url\"),\n                Triple(\"speak\", \"Speak\", \"text\"),\n                Triple(\"navigate\", \"Navigate dashboard view\", \"path\"),\n",
        DISCOVERY,
    )
    # Preserve complete catalogue coverage and verify both new command templates.
    dst[CATALOG_TEST] = replace_once(
        src[CATALOG_TEST],
        "        assertEquals(18, commandNames.size)\n",
        "        assertEquals(20, commandNames.size)\n        for ((command, field) in listOf(\"speak\" to \"text\", \"navigate\" to \"path\")) {\n            val entity = components.getValue(command).jsonObject\n            assertEquals(\"text\", entity.getValue(\"platform\").jsonPrimitive.content)\n            assertEquals(discovery.commandTopic, entity.getValue(\"command_topic\").jsonPrimitive.content)\n            assertEquals(\"false\", entity.getValue(\"retain\").jsonPrimitive.content)\n            assertEquals(\n                \"{{ {\\\"command\\\":\\\"$command\\\",\\\"targetInstances\\\":[\\\"instance-a\\\"],\\\"data\\\":{\\\"$field\\\":value}} | tojson }}\",\n                entity.getValue(\"command_template\").jsonPrimitive.content,\n            )\n        }\n",
        CATALOG_TEST,
    )

    # Two additional discovery entities must retain unique IDs and safe envelopes.
    dst[DISCOVERY_TEST] = replace_once(
        src[DISCOVERY_TEST],
        "        assertEquals(38, components.size)\n",
        "        assertEquals(40, components.size)\n",
        DISCOVERY_TEST,
    )
    dst[DISCOVERY_TEST] = replace_once(
        dst[DISCOVERY_TEST],
        "                Triple(\"notification_message\", \"notify\", \"contentText\"),\n",
        "                Triple(\"notification_message\", \"notify\", \"contentText\"),\n                Triple(\"speak\", \"speak\", \"text\"),\n                Triple(\"navigate\", \"navigate\", \"path\"),\n",
        DISCOVERY_TEST,
    )

    if check_only:
        print("All upstream source compatibility checks passed.")
        return

    for path, data in dst.items():
        (root / path).write_text(data, encoding="utf-8")
    (root / MANAGER).parent.mkdir(parents=True, exist_ok=True)
    (root / MANAGER).write_text(TTS_MANAGER, encoding="utf-8")
    print("Patch applied: uk.nktnet.webviewkiosk.community")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    try:
        patch(args.source.resolve(), check_only=args.check)
    except (ValueError, FileNotFoundError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)
