# Braai for Home Assistant

A Home Assistant custom integration in `custom_components/braai/`. It shows a person's Braai cook in Home Assistant and, if they choose, sends Home Assistant's thermometer readings to Braai.

## Check your change

```bash
python3.13 -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt ruff
ruff check custom_components tests
ruff format --check custom_components tests
pytest -q
```

CI also runs hassfest and the HACS check, which need GitHub Actions.

## What the code does not tell you

- **The source of truth is another repository.** This folder is written in Braai's private app repository and copied to the public `Ebbe-Method/Braai-Home-Assistant`. Outside contributors open pull requests on the public repository. Maintainers must make the same change in both, or the next copy undoes it.
- **Raising `version` in `manifest.json` publishes a release** when it reaches `main` on the public repository. Leave it alone unless you mean to release.
- **Only two endpoints.** `GET /functions/v1/home-assistant` reads the account state and `POST /functions/v1/grill-box-ingest` sends temperatures. The key cannot change a plan. A temperature it sends can start a planned cook, so a wrong reading has a real effect.
- **Keep the key out** of logs, diagnostics, test fixtures and issues.
- User-visible text goes in `strings.json` and `translations/en.json`, and both must match.
- Tests mock the Braai API. Never call the real one from a test.
