# Phase 2: current evidence and fact-check

Run an India scenario, expand **Current evidence and fact-check**, and click **Check current sources**. The recommendation is unchanged. Ordinary scenario runs do not call evidence providers.

| Stage | Source and scope | What the app can conclude |
|---|---|---|
| Weather | [Open-Meteo](https://open-meteo.com/en/docs#current_weather), current modeled conditions for the public Ludhiana city reference coordinates | Checks timestamp, geographic bounds, and units. Readings more than two hours old are labeled stale. This is not weather measured at the user's farm and cannot confirm yield. |
| Market | [AGMARKNET via data.gov.in](https://www.data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi), exact Ludhiana mandi, district and state for explicitly mapped commodities | Displays a recent, uniquely identifiable modal quote with its date, grade and variety. An absent, incomplete, ambiguous or stale response can't verify a current quote. A local daily quote never validates a future sale estimate. |
| Policy | [Government of India PIB release 2316941](https://www.pib.gov.in/PressReleasepage.aspx?PRID=2316941&reg=48&lang=1), scoped to wheat and barley | Parses season headers and checks the configured model reference only against that same marketing season. This is a specific official release, not a search for all newer announcements. MSP is not a mandi quote. |
| Reconcile and review | Deterministic rules, followed by optional Gemini | Rules decide freshness, scope and whether a reference matches. Gemini can prioritize one allowlisted caveat; it receives only generic, already-validated notes (no farm inputs or quotes). It cannot supply figures, sources or verdicts. |

## Server configuration

```powershell
$env:CROP_LLM_ENABLED = '1'
$env:CROP_EVIDENCE_DB = 'data/evidence-checkpoints.sqlite'
.\.venv\Scripts\python.exe -m streamlit run chatbot_ui.py
```

- `CROP_EVIDENCE_DB` is optional. When set, LangGraph checkpoints the evidence nodes to a local SQLite file and displays the run ID. Python clients can use `src.simulation.evidence.read_checkpoint(path, run_id)` to reopen the stored state. Only the public evidence workflow is checkpointed; this does not resume the main simulation or provide multi-user history.
- `CROP_MANDI_API_KEY` is an optional server environment variable. No key is entered into Streamlit. With no key, the app explicitly says **No price verified**. Keep server credentials and databases out of Git.
- `CROP_LLM_ENABLED=0` keeps the deterministic review usable without Gemini. The evidence button still contacts the public weather and applicable policy endpoints when clicked.

## Verified end-to-end

The live Streamlit check obtained current weather-model context, matched the configured wheat MSP of ₹2,585/quintal to the published **2026–27** rate, and showed the **2027–28** rate of ₹2,610/quintal separately.[1] Gemini selected an allowed caveat, and the five-node trace was reopened from SQLite. The configured mandi connector was tested using fixtures, not a live authenticated request: no server market key was available.

## Sources

[1] [PIB: Cabinet approves Minimum Support Prices for Rabi Crops for Marketing Season 2027–28](https://www.pib.gov.in/PressReleasepage.aspx?PRID=2316941&reg=48&lang=1). Table evidence: `1 | Wheat | 2610 | 1264 | 106 | 2585 | 25`; the applicable headers are `MSP RMS 2027-28` and `MSP RMS 2026-27`, respectively.
