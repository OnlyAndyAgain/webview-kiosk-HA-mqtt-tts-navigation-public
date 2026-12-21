# Installation and MQTT setup

## 1. Install and configure the kiosk
Download the experimental APK from [Releases](https://github.com/OnlyAndyAgain/webview-kiosk-HA-mqtt-tts-navigation-public/releases) after the first successful build. Compare its SHA-256 against SHA256SUMS.txt (Linux: sha256sum app-debug.apk; Windows: Get-FileHash app-debug.apk -Algorithm SHA256). Android may request permission to install from your browser or file manager; disable that permission afterwards if desired. Minimum upstream Android version is 5.0 (API 21); device/WebView compatibility varies.

The community debug package ID is uk.nktnet.webviewkiosk.community.debug. It is separate from upstream and other variants. Initial builds use a temporary debug signing certificate: updates built with a different certificate require uninstall/reinstall. Back up settings privately first. Open the app and configure your dashboard URL, e.g. http://homeassistant.local:8123/lovelace/home. Use your own address and a restricted HA user where practical. Confirm the dashboard loads before enabling kiosk lock.

## 2. Set up an MQTT broker
On HA OS, install and start the official Mosquitto broker app/add-on via the app/add-on store. Check its log. Create a dedicated non-admin MQTT account with a strong password in HA user settings (Advanced Mode may be necessary). Under Settings → Devices & services, accept MQTT discovery or add the MQTT integration manually. For HA Container or another installation, use an external broker and configure the MQTT integration to connect. See [HA MQTT integration](https://www.home-assistant.io/integrations/mqtt/) and [Mosquitto documentation](https://mosquitto.org/documentation/). No broker credentials are provided by this project.

## 3. Configure MQTT on Android
In the kiosk, Settings → MQTT: enable MQTT. Under Connection:

| Setting | Example |
|---|---|
| Server Host | Broker LAN hostname/IP, no scheme or port |
| Server Port | 1883 on trusted LAN; 8883 for TLS if broker supports it |
| Use TLS | Match broker; enable for encrypted connections |
| Username / Password | Dedicated broker login |
| Client ID | Unique, e.g. kiosk-hallway |
| Use WebSocket | Off for ordinary TCP |
| Automatic Reconnect | On |
| Clean Start | On for normal command use |

Use an address reachable from Android, not internal HA app hostname core-mosquitto. Under MQTT → Topics → Command, set Topic Name to kiosk/hallway/command (upstream default wk/command). QoS 0; Retain Handling Do Not Send (2). Reconnect. Each device should have distinct command topics and client IDs. Isolate request/settings topics too, or disable unnecessary subscriptions using the upstream restrictions. Enable MQTT → Use Foreground Service for wake/background reception. Grant notification permission when requested. If reception stops, check Android battery optimisation and manufacturer restrictions. Wake does not bypass secure screen lock; battery use may increase.

### Background reliability and reboot

Keep **Automatic Reconnect** and **Use Foreground Service** enabled to use the recovery features. A network-availability callback releases an in-progress MQTT retry delay; three consecutive disconnect/failure cycles cause the client to be reconstructed, with a successful connection resetting the counter. The service starts after normal Android reboot when MQTT and the foreground service are enabled, without launching the browser or turning on the display. No additional continuous CPU wake lock or periodic health poll is added.

Disabling automatic reconnect or explicitly disconnecting prevents pending automatic retries. Android may prevent startup after a force-stop or under manufacturer battery/background restrictions. Verify with a screen-off network interruption, broker restart and normal device reboot; consult the MQTT debug log.

## 4. Test commands
In HA Developer tools → Actions, choose MQTT: Publish and switch to YAML mode. Paste:

```yaml
action: mqtt.publish
data:
  topic: kiosk/hallway/command
  payload: '{"command":"speak","data":{"text":"Hello from Home Assistant"}}'
  qos: 0
  retain: false
```

Install/select a working Android TTS engine and voice, and check media volume. Some voices use a network service; downloaded local voices are preferable for offline TTS.

To adjust only native kiosk speech, use `set_tts_volume` (0–100), for example:

```yaml
action: mqtt.publish
data:
  topic: kiosk/hallway/command
  payload: '{"command":"set_tts_volume","data":{"volume":50}}'
  qos: 0
  retain: false
```

The independent TTS gain is stored across restarts, applies to new utterances submitted to the engine, and leaves Android media/system volume unchanged. Set it back to 100 for the original speech output level.

```yaml
action: mqtt.publish
data:
  topic: kiosk/hallway/command
  payload: '{"command":"toast","data":{"message":"Someone is at the door"},"wakeScreen":true}'
  qos: 0
  retain: false
```

For navigate, create two views within one HA dashboard, with paths home and cameras. Load one in the kiosk, then send navigate with ./cameras. The active page must be HA, the target must exist, and navigation must pass URL blocking checks. For other dashboards/websites use go_to_url.

## 5. Optional Home Assistant discovery
MQTT → Home Assistant → Enable Discovery. Set device name and use default discovery prefix homeassistant and status topic homeassistant/status unless customised. Reconnect and find the device under Settings → Devices & services → MQTT. Discovery exposes the original controls and status, the added Speak and Navigate dashboard view text controls, and a separate **TTS volume** percentage slider. This is distinct from Media volume.

## 6. Scripts, automations and security
Merge selected entries from [scripts.yaml](../examples/scripts.yaml) into your existing scripts.yaml and reload scripts. Merge optional [automations.yaml](../examples/automations.yaml) or paste one into the automation UI without the initial list dash. Replace every example entity ID, topic, URL and view path. See [all commands](commands.md).

Use broker ACLs so only authorised clients can publish commands/settings. Never expose anonymous MQTT to the internet. Use TLS or a VPN across untrusted networks. Do not share credentials, tokens, settings exports or private URLs. Keep WebView updated. Review upstream device-owner/lock-task documentation before enabling privileged features. MQTT actions are not safety-critical reliable alerts.

## Troubleshooting
- Connection: verify host, port, TLS, password, network access and broker/kiosk MQTT debug logs.
- No response: confirm exact topic and JSON fields; check command restrictions and that HA and kiosk use the same broker.
- Silent TTS: check installed engine, language/voice, Android media volume and the independent TTS volume (0 is silent). Use the MQTT TTS volume command or discovered slider to restore 100%.
- Wake: enable foreground service; Android background policy can still prevent operation.
- Navigation: use an active HA dashboard with valid sibling path; try go_to_url for a different dashboard.
- Repeated messages: retain false, remove stale retained commands, check automation triggers; QoS 1 can duplicate and QoS 0 can lose messages.
- Screen off: lock_device requires device owner or Dhizuku. Use ordinary inactivity settings instead if not provisioned.
- Update: package ID and signing certificate must match. Export settings privately before reinstalling.
- More: [upstream documentation](https://webviewkiosk.nktnet.uk/docs/).
