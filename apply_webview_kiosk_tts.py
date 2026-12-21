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
STATUS = Path("app/src/main/java/uk/nktnet/webviewkiosk/utils/getStatus.kt")
MQTT = Path("app/src/main/java/uk/nktnet/webviewkiosk/managers/MqttManager.kt")
HA_SESSION = Path("app/src/main/java/uk/nktnet/webviewkiosk/managers/HomeAssistantMqttSession.kt")
MQTT_SERVICE = Path("app/src/main/java/uk/nktnet/webviewkiosk/services/MqttForegroundService.kt")
MANIFEST = Path("app/src/main/AndroidManifest.xml")
BOOT_RECEIVER = Path("app/src/main/java/uk/nktnet/webviewkiosk/services/MqttBootReceiver.kt")
RECOVERY_ATTEMPTS = Path("app/src/main/java/uk/nktnet/webviewkiosk/managers/MqttRecoveryAttempts.kt")
RECOVERY_TEST = Path("app/src/test/java/uk/nktnet/webviewkiosk/managers/MqttRecoveryAttemptsTest.kt")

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

VOLUME_MODEL_ADDITION = '''@Serializable
@SerialName("set_tts_volume")
data class InboundSetTtsVolumeCommand(
    override val messageId: String? = null,
    override val targetInstances: Set<String>? = null,
    override val targetUsernames: Set<String>? = null,
    override val interact: Boolean = false,
    override val wakeScreen: Boolean = false,
    val data: VolumeData,
) : InboundCommandMessage {
    /** Native TTS gain, from 0 to 100 percent, independent of media volume. */
    @Serializable data class VolumeData(val volume: Int)

    override fun toString() = "set_tts_volume"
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
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.util.Log
import java.util.ArrayDeque
import java.util.UUID

/** Private per-utterance gain; never changes an Android audio stream. */
object NativeTtsVolume {
    private const val PREFS = "native_tts"
    private const val KEY = "volume_percentage"

    private fun preferences(context: Context) =
        context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun get(context: Context): Int =
        preferences(context).getInt(KEY, 100).coerceIn(0, 100)

    fun set(context: Context, volume: Int) {
        preferences(context).edit().putInt(KEY, volume.coerceIn(0, 100)).apply()
    }

    fun speechParameters(context: Context) = Bundle().apply {
        putFloat(TextToSpeech.Engine.KEY_PARAM_VOLUME, get(context) / 100f)
    }
}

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
    private lateinit var appContext: Context

    fun speak(context: Context, text: String, queue: Boolean = false) {
        val message = text.trim()
        if (message.isEmpty() || message.length > TextToSpeech.getMaxSpeechInputLength()) {
            Log.w(TAG, "Ignoring empty or overlong TTS message")
            return
        }
        main.post {
            appContext = context.applicationContext
            if (ready) {
                speakNow(message, queue)
            } else {
                if (pending.size >= MAX_PENDING) pending.removeFirst()
                pending.addLast(message to queue)
                if (engine == null) initialize(appContext)
            }
        }
    }

    private fun initialize(context: Context) {
        // TTS can call onInit from another thread: marshal back to main.
        engine = TextToSpeech(context) { status ->
            main.post {
                if (status == TextToSpeech.SUCCESS && engine != null) {
                    engine?.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                        override fun onStart(utteranceId: String?) {
                            Log.d(TAG, "TTS utterance started")
                        }
                        override fun onDone(utteranceId: String?) {
                            Log.d(TAG, "TTS utterance completed")
                        }
                        @Suppress("DEPRECATION")
                        override fun onError(utteranceId: String?) {
                            Log.e(TAG, "TTS utterance failed")
                        }
                    })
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
        val params = NativeTtsVolume.speechParameters(appContext)
        Log.d(TAG, "TTS utterance gain: ${params.getFloat(TextToSpeech.Engine.KEY_PARAM_VOLUME)}")
        val result = tts.speak(
            text, mode, params,
            UUID.randomUUID().toString()
        )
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
    paths = (MODEL, HANDLER, GRADLE, SCREEN, DISCOVERY, CATALOG_TEST, DISCOVERY_TEST, STATUS, MQTT, HA_SESSION, MQTT_SERVICE, MANIFEST)
    for path in paths:
        if not (root / path).is_file():
            raise FileNotFoundError(root / path)
    for path in (BOOT_RECEIVER, RECOVERY_ATTEMPTS, RECOVERY_TEST):
        if (root / path).exists():
            raise ValueError(f"{path}: recovery source already exists; refusing to double-patch")
    if (root / MANAGER).exists():
        raise ValueError("TTS manager already exists; refusing to double-patch")

    src = {p: (root / p).read_text(encoding="utf-8") for p in paths}
    dst = dict(src)
    dst[MODEL] = replace_once(
        src[MODEL],
        '@Serializable\n@SerialName("set_volume")',
        MODEL_ADDITION + VOLUME_MODEL_ADDITION + '@Serializable\n@SerialName("set_volume")',
        MODEL,
    )
    dst[HANDLER] = replace_once(
        src[HANDLER],
        'import uk.nktnet.webviewkiosk.config.remote.inbound.InboundSetVolumeCommand',
        'import uk.nktnet.webviewkiosk.config.remote.inbound.InboundSpeakCommand\n'
        'import uk.nktnet.webviewkiosk.config.remote.inbound.InboundSetTtsVolumeCommand\n'
        'import uk.nktnet.webviewkiosk.config.remote.inbound.InboundSetVolumeCommand',
        HANDLER,
    )
    dst[HANDLER] = replace_once(
        dst[HANDLER],
        'import uk.nktnet.webviewkiosk.managers.MqttManager',
        'import uk.nktnet.webviewkiosk.managers.MqttManager\n'
        'import uk.nktnet.webviewkiosk.managers.NativeTtsManager\n'
        'import uk.nktnet.webviewkiosk.managers.NativeTtsVolume',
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
            is InboundSetTtsVolumeCommand -> {
                NativeTtsVolume.set(context, command.data.volume)
                MqttManager.refreshHomeAssistantTtsVolume()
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

    # Expose the independent speech level in status responses and HA state.
    dst[STATUS] = replace_once(
        src[STATUS],
        "import uk.nktnet.webviewkiosk.states.UserInteractionStateSingleton",
        "import uk.nktnet.webviewkiosk.states.UserInteractionStateSingleton\n"
        "import uk.nktnet.webviewkiosk.managers.NativeTtsVolume",
        STATUS,
    )
    dst[STATUS] = replace_once(
        dst[STATUS],
        "    val mediaVolumePercentage: Int,\n",
        "    val mediaVolumePercentage: Int,\n"
        "    @OptIn(kotlinx.serialization.ExperimentalSerializationApi::class)\n"
        "    @kotlinx.serialization.EncodeDefault\n"
        "    val ttsVolumePercentage: Int = 100,\n",
        STATUS,
    )
    dst[STATUS] = replace_once(
        dst[STATUS],
        "        mediaVolumePercentage = getMediaVolumePercentage(context),\n",
        "        mediaVolumePercentage = getMediaVolumePercentage(context),\n"
        "        ttsVolumePercentage = NativeTtsVolume.get(context),\n",
        STATUS,
    )
    dst[MQTT] = replace_once(
        src[MQTT],
        "    fun publishVolumeChangedEvent(mediaVolumePercentage: Int) {",
        "    fun refreshHomeAssistantTtsVolume() {\n"
        "        homeAssistantSession?.refreshTtsVolumeState()\n"
        "    }\n\n"
        "    fun publishVolumeChangedEvent(mediaVolumePercentage: Int) {",
        MQTT,
    )
    dst[HA_SESSION] = replace_once(
        src[HA_SESSION],
        "    private fun refreshState() {",
        "    fun refreshTtsVolumeState() {\n"
        "        if (discovery == null || !isActive()) return\n"
        "        scope.launch(Dispatchers.Main) { refreshState() }\n"
        "    }\n\n"
        "    private fun refreshState() {",
        HA_SESSION,
    )

    # Register the two text controls and independent TTS slider in HA discovery.
    dst[DISCOVERY] = replace_once(
        src[DISCOVERY],
        "                Triple(\"go_to_url\", \"Go to URL\", \"url\"),\n",
        "                Triple(\"go_to_url\", \"Go to URL\", \"url\"),\n                Triple(\"speak\", \"Speak\", \"text\"),\n                Triple(\"navigate\", \"Navigate dashboard view\", \"path\"),\n",
        DISCOVERY,
    )
    dst[DISCOVERY] = replace_once(
        dst[DISCOVERY],
        "                commandComponents().forEach { (key, value) -> put(key, value) }",
        r'''                put(
                    "tts_volume",
                    component("number", "tts_volume", "TTS volume") {
                        put("command_topic", commandTopic)
                        put(
                            "command_template",
                            "{{ {\"command\":\"set_tts_volume\",\"targetInstances\":$target,\"data\":{\"volume\":value | int}} | tojson }}",
                        )
                        put("state_topic", stateTopic)
                        put("value_template", "{{ value_json.ttsVolumePercentage }}")
                        put("min", 0)
                        put("max", 100)
                        put("step", 1)
                        put("mode", "slider")
                        put("unit_of_measurement", "%")
                        put("retain", false)
                    },
                )
                commandComponents().forEach { (key, value) -> put(key, value) }''',
        DISCOVERY,
    )
    # Preserve complete catalogue coverage and verify the new command templates.
    dst[CATALOG_TEST] = replace_once(
        src[CATALOG_TEST],
        "        assertEquals(18, commandNames.size)\n",
        "        assertEquals(21, commandNames.size)\n        for ((command, field) in listOf(\"speak\" to \"text\", \"navigate\" to \"path\")) {\n            val entity = components.getValue(command).jsonObject\n            assertEquals(\"text\", entity.getValue(\"platform\").jsonPrimitive.content)\n            assertEquals(discovery.commandTopic, entity.getValue(\"command_topic\").jsonPrimitive.content)\n            assertEquals(\"false\", entity.getValue(\"retain\").jsonPrimitive.content)\n            assertEquals(\n                \"{{ {\\\"command\\\":\\\"$command\\\",\\\"targetInstances\\\":[\\\"instance-a\\\"],\\\"data\\\":{\\\"$field\\\":value}} | tojson }}\",\n                entity.getValue(\"command_template\").jsonPrimitive.content,\n            )\n        }\n",
        CATALOG_TEST,
    )

    dst[CATALOG_TEST] = replace_once(
        dst[CATALOG_TEST],
        '                        "set_volume" -> "media_volume"\n',
        '                        "set_volume" -> "media_volume"\n'
        '                        "set_tts_volume" -> "tts_volume"\n',
        CATALOG_TEST,
    )
    dst[CATALOG_TEST] = replace_once(
        dst[CATALOG_TEST],
        "    private fun variants(descriptor: SerialDescriptor): Set<String> {",
        r'''    @Test
    fun nativeTtsVolumePersistsAndOnlyChangesUtteranceGain() {
        val volume = uk.nktnet.webviewkiosk.managers.NativeTtsVolume
        val prefs = context.getSharedPreferences("native_tts", android.content.Context.MODE_PRIVATE)
        val audio = context.getSystemService(android.content.Context.AUDIO_SERVICE) as android.media.AudioManager
        val stream = android.media.AudioManager.STREAM_MUSIC
        val mediaBefore = audio.getStreamVolume(stream)
        val key = android.speech.tts.TextToSpeech.Engine.KEY_PARAM_VOLUME
        prefs.edit().clear().commit()
        try {
            assertEquals(100, volume.get(context))
            assertEquals(1f, volume.speechParameters(context).getFloat(key), 0f)
            volume.set(context, 40)
            assertEquals(40, prefs.getInt("volume_percentage", -1))
            assertEquals(0.4f, volume.speechParameters(context).getFloat(key), 0f)
            volume.set(context, -1)
            assertEquals(0f, volume.speechParameters(context).getFloat(key), 0f)
            volume.set(context, 101)
            assertEquals(1f, volume.speechParameters(context).getFloat(key), 0f)
            assertEquals(mediaBefore, audio.getStreamVolume(stream))
        } finally {
            prefs.edit().clear().commit()
        }
    }

    private fun variants(descriptor: SerialDescriptor): Set<String> {''',
        CATALOG_TEST,
    )

    # Three additional discovery entities must retain unique IDs and safe envelopes.
    dst[DISCOVERY_TEST] = replace_once(
        src[DISCOVERY_TEST],
        "        assertEquals(38, components.size)\n",
        "        assertEquals(41, components.size)\n",
        DISCOVERY_TEST,
    )
    dst[DISCOVERY_TEST] = replace_once(
        dst[DISCOVERY_TEST],
        "                Triple(\"notification_message\", \"notify\", \"contentText\"),\n",
        "                Triple(\"notification_message\", \"notify\", \"contentText\"),\n                Triple(\"speak\", \"speak\", \"text\"),\n                Triple(\"navigate\", \"navigate\", \"path\"),\n",
        DISCOVERY_TEST,
    )

    dst[DISCOVERY_TEST] = replace_once(
        dst[DISCOVERY_TEST],
        "    @Test\n    fun commandsUseTheExistingWireFormatAndTargetOnlyThisInstance() {",
        r'''    @Test
    fun ttsVolumeHasAnIndependentSliderAndCommand() {
        val entity =
            discovery.payload("", "", "", "1")["components"]!!.jsonObject
                .getValue("tts_volume").jsonObject
        assertEquals("number", entity.getValue("platform").jsonPrimitive.content)
        assertEquals("0", entity.getValue("min").jsonPrimitive.content)
        assertEquals("100", entity.getValue("max").jsonPrimitive.content)
        assertEquals("1", entity.getValue("step").jsonPrimitive.content)
        assertEquals("slider", entity.getValue("mode").jsonPrimitive.content)
        assertEquals("false", entity.getValue("retain").jsonPrimitive.content)
        assertEquals(discovery.commandTopic, entity.getValue("command_topic").jsonPrimitive.content)
        assertEquals(discovery.stateTopic, entity.getValue("state_topic").jsonPrimitive.content)
        assertEquals("{{ value_json.ttsVolumePercentage }}", entity.getValue("value_template").jsonPrimitive.content)
        val template = entity.getValue("command_template").jsonPrimitive.content
        assertEquals(
            "{{ {\"command\":\"set_tts_volume\",\"targetInstances\":[\"instance-a\"],\"data\":{\"volume\":value | int}} | tojson }}",
            template,
        )
        val rendered = template.removePrefix("{{ ").removeSuffix(" | tojson }}")
            .replace("value | int", "40")
        val command = InboundCommandJsonParser.decodeFromString<InboundCommandMessage>(rendered)
        assertTrue(command is uk.nktnet.webviewkiosk.config.remote.inbound.InboundSetTtsVolumeCommand)
        assertEquals(40, (command as uk.nktnet.webviewkiosk.config.remote.inbound.InboundSetTtsVolumeCommand).data.volume)
        assertEquals(setOf("instance-a"), command.targetInstances)
        assertFalse(command.interact)
        assertFalse(command.wakeScreen)
    }

    @Test
    fun commandsUseTheExistingWireFormatAndTargetOnlyThisInstance() {''',
        DISCOVERY_TEST,
    )

    # Recover MQTT without adding another foreground service or wake lock.
    dst[MQTT] = replace_once(dst[MQTT],
        "import java.util.concurrent.atomic.AtomicLong\n",
        "import java.util.concurrent.atomic.AtomicLong\nimport java.util.concurrent.atomic.AtomicReference\n",
        MQTT,
    )
    dst[MQTT] = replace_once(dst[MQTT],
        "    private var disconnectRequestId = 0L\n",
        "    @Volatile private var disconnectRequestId = 0L\n    private val reconnectWake = AtomicReference<Pair<Mqtt5AsyncClient, CompletableFuture<Void>>?>(null)\n    private var initialSubscribedClient: Mqtt5AsyncClient? = null\n",
        MQTT,
    )
    dst[MQTT] = replace_once(dst[MQTT],
        "            pendingCancelConnect.set(false)\n            reconnectCancellation = CompletableFuture()",
        "            pendingCancelConnect.set(false)\n            reconnectWake.set(null)\n            initialSubscribedClient = null\n            reconnectCancellation = CompletableFuture()",
        MQTT,
    )
    dst[MQTT] = replace_once(dst[MQTT],
        "        val stopReconnect = reconnectCancellation\n",
        "        val stopReconnect = reconnectCancellation\n        val recoveryAttempts = MqttRecoveryAttempts()\n",
        MQTT,
    )
    dst[MQTT] = replace_once(dst[MQTT],
        "                // HiveMQ automatically restores registered subscriptions on\n",
        "                val recoveringBeforeInitialSubscribe = recoveryAttempts.hasFailures()\n                recoveryAttempts.connected()\n                // HiveMQ automatically restores registered subscriptions on\n",
        MQTT,
    )
    dst[MQTT] = replace_once(dst[MQTT],
        "                        .also { it.start() }\n                addDebugLog(",
        "                        .also { it.start() }\n                // A first connection that failed has no subscriptions for HiveMQ\n                // to restore. Register them once on the recovered connection.\n                if (recoveringBeforeInitialSubscribe) {\n                    ensureInitialSubscriptions(c)\n                }\n                addDebugLog(",
        MQTT,
    )
    dst[MQTT] = replace_once(dst[MQTT],
        "                    val reconnectDelay = CompletableFuture<Void>()\n",
        "                    val rebuild = recoveryAttempts.failed() && UserSettings(context).mqttUseForegroundService\n                    val requestId = disconnectRequestId\n                    val reconnectDelay = CompletableFuture<Void>()\n                    val wake = builtClient to reconnectDelay\n                    reconnectWake.set(wake)\n",
        MQTT,
    )
    dst[MQTT] = replace_once(dst[MQTT],
        "                    reconnectReady.whenComplete { _, _ -> delayJob.cancel() }\n",
        "                    reconnectReady.whenComplete { _, _ ->\n                        reconnectWake.compareAndSet(wake, null)\n                        delayJob.cancel()\n                    }\n",
        MQTT,
    )
    dst[MQTT] = replace_once(dst[MQTT],
        "                                !config.enabled ||\n                                !UserSettings(context).mqttEnabled\n                        ) {\n                            disconnectedContext.reconnector.reconnect(false)\n                        }\n                    }\n                }\n",
        "                                !config.enabled ||\n                                !UserSettings(context).mqttEnabled ||\n                                !UserSettings(context).mqttAutomaticReconnect ||\n                                requestId != disconnectRequestId\n                        ) {\n                            disconnectedContext.reconnector.reconnect(false)\n                        } else if (rebuild && UserSettings(context).mqttUseForegroundService) {\n                            // Retire the old HiveMQ reconnect loop before replacing it.\n                            disconnectedContext.reconnector.reconnect(false)\n                            rebuildAfterFailures(context, builtClient, requestId)\n                        }\n                    }\n                }\n",
        MQTT,
    )
    dst[MQTT] = replace_once(dst[MQTT],
        "                { subscribeToTopics(c) },",
        "                { ensureInitialSubscriptions(c) },",
        MQTT,
    )
    dst[MQTT] = replace_once(dst[MQTT],
        "    private fun connectClient(\n",
        "    /** Release the existing reconnect delay, without creating a competing connection. */\n    @SuppressLint(\"NewApi\")\n    fun onNetworkAvailable() {\n        val wake = reconnectWake.get() ?: return\n        if (wake.first === client && !pendingCancelConnect.get() && pendingDisconnect == null) {\n            wake.second.complete(null)\n        }\n    }\n\n    private fun rebuildAfterFailures(context: Context, old: Mqtt5AsyncClient, requestId: Long) {\n        scope.launch {\n            // The HiveMQ event loop changes to DISCONNECTED after its callback returns.\n            // Wait only on this failure path, never poll a healthy connection.\n            repeat(100) {\n                synchronized(this@MqttManager) {\n                    val settings = UserSettings(context)\n                    if (client !== old || requestId != disconnectRequestId ||\n                        pendingCancelConnect.get() || pendingDisconnect != null ||\n                        !settings.mqttEnabled || !settings.mqttAutomaticReconnect ||\n                        !settings.mqttUseForegroundService\n                    ) return@launch\n                    if (old.state == MqttClientState.DISCONNECTED) {\n                        addDebugLog(\"recovery\", \"Rebuilding MQTT client after repeated failures\")\n                        connect(context.applicationContext)\n                        return@launch\n                    }\n                }\n                delay(50.milliseconds)\n            }\n            addDebugLog(\"recovery\", \"Retired MQTT client did not reach DISCONNECTED\")\n        }\n    }\n\n    private fun ensureInitialSubscriptions(c: Mqtt5AsyncClient) {\n        synchronized(this) {\n            if (getReadyClient() !== c || initialSubscribedClient === c) return\n            initialSubscribedClient = c\n        }\n        try {\n            subscribeToTopics(c)\n        } catch (e: Exception) {\n            synchronized(this) {\n                if (initialSubscribedClient === c) initialSubscribedClient = null\n            }\n            throw e\n        }\n    }\n\n    private fun connectClient(\n",
        MQTT,
    )
    dst[MQTT_SERVICE] = replace_once(dst[MQTT_SERVICE],
        "import android.os.Build\n",
        "import android.net.ConnectivityManager\nimport android.net.Network\nimport android.net.NetworkCapabilities\nimport android.net.NetworkRequest\nimport android.os.Build\n",
        MQTT_SERVICE,
    )
    dst[MQTT_SERVICE] = replace_once(dst[MQTT_SERVICE],
        "    private lateinit var wakeLock: PowerManager.WakeLock\n",
        "    private lateinit var wakeLock: PowerManager.WakeLock\n    private var networkCallback: ConnectivityManager.NetworkCallback? = null\n",
        MQTT_SERVICE,
    )
    dst[MQTT_SERVICE] = replace_once(dst[MQTT_SERVICE],
        "        messageHost.set(this)\n",
        "        messageHost.set(this)\n        registerNetworkRecovery()\n",
        MQTT_SERVICE,
    )
    dst[MQTT_SERVICE] = replace_once(dst[MQTT_SERVICE],
        "    private fun canHandleRemoteMessages(): Boolean {",
        "    private fun registerNetworkRecovery() {\n        if (networkCallback != null) return\n        val connectivity = getSystemService(CONNECTIVITY_SERVICE) as ConnectivityManager\n        val callback = object : ConnectivityManager.NetworkCallback() {\n            override fun onAvailable(network: Network) {\n                if (canHandleRemoteMessages()) MqttManager.onNetworkAvailable()\n            }\n        }\n        try {\n            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.N) {\n                connectivity.registerDefaultNetworkCallback(callback)\n            } else {\n                connectivity.registerNetworkCallback(\n                    NetworkRequest.Builder()\n                        .addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)\n                        .build(),\n                    callback,\n                )\n            }\n            networkCallback = callback\n        } catch (e: RuntimeException) {\n            Log.w(javaClass.simpleName, \"Could not register MQTT network recovery\", e)\n        }\n    }\n\n    private fun canHandleRemoteMessages(): Boolean {",
        MQTT_SERVICE,
    )
    dst[MQTT_SERVICE] = replace_once(dst[MQTT_SERVICE],
        "        isServiceActive = false\n        // A late cleanup",
        "        isServiceActive = false\n        networkCallback?.let { callback ->\n            try {\n                (getSystemService(CONNECTIVITY_SERVICE) as ConnectivityManager)\n                    .unregisterNetworkCallback(callback)\n            } catch (e: RuntimeException) {\n                Log.w(javaClass.simpleName, \"Could not unregister MQTT network recovery\", e)\n            }\n        }\n        networkCallback = null\n        // A late cleanup",
        MQTT_SERVICE,
    )
    dst[MANIFEST] = replace_once(dst[MANIFEST],
        "    <uses-permission android:name=\"android.permission.ACCESS_NETWORK_STATE\" />",
        "    <uses-permission android:name=\"android.permission.ACCESS_NETWORK_STATE\" />\n    <uses-permission android:name=\"android.permission.RECEIVE_BOOT_COMPLETED\" />",
        MANIFEST,
    )
    dst[MANIFEST] = replace_once(dst[MANIFEST],
        "        <service\n            android:name=\".services.MqttForegroundService\"",
        "        <receiver\n            android:name=\".services.MqttBootReceiver\"\n            android:exported=\"false\">\n            <intent-filter>\n                <action android:name=\"android.intent.action.BOOT_COMPLETED\" />\n            </intent-filter>\n        </receiver>\n\n        <service\n            android:name=\".services.MqttForegroundService\"",
        MANIFEST,
    )
    dst[BOOT_RECEIVER] = "package uk.nktnet.webviewkiosk.services\n\nimport android.content.BroadcastReceiver\nimport android.content.Context\nimport android.content.Intent\nimport android.util.Log\nimport androidx.core.content.ContextCompat\nimport uk.nktnet.webviewkiosk.config.UserSettings\n\n/** Restore only the opted-in MQTT service, never launch the kiosk UI. */\nclass MqttBootReceiver : BroadcastReceiver() {\n    override fun onReceive(context: Context, intent: Intent) {\n        if (intent.action != Intent.ACTION_BOOT_COMPLETED) return\n        val settings = UserSettings(context)\n        if (!settings.mqttEnabled || !settings.mqttUseForegroundService) return\n        try {\n            ContextCompat.startForegroundService(\n                context,\n                Intent(context, MqttForegroundService::class.java),\n            )\n        } catch (e: RuntimeException) {\n            Log.w(\"MqttBootReceiver\", \"Android did not allow MQTT startup\", e)\n        }\n    }\n}\n"
    dst[RECOVERY_ATTEMPTS] = "package uk.nktnet.webviewkiosk.managers\n\nimport java.util.concurrent.atomic.AtomicInteger\n\n/** Count consecutive disconnect/failure cycles for one HiveMQ client. */\ninternal class MqttRecoveryAttempts {\n    private val failures = AtomicInteger(0)\n    fun failed(): Boolean = failures.incrementAndGet() >= 3\n    fun connected() { failures.set(0) }\n    fun hasFailures(): Boolean = failures.get() != 0\n}\n"
    dst[RECOVERY_TEST] = "package uk.nktnet.webviewkiosk.managers\n\nimport org.junit.Assert.assertFalse\nimport org.junit.Assert.assertTrue\nimport org.junit.Test\n\nclass MqttRecoveryAttemptsTest {\n    @Test fun rebuildOnlyAfterThreeConsecutiveFailures() {\n        val attempts = MqttRecoveryAttempts()\n        assertFalse(attempts.hasFailures())\n        assertFalse(attempts.failed())\n        assertTrue(attempts.hasFailures())\n        assertFalse(attempts.failed())\n        assertTrue(attempts.failed())\n        attempts.connected()\n        assertFalse(attempts.hasFailures())\n        assertFalse(attempts.failed())\n        attempts.connected()\n        assertFalse(attempts.failed())\n        assertFalse(attempts.failed())\n        assertTrue(attempts.failed())\n    }\n}\n"

    if check_only:
        print("All upstream source compatibility checks passed.")
        return

    for path, data in dst.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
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
