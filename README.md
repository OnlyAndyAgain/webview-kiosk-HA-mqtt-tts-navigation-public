# webview-kiosk-HA-mqtt-tts-navigation-public

An unofficial community build of [Webview Kiosk](https://github.com/nktnet1/webview-kiosk), with native Android MQTT speech and in-place Home Assistant dashboard navigation. Original features are retained. Free to use, modify and redistribute under AGPL-3.0-or-later, including commercial use under that licence.

## Get started
- [Download APK and corresponding source](https://github.com/OnlyAndyAgain/webview-kiosk-HA-mqtt-tts-navigation-public/releases) (available after successful build).
- [Installation, MQTT broker setup, kiosk configuration and troubleshooting](docs/setup.md).
- [25 copy-and-paste Home Assistant MQTT actions](docs/commands.md).
- [Ready-to-adapt Home Assistant scripts](examples/scripts.yaml) and [automations](examples/automations.yaml).
- [Original Webview Kiosk documentation](https://webviewkiosk.nktnet.uk/docs/).

## Added features
**speak** invokes Android native TTS rather than downloading an HA-generated audio file. Queue or interrupt speech. **set_tts_volume** changes the persistent speech-only output gain (0–100%) without modifying Android media/system volume; Home Assistant MQTT discovery includes a separate TTS volume slider. See [TTS volume](docs/commands.md#tts-volume). **navigate** changes sibling views within the current HA dashboard using HA's existing navigation handlers, without reloading the document. Existing URL filtering remains active. No full-page fallback if HA fails to intercept. Use go_to_url for a different dashboard or site.

## MQTT receiver resilience

Enable **MQTT → Use Foreground Service** and **Automatic Reconnect** (under MQTT connection settings) for background recovery:

- Android's network-availability callback releases the current MQTT retry delay immediately when connectivity returns. It does not disconnect a healthy connection or create a second connection.
- After three consecutive disconnect/failure cycles without a successful connection, the old reconnect loop is cancelled and a fresh MQTT client is created. A successful connection resets the failure count. Command and Home Assistant subscriptions are restored.
- If MQTT and its foreground service are enabled, the receiver starts on Android's boot-completed broadcast, after normal device startup. It does not open the kiosk UI or wake the display. A force-stopped app, Android background restrictions or some manufacturer policies can prevent this.
- Automatic reconnection continues to follow the existing setting (enabled by default). Disabling MQTT or its foreground service stops the corresponding automatic recovery; an explicit disconnect cancels pending retries. Existing foreground-service CPU wake-lock behaviour is unchanged: no new wake lock or steady-state polling is introduced.

For a practical check, turn off Wi-Fi/mobile data with the screen off, restore connectivity and send a non-retained MQTT speech command. Also test a broker outage and a normal reboot. Check the existing MQTT debug log for the client-rebuild entry. On devices with aggressive battery management, allow unrestricted background operation if needed.

## Battery life: CCTV and video views

Live camera streams and video cards can continue using network and decoding resources while a dashboard view is left open, potentially even after the screen is switched off. In testing on an Android wrist terminal, the device cooled noticeably after returning it to a lightweight navigation view. The battery savings have not yet been quantified.

For battery-powered devices, use a Home Assistant automation with a single 30-second inactivity timeout:

- Restart the timer when a video view is selected manually or by Home Assistant.
- Respect genuine screen interaction: postpone the return until 30 seconds after the last interaction. The kiosk MQTT `get_status` response includes `lastInteractionTime` (Unix milliseconds); URL changes can be detected using `url_changed` events. Remote navigation can count as interaction using `interact: true`.
- Automatic scrolling alone should not restart the inactivity timer; optionally restart it when a new recording is ready for review.
- On expiry, navigate back to a lightweight menu view in the same dashboard using `navigate`, without waking the screen or counting the return as interaction (`wakeScreen: false`, `interact: false`). Let the normal Android screen timeout (15 seconds in the test setup) take over.
- Cancel the timer when the menu is active; leave non-video views alone if appropriate.

This is an optional Home Assistant-side power-saving strategy, not an automatic feature of the APK. Dashboard paths, MQTT topics and automation logic must be adapted to each installation. Actual savings depend on the device, dashboard and camera cards.

## Build from source
Pinned upstream: v0.26.26, commit e2268757c0131f94fd42ce508cc4fc17957a86d9. Requires Python 3, JDK 21, Android SDK platform platforms;android-37.0 and upstream Gradle dependencies. Clone this repository (or download its source), then from its root:

```sh
git clone https://github.com/nktnet1/webview-kiosk.git
git -C webview-kiosk checkout e2268757c0131f94fd42ce508cc4fc17957a86d9
python3 apply_webview_kiosk_tts.py webview-kiosk --check
python3 apply_webview_kiosk_tts.py webview-kiosk
cd webview-kiosk
./gradlew :app:assembleDebug
```

APK output: app/build/outputs/apk/debug/. Package ID uk.nktnet.webviewkiosk.community.debug. Experimental debug build, not Google Play release. Debug keys can differ between builds; matching signatures are required for in-place updates. This project does not distribute private signing keys. The workflow publishes a matching patched-source archive and checksums.

## Credits and licence
Original Webview Kiosk by nktnet1 and contributors. Independent modification, not an official upstream release or endorsement. Modified November 2026: native TTS, dashboard navigation and patch/build tooling. December 2026: separate community application ID, setup documentation, independent MQTT TTS volume and receiver recovery. Copyright © 2026 OnlyAndyAgain for copyrightable original modifications. See [NOTICE](NOTICE) and [LICENSE](LICENSE). The original and modified application are AGPL-3.0-or-later; preserve upstream notices and provide corresponding source where required. Third-party components retain their respective licences.

## Support
Shared as-is without warranty. This is not a supported project; the maintainer does not undertake to respond to support requests, feature requests or pull requests. You are welcome to maintain your own copy.

## Build requests

Ordinary code commits do not request APK builds. Only dispatch the build workflow or change `.github/requests/build.txt` on main when the owner explicitly requests a build. Any future emulator job must be explicitly requested and consume the existing APK artifact rather than compile a second APK.
