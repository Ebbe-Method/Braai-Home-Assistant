# Braai for Home Assistant

Your BBQ cook from [Braai](https://braai.ai) in Home Assistant, and Home Assistant's thermometers in Braai. Both halves are optional.

## What you get

**From Braai into Home Assistant** (polled every 30 seconds):

| Entity | What it shows |
| --- | --- |
| Cook | The running cook's name (or the next planned one), with a link to it |
| Cook phase | Nothing cooking, Planned, Cooking or Resting |
| Serve time, Started | When the food is planned to be served, and when the cook started |
| Next step, Next step time | The next unfinished step in the plan |
| Minutes behind, Running late | How far behind the plan the cook is (late at 10 minutes) |
| Progress | Plan steps done, as a percentage |
| Target, Meat, Meat 2, Meat 3, Ambient and Pit temperature | The latest temperatures logged on the cook |
| Cooking | On while a cook is running |
| Cook waiting to start | On when a grill box heated up and Braai asks "Start this cook?" |
| One device per grill box | Online, grill gauge, and each probe's tip temperature (ambient, rings and battery as attributes) |

Temperatures follow your Home Assistant unit system.

**From Home Assistant into Braai** (optional): pick up to 8 meat probes and one grill sensor that Home Assistant already reads (Chef iQ, ThermoPro, Inkbird, ESPHome and so on). Every 15 seconds Home Assistant sends them to Braai the same way a Braai grill box does, and Braai puts them on the running cook. When a sensor belongs to a Bluetooth device, its address is sent, so probes you picked for a cook in Braai match.

## Install

1. In Home Assistant, open **Marketplace**, search for **Braai** and install it. If it is not listed yet, add `https://github.com/Ebbe-Method/Braai-Home-Assistant` as a custom repository first. Restart Home Assistant.
2. In Braai, open **My gear > Thermometers > Home Assistant** and select **Get a key**. Braai shows the key once.
3. In Home Assistant, go to **Settings > Devices & services > Add integration > Braai** and paste the key.
4. Optional: open the Braai integration's **Configure** to pick the sensors to send to Braai.

To disconnect, remove the key in Braai (Home Assistant then asks for a new one) or delete the integration in Home Assistant.

## Automation ideas

- Flash a light or send a phone notification when **Next step time** arrives.
- Announce on a speaker when **Meat temperature** is within 5 degrees of **Target temperature**.
- Alert when **Running late** turns on, or when a grill box goes offline mid-cook.

## How it talks to Braai

- `GET https://api.braai.ai/functions/v1/home-assistant` with `Authorization: Bearer <key>` returns the account state. It only reads.
- `POST https://api.braai.ai/functions/v1/grill-box-ingest` with the same key sends temperatures as grill box v2 `devices` with `protocol: "home_assistant"` and `normalized` readings.

The key is a Braai grill box key labelled "Home Assistant". It can read your current cook and grill box readings and send temperatures. Like a grill box, sent temperatures can start a planned cook when the grill heats up. It cannot change plans or see anything else on your account.

## Development

```bash
python3.13 -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt ruff
pytest -q
ruff check custom_components tests
```

The source lives in the Braai app repo under `integrations/home-assistant/`, next to the Braai endpoints it calls, and is copied to the public repo for release.
