![Braai for Home Assistant](https://raw.githubusercontent.com/Ebbe-Method/Braai-Home-Assistant/main/docs/banner.png)

[![Release](https://img.shields.io/github/v/release/Ebbe-Method/Braai-Home-Assistant?style=flat-square&color=ea580c)](https://github.com/Ebbe-Method/Braai-Home-Assistant/releases)
[![Validate](https://img.shields.io/github/actions/workflow/status/Ebbe-Method/Braai-Home-Assistant/validate.yml?branch=main&style=flat-square&label=validate)](https://github.com/Ebbe-Method/Braai-Home-Assistant/actions/workflows/validate.yml)
[![Home Assistant 2025.6+](https://img.shields.io/badge/Home%20Assistant-2025.6%2B-41bdf5?style=flat-square&logo=homeassistant&logoColor=white)](https://www.home-assistant.io)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue?style=flat-square)](LICENSE)

Your BBQ cook from [Braai](https://braai.ai) in Home Assistant, and Home Assistant's thermometers in Braai. Both halves are optional.

![Example Home Assistant dashboard with Braai](https://raw.githubusercontent.com/Ebbe-Method/Braai-Home-Assistant/main/docs/preview.png)

*An example dashboard built from the Braai entities.*

## Get started in 3 steps

1. **Install.** Install **Braai** from the Marketplace and restart Home Assistant.
2. **Get a key.** In Braai, open **My gear > Thermometers > Home Assistant** and select **Get a key**. Braai shows it once.
3. **Connect.** In Home Assistant, go to **Settings > Devices & services > Add integration > Braai** and paste the key.

Optional: open the integration's **Configure** to pick thermometers to send to Braai.

## What you get

### 🔥 From Braai into Home Assistant

Updated every 30 seconds.

| Entity | What it shows |
| --- | --- |
| Cook | The running cook's name (or the next planned one), with a link to it |
| Cook phase | Nothing cooking, Planned, Cooking or Resting |
| Serve time, Started | When the food is planned to be served, and when the cook started |
| Next step, Next step time | The next unfinished step in the plan |
| Minutes behind, Running late | How far behind the plan the cook is (late at 10 minutes) |
| Progress | Plan steps done, as a percentage |
| Target, Meat, Meat 2, Meat 3, Ambient, Ambient 2, Ambient 3, Ambient 4 and Pit temperature | The latest temperatures logged on the cook. Ambient uses the first probe's air reading, or the newest extra probe air reading when the cook has no plain ambient log |
| Cooking | On while a cook is running |
| Cook waiting to start | On when a grill box heated up and Braai asks "Start this cook?" |
| One device per grill box | Online, grill gauge, and each probe's tip temperature (ambient, rings and battery as attributes) |

Temperatures follow your Home Assistant unit system.

### 🌡️ From Home Assistant into Braai (optional)

Pick up to 8 meat probes and one grill sensor that Home Assistant already reads (Chef iQ, ThermoPro, Inkbird, ESPHome and so on). Every 15 seconds Home Assistant sends them to Braai the same way a Braai grill box does, and Braai puts them on the running cook. When a sensor belongs to a Bluetooth device, its address is sent, so probes you picked for a cook in Braai match.

## Disconnect

Remove the key in Braai (Home Assistant then asks for a new one), or delete the integration in Home Assistant.

## 💡 Automation ideas

- Flash a light or send a phone notification when **Next step time** arrives.
- Announce on a speaker when **Meat temperature** is within 5 degrees of **Target temperature**.
- Alert when **Running late** turns on, or when a grill box goes offline mid-cook.

## How it talks to Braai

- `GET https://api.braai.ai/functions/v1/home-assistant` with `Authorization: Bearer <key>` returns the account state. It only reads.
- `POST https://api.braai.ai/functions/v1/grill-box-ingest` with the same key sends temperatures as grill box v2 `devices` with `protocol: "home_assistant"` and `normalized` readings.

The key is a Braai grill box key labelled "Home Assistant". It can read your current cook and grill box readings and send temperatures. Like a grill box, sent temperatures can start a planned cook when the grill heats up. It cannot change plans or see anything else on your account.

<details>
<summary><strong>Development</strong></summary>


```bash
python3.13 -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt ruff
pytest -q
ruff check custom_components tests
```

The source lives in the Braai app repo under `integrations/home-assistant/`, next to the Braai endpoints it calls, and is copied to the public repo for release.

</details>
