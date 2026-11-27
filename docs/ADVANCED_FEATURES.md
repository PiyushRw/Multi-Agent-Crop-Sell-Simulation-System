# Roadmap features: run and reproduce

## Start with Gemini (server-side only)

From this folder, PowerShell:

```powershell
$env:CROP_LLM_ENABLED = '1'
.\.venv\Scripts\python.exe -m streamlit run chatbot_ui.py
```

Use an existing `GEMINI_API_KEY` in the server environment or the local dotenv configuration. Do not commit keys. `CROP_GEMINI_MODEL` optionally overrides the verified default, `gemini-3.1-flash-lite`. Set `CROP_LLM_ENABLED=0` (or leave it unset when not configured in dotenv) for local parsing. No provider, model, or key controls appear in the UI. When enabled, typed query text goes to Gemini for extraction; financial results are not sent. The output must match the supported schema. A valid explicit local field takes precedence. MSP lookups and all recommendations are still deterministic. A provider failure uses the local parser and reports the fallback.

## Planning and profiles

- **Workflow:** LangGraph runs Farmer → Market → Logistics → Evaluate → Recommend, then conditionally runs Split Sale. The results view and demo JSON expose executed stages. This is not durable mid-run checkpointing.
- **Price risk:** 4,096 reproducible price-only stress draws use the modeled forecast spread. Low risk tolerance applies the largest volatility penalty; high tolerance applies none. Percentiles are sensitivity estimates, not calibrated probabilities. Costs and volume are held fixed.
- **Split sale:** Under Scenario → Advanced, select **Compare split sale**, enter a deadline month and a minimum net amount (USD), then run. The search compares two distinct sale months on a 1%-of-volume grid, requotes logistics for each load, and checks modeled receipts by the end of the deadline month. The first day of the modeled sale month is the assumed dispatch date; receipts use modeled arrival. The comparison maximizes modeled net (it does not optimize portfolio volatility) and reports when no two-tranche option meets the constraints. It is not an execution schedule or cash guarantee.
- **Farm profile:** Download a JSON profile and reload it in another session. Only the scenario inputs are saved; no server account, chat history, or credentials are exported.

## Real road distances (optional)

A verified [OSRM / OpenStreetMap road snapshot](examples/india-road-profile.json) models the Ludhiana–Delhi city-center corridor. It deliberately replaces only the matching country's **domestic road** distance, never distances for rail or export. It uses a car route for distance; trucking charges, restrictions and transit are still model assumptions. This is not a carrier routing clearance or quote.

```powershell
$env:CROP_ROAD_ROUTE_FILE = 'docs/examples/india-road-profile.json'
.\.venv\Scripts\python.exe -m streamlit run chatbot_ui.py
```

Use `scripts/fetch_road_route.py --help` to fetch a new OSRM car-route snapshot. Only submit public or consented coordinates. The runtime uses the saved file; it doesn't call OSRM on every run.

## Historical mandi backtest

Source: [Indian Agricultural Mandi Prices archive on Kaggle](https://www.kaggle.com/datasets/arjunyadav99/indian-agricultural-mandi-prices-20232025), a third-party archive identified by its publisher as AGMARKNET-derived. Its broad description is not treated as coverage for this experiment. The actual selected series contains **244 observed daily prices**, June 6, 2023 through February 6, 2024: Wheat / Sonalika / FAQ, Bishnupur (Bankura), West Bengal. One incomplete holdout was skipped; eight complete 14-day holdouts were evaluated using expanding pre-holdout training. Missing outcomes were not imputed. We use rupees per tonne throughout, converted from rupees per quintal.

Install `requirements.txt` if you haven't already, download the external archive, and pass its path:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts/backtest_mandi.py path/to/mandi-archive.zip --output mandi-results.json
```

[Machine-readable result and archive checksum](evidence/mandi-backtest-results.json). Metrics in INR per tonne:

| Model | MAE | RMSE | Net-selection average lift vs. immediate sale |
|---|---:|---:|---:|
| Last price | 49.11 | 156.70 | 0.00 |
| Weekly seasonal naive | 84.82 | 205.94 | −2.50 |
| SARIMA | 51.48 | 154.55 | 0.00 |
| XGBoost | 81.50 | 191.59 | 0.00 |

Last price had the lowest MAE; SARIMA had the lowest RMSE. None beat immediate sale on mean cost-adjusted return in these folds. The quotes are observed, but the costs (₹500/t freight and ₹20/t/day of holding by default) are assumptions. This one-mandi experiment does not prove earnings uplift or justify replacing the Streamlit production forecaster with XGBoost or SARIMA.

**Current evidence is available separately:** [Phase 2 evidence](PHASE2_EVIDENCE.md) adds on-demand weather context, scoped MSP checks and optional mandi retrieval, along with SQLite checkpoints for the evidence graph. Still not implemented: a live market-aware production forecaster, calibrated risk, persistent multi-user accounts, or durable checkpoints for the main simulation.
