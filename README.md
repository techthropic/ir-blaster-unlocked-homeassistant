# IR Blaster Unlocked for Home Assistant

**[Español](README.es.md)** · English

**A universal remote on your dashboard, for infrared hardware you thought was dead.** An integration plus a card: devices, buttons, macros, gestures and favorite channels, all edited from the screen.
Inside Home Assistant it is called **MQTT IR Remote**.

<img src="docs/demo-en.gif" width="360" alt="The card in use: actions, devices, volume, favorite channels, gestures and the button editor">

*Fifteen seconds with the classic look, on the simulator and with made-up devices.*

## Why another infrared card?

Home Assistant already has many good remote-control cards. **This one exists to drive the Gear4 UnityRemote, and is meant for other devices with a similar infrared chip**, by Universal Electronics (UEI), that lost their
app. For a Broadlink or an ESPHome emitter, another card will suit you better. The Gear4 UnityRemote (*Gear4 Unity Remote*, PG467) is a 2010 Bluetooth universal remote for iPhone whose app is no longer available. The card comes in two looks that **do the same things**:

- **Classic** (the two screenshots on the left, below): recreates the interface of the original Gear4 app.
- **Home Assistant** (the two on the right): the same features, with the colors and style of your theme.

![The card in its two looks: classic on the left, Home Assistant on the right](docs/looks-en.png)

![A Gear4 UnityRemote next to the ESP32 board that drives it](docs/gear4-esp32.jpg)

*The 2010 Gear4 UnityRemote and the ESP32 board that connects it to Home Assistant.*

> **This project has two halves. You probably want both.**
> 1. **[ir-blaster-unlocked](https://github.com/techthropic/ir-blaster-unlocked)**: the bridge that sends the infrared (ESP32 and a Gear4 UnityRemote today), and the list of tested and untested devices. **Start there.**
> 2. **This repo**: the integration and the card.
>
> They speak [MQTT contract 2](contrato-mqtt.md). Integration 0.1 works with bridge 0.1, and with any other bridge that follows the contract. Using an AI assistant? Point it at [AGENTS.md](AGENTS.md).

**Status: beta.** Tested on Home Assistant 2026.11.3, the minimum version. Not affiliated with, or endorsed by, Home Assistant, Gear4 or Universal Electronics.

## Install

You need the MQTT integration configured and a bridge online (or the [simulator](simulador/README.md), to look around without hardware).

1. **Settings → Marketplace → Add from link** and paste `https://github.com/techthropic/ir-blaster-unlocked-homeassistant`. Home Assistant asks you to connect a GitHub account.
   (HACS became the built-in [Marketplace](https://www.home-assistant.io/integrations/marketplace/) in 2026.11.) By hand: copy `custom_components/mqtt_ir_remote/` into the `custom_components/` folder of your configuration.
2. Restart Home Assistant.
3. **Settings → Devices & services → Add integration → MQTT IR Remote.** It asks for a name and the bridge's base topic: `ir/gear4` for the Gear4.
4. Add the card to a dashboard: `type: custom:mqtt-ir-remote-card`. It loads by itself; if it does not appear, reload the page without cache.

Card options: `start` (`actions` or `devices`), `entry_id` if you have several bridges, `battery_cells` (3 by default) and `look` (`classic` or `ha`).

## What it does

![Dashboard with quick actions, devices and the remote](docs/dashboard-en.png)

*Actions and devices are regular entities, so they also work as quick buttons on any dashboard. Each person picks one of the two looks
in Configuration.*

- **Devices**: pages of 9 buttons, number pad, arrows, gestures and favorite channels. A wizard finds the code by trying, or you start empty and teach it.
- **Editor**: name, icon, color, position, repeat on hold, and learning a key from another remote. Administrators only.
- **Actions**: which devices to turn on or off, a wait, and steps (keys, waits, channels, Home Assistant services). Each one is also a `button` entity.
- **One `remote` entity per device**: `remote.turn_on`, `remote.turn_off` and `remote.send_command`.
- **Backup** of learned codes in Home Assistant, reloaded if the bridge loses them.
- **Last disconnection**: why and when the device dropped (button, batteries, rest or no warning), in Configuration and as a sensor. The "button" reason has only been tested with the simulator.
- In English and Spanish.

![Favorite channels, gesture pad and button editor](docs/shortcuts-en.png)

*Favorite channels, gesture pad and button editor. Screenshots taken with the simulator and made-up devices.*

## Good to know

- **Infrared gives no feedback.** State is *assumed*, unless you link an entity that really knows it, such as a `media_player`.
- If a device only has a toggle key and its state is unknown, an action leaves it alone and says so.
- **Any user can press the remote and run actions**, including those that call Home Assistant services, just like a script. Only administrators create and edit.
- If the connection drops while you hold a key, the bridge stops by itself in 1.5 s.

## Used it with another device? Tell us

If the card worked with anything other than the Gear4, **whether or not it is in the [device list](https://github.com/techthropic/ir-blaster-unlocked#devices), [report it](https://github.com/techthropic/ir-blaster-unlocked/issues/new?template=device-report.md)**: that is how the count of resurrected devices grows. If it
failed, that helps too. Device reports go in the other repo; card problems, in this one.

## Brands are not included

The wizard can search by brand only if you build that list yourself, because its sources forbid copying. The [reasons and the steps](https://github.com/techthropic/ir-blaster-unlocked/blob/main/docs/brands.md)
are in the other repo. With both repos cloned side by side, `python3 actualizar_datos.py` writes `custom_components/mqtt_ir_remote/data/brands.tsv`; copy it to the same place in your Home Assistant and restart.
An update may remove it: copy it again. Without it, the wizard tries codes by device type.

## Tests

`python3 simulador/prueba.py` needs only `paho-mqtt`. Those in `tests/` need a disposable Home Assistant and the simulator. ⚠ **Never run them against your real installation: they delete and replace the devices.**

## Who makes this

The remote still worked. What disappeared was the app.

Who gets to decide when something you paid for stops working? That's one of the questions behind **Techthropic**, a documentary channel, in Spanish, about how technology changes culture, power, the economy and daily life. The first films are on the way:
**[subscribe on YouTube to catch the first one](https://www.youtube.com/@Techthropic)**.

Also on [Instagram](https://www.instagram.com/techthropic) · [TikTok](https://www.tiktok.com/@techthropic) · [X](https://x.com/techthropic)

GPL-3.0-or-later. Built with Claude (Anthropic) as coding assistant.
