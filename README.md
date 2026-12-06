# webview-kiosk-HA-mqtt-tts-navigation-public

An unofficial community build of [Webview Kiosk](https://github.com/nktnet1/webview-kiosk), with native Android MQTT speech and in-place Home Assistant dashboard navigation. Original features are retained. Free to use, modify and redistribute under AGPL-3.0-or-later, including commercial use under that licence.

## Get started
- [Download APK and corresponding source](https://github.com/OnlyAndyAgain/webview-kiosk-HA-mqtt-tts-navigation-public/releases) (available after successful build).
- [Installation, MQTT broker setup, kiosk configuration and troubleshooting](docs/setup.md).
- [24 copy-and-paste Home Assistant MQTT actions](docs/commands.md).
- [Ready-to-adapt Home Assistant scripts](examples/scripts.yaml) and [automations](examples/automations.yaml).
- [Original Webview Kiosk documentation](https://webviewkiosk.nktnet.uk/docs/).

## Added features
**speak** invokes Android native TTS rather than downloading an HA-generated audio file. Queue or interrupt speech. **navigate** changes sibling views within the current HA dashboard using HA's existing navigation handlers, without reloading the document. Existing URL filtering remains active. No full-page fallback if HA fails to intercept. Use go_to_url for a different dashboard or site.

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
Original Webview Kiosk by nktnet1 and contributors. Independent modification, not an official upstream release or endorsement. Modified November 2026: native TTS, dashboard navigation and patch/build tooling. December 2026: separate community application ID and setup documentation. Copyright © 2026 OnlyAndyAgain for copyrightable original modifications. See [NOTICE](NOTICE) and [LICENSE](LICENSE). The original and modified application are AGPL-3.0-or-later; preserve upstream notices and provide corresponding source where required. Third-party components retain their respective licences.

## Support
Shared as-is without warranty. This is not a supported project; the maintainer does not undertake to respond to support requests, feature requests or pull requests. You are welcome to maintain your own copy.
