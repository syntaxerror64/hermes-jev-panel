# Jev Panel — settings & local statistics for hermes-jev

A [Hermes](https://github.com/NousResearch/hermes-agent) plugin that adds a
settings panel and local statistics for the
[hermes-jev-skills](https://github.com/kerpopule/hermes-jev-skills) plugin
(model routing, skill suggestions, web screening).

**What you get**

- A **Jev Panel** entry in the desktop app's left sidebar (next to Kanban) —
  opens a page in the workspace pane.
- **Switches**: `routing`, `skills`, `screen`, `notice` — the same values
  `/jev <feature> <mode>` writes, with a state dot per switch.
- **Local statistics**: decisions per day, routed turns applied/total,
  latency p50/p90, flagged web results, recent decisions with which model
  routed where. Computed from hermes-jev's own decision log
  (`~/.hermes/logs/jev-decisions.jsonl` + per-profile copies), which never
  contains prompt text — only decision metadata (kind, model, latency,
  confidence).

Nothing here calls Jev or any network service. The Python half only reads the
decision log and writes the switches file hermes-jev already owns
(`jev/state.json`), with the same shared-vs-profile precedence `/jev` uses.

## Install

```bash
git clone https://github.com/syntaxerror64/hermes-jev-panel
cd hermes-jev-panel
python3 install.py            # --check shows what it would do; --uninstall reverses
```

Then in the desktop app: **⌘K → Reload desktop plugins**, and flip
**Jev Panel** on in Settings → Plugins if it loads disabled. You need the
[hermes-jev](https://github.com/kerpopule/hermes-jev-skills) plugin installed
for there to be any data to show.

## Tests

```bash
python3 -m pytest tests/test_plugin_api.py    # Python half: API, aggregation, precedence
# desktop half: vitest, run per the desktop-plugins skill (needs the app's vitest setup)
```

## Files

| Path | What it is |
|---|---|
| `plugin.yaml` | agent-plugin manifest (no tools, no hooks of its own) |
| `dashboard/plugin_api.py` | FastAPI router: `/stats`, `/decisions`, `/state` (GET/POST), `/logs` |
| `dashboard/manifest.json` | mounts the API at `/api/plugins/hermes-jev-panel/` |
| `desktop/plugin.js` | sidebar nav + `/jev-panel` page: switches, stats, recent decisions |
| `install.py` | copies both halves into the Hermes homes, keeps the package marker in sync |

## Privacy

The decision log hermes-jev writes is decision metadata only — kinds, models,
latencies, confidences, no user text. This panel reads exactly that file and
sends nothing anywhere: it renders in the desktop app over a local HTTP mount
served by the Hermes plugin host on your machine.

## License

MIT. Not affiliated with TypeSafe or the hermes-jev-skills project.
