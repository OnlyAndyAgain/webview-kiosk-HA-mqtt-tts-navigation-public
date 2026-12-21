# MQTT command examples

Use Developer tools → Actions → YAML mode, one example at a time. Change the topic to match your kiosk. Do not retain commands. See [upstream command reference](https://github.com/nktnet1/webview-kiosk/blob/e2268757c0131f94fd42ce508cc4fc17957a86d9/docs/content/docs/settings/mqtt/topics/command.mdx).

## Speak

Native Android TTS; no wake by default.

```yaml
action: mqtt.publish
data:
  topic: kiosk/hallway/command
  payload: '{"command":"speak","data":{"text":"Hello from Home Assistant"}}'
  qos: 0
  retain: false
```

## Queue speech

Append to current speech.

```yaml
action: mqtt.publish
data:
  topic: kiosk/hallway/command
  payload: '{"command":"speak","data":{"text":"Next message","queue":true}}'
  qos: 0
  retain: false
```

## Switch dashboard view

Existing sibling HA view; no full document reload.

```yaml
action: mqtt.publish
data:
  topic: kiosk/hallway/command
  payload: '{"command":"navigate","data":{"path":"./cameras"},"wakeScreen":true}'
  qos: 0
  retain: false
```

## Open URL

Replace with your own URL.

```yaml
action: mqtt.publish
data:
  topic: kiosk/hallway/command
  payload: '{"command":"go_to_url","data":{"url":"http://homeassistant.local:8123/lovelace/home"},"wakeScreen":true}'
  qos: 0
  retain: false
```

## Home

Configured home page.

```yaml
action: mqtt.publish
data:
  topic: kiosk/hallway/command
  payload: '{"command":"go_home","wakeScreen":true}'
  qos: 0
  retain: false
```

## Back

History back.

```yaml
action: mqtt.publish
data:
  topic: kiosk/hallway/command
  payload: '{"command":"go_back"}'
  qos: 0
  retain: false
```

## Forward

History forward.

```yaml
action: mqtt.publish
data:
  topic: kiosk/hallway/command
  payload: '{"command":"go_forward"}'
  qos: 0
  retain: false
```

## Refresh

Reload page.

```yaml
action: mqtt.publish
data:
  topic: kiosk/hallway/command
  payload: '{"command":"refresh"}'
  qos: 0
  retain: false
```

## Search

Configured search engine.

```yaml
action: mqtt.publish
data:
  topic: kiosk/hallway/command
  payload: '{"command":"search","data":{"query":"Home Assistant documentation"}}'
  qos: 0
  retain: false
```

## Toast

Toast and wake.

```yaml
action: mqtt.publish
data:
  topic: kiosk/hallway/command
  payload: '{"command":"toast","data":{"message":"Someone is at the door"},"wakeScreen":true}'
  qos: 0
  retain: false
```

## Wake only

No visible toast; foreground service required.

```yaml
action: mqtt.publish
data:
  topic: kiosk/hallway/command
  payload: '{"command":"toast","data":{"message":""},"interact":false,"wakeScreen":true}'
  qos: 0
  retain: false
```

## Notification

Requires notification permission and app notification setting.

```yaml
action: mqtt.publish
data:
  topic: kiosk/hallway/command
  payload: '{"command":"notify","data":{"contentTitle":"Home Assistant","contentText":"Washing finished","timeout":5000}}'
  qos: 0
  retain: false
```

## Media volume

0–100 percent, rounded to Android volume steps.

```yaml
action: mqtt.publish
data:
  topic: kiosk/hallway/command
  payload: '{"command":"set_volume","data":{"volume":40},"interact":false}'
  qos: 0
  retain: false
```

## TTS volume

Set the native speech output gain without changing Android's media volume or any other system audio stream.

```yaml
action: mqtt.publish
data:
  topic: kiosk/hallway/command
  payload: '{"command":"set_tts_volume","data":{"volume":40}}'
  qos: 0
  retain: false
```

- Integer percentage: 0 = silent, 100 = original TTS level. Values outside 0–100 are clamped.
- Defaults to 100 and persists across app/device restarts.
- Applies to new utterances submitted to the Android TTS engine; it does not alter speech already submitted or currently playing.
- Does not wake the screen or count as user interaction by default.
- Android's media volume still limits the available output. Use the separate `set_volume` command only if you intend to change Android media volume.
- When HA MQTT discovery is enabled, use the **TTS volume** slider; the device state and `get_status` response include `ttsVolumePercentage`.

For different announcement levels, send `set_tts_volume` before each `speak` command. This level remains active until changed again; use a queued script to keep command pairs together.

## Scroll up

Half page.

```yaml
action: mqtt.publish
data:
  topic: kiosk/hallway/command
  payload: '{"command":"page_up"}'
  qos: 0
  retain: false
```

## Scroll down

Half page.

```yaml
action: mqtt.publish
data:
  topic: kiosk/hallway/command
  payload: '{"command":"page_down"}'
  qos: 0
  retain: false
```

## Scroll to top

Absolute scroll.

```yaml
action: mqtt.publish
data:
  topic: kiosk/hallway/command
  payload: '{"command":"page_up","data":{"absolute":true}}'
  qos: 0
  retain: false
```

## Scroll to bottom

Absolute scroll.

```yaml
action: mqtt.publish
data:
  topic: kiosk/hallway/command
  payload: '{"command":"page_down","data":{"absolute":true}}'
  qos: 0
  retain: false
```

## Clear cache

Clear WebView cache.

```yaml
action: mqtt.publish
data:
  topic: kiosk/hallway/command
  payload: '{"command":"clear_cache"}'
  qos: 0
  retain: false
```

## Clear history

Remove navigation history.

```yaml
action: mqtt.publish
data:
  topic: kiosk/hallway/command
  payload: '{"command":"clear_history"}'
  qos: 0
  retain: false
```

## Lock kiosk

Screen pinning may require local confirmation.

```yaml
action: mqtt.publish
data:
  topic: kiosk/hallway/command
  payload: '{"command":"lock"}'
  qos: 0
  retain: false
```

## Unlock kiosk

Exit lock task or pinning.

```yaml
action: mqtt.publish
data:
  topic: kiosk/hallway/command
  payload: '{"command":"unlock"}'
  qos: 0
  retain: false
```

## Screen off

Requires device owner or Dhizuku; enable foreground service to keep MQTT connected.

```yaml
action: mqtt.publish
data:
  topic: kiosk/hallway/command
  payload: '{"command":"lock_device"}'
  qos: 0
  retain: false
```

## Reconnect

Reconnect MQTT.

```yaml
action: mqtt.publish
data:
  topic: kiosk/hallway/command
  payload: '{"command":"reconnect","interact":false}'
  qos: 0
  retain: false
```

## Launch app

Subject to foreground, device-owner and lock-task restrictions.

```yaml
action: mqtt.publish
data:
  topic: kiosk/hallway/command
  payload: '{"command":"launch_package","data":{"packageName":"com.android.settings"},"wakeScreen":true}'
  qos: 0
  retain: false
```
