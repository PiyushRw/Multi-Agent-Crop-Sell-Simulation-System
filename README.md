# Multi-Agent Crop Sell Simulation

A dark-mode Streamlit workspace and Python simulator for comparing when to sell a harvest. It ranks feasible sales by modeled proceeds after freight, storage, handling, and insurance. Its output is **decision support, not a quote, a guaranteed return, or a state-to-state mandi recommendation**.

## Quick start

Use **Python 3.13** for the tested Windows setup. Run these commands from the project folder in PowerShell:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run chatbot_ui.py
```

On macOS/Linux, use `python3.13 -m venv .venv` and `.venv/bin/python` in place of the Windows interpreter path. If `.venv` already exists, skip its creation.

Before running a real scenario, put the English normalized bulk ZIP archives from the [FAOSTAT data portal](https://www.fao.org/faostat/en/#data) under `data/`. Keep them zipped. The loader expects these names and members:

| Local ZIP | Normalized CSV member | Use |
|---|---|---|
| `production_crops_livestock.zip` | `Production_Crops_Livestock_E_All_Data_(Normalized).csv` | Historical crop yields and production context |
| `producer_prices.zip` | `Prices_E_All_Data_(Normalized).csv` | Historical producer prices or indices |
| `value_of_production.zip` | `Value_of_Production_E_All_Data_(Normalized).csv` | Optional loader dataset; not required by the normal decision path |

## Use the workspace

1. Choose a crop, country, farm area, and harvest year, then select **Run scenario**. Or start directly with chat: `When should I sell rice from Kerala on 200 acres?`.
2. Read the active **Recommendation** and expand **Compare alternatives and review agent votes**. A **feasible fallback** met the modeled constraints but did not receive unanimous agent approval.
3. For a two-tranche comparison, open **Scenario → Advanced → Compare split sale** and enter a cash target and deadline month. Use **Farm profile** to save or load scenario inputs as JSON.
4. For an India result, **Current evidence and fact-check → Check current sources** fetches dated context. It does not change the recommendation.

The scenario controls are a separate draft. Chat can update the active recommendation without populating the controls; **Run scenario** uses the visible inputs. See the [portfolio handoff](docs/portfolio-upgrade.md) for procurement eligibility, deadline limits and offline tests. `Domestic` means within the source country, not a named state or mandi. For example, a Kerala prompt uses India-level data; currently the app cannot rank Kerala → Karnataka versus Kerala → Tamil Nadu. The evidence panel uses Ludhiana as a fixed reference, not the farm location, and does not verify a forecast. An absent market quote or out-of-scope policy check is not evidence of a zero price or no MSP.

## Optional server settings

The normal simulator runs without external services. Keep secrets on the server, never in the chat or source control. To enable Gemini, provide `GEMINI_API_KEY` in the server environment or local `.env`, then launch with:

```powershell
$env:CROP_LLM_ENABLED = '1'
.\.venv\Scripts\python.exe -m streamlit run chatbot_ui.py
```

| Setting | Purpose |
|---|---|
| `CROP_LLM_ENABLED=1` | Send chat text to Gemini for schema-validated input extraction; optionally review an allowlisted evidence caveat. Set `0` for local parsing. |
| `CROP_GEMINI_MODEL` | Optional model override; default `gemini-3.1-flash-lite`. |
| `CROP_MANDI_API_KEY` | Optional server environment credential for the scoped AGMARKNET connector. Live authenticated quotes have not been verified in this project. |
| `CROP_EVIDENCE_DB` | Optional SQLite file for evidence checkpoints only; not chat, accounts, or simulation resume. |
| `CROP_ROAD_ROUTE_FILE` | Optional saved OSRM road profile for the relevant country's domestic truck route. |

See [evidence and privacy details](docs/PHASE2_EVIDENCE.md) and [advanced examples](docs/ADVANCED_FEATURES.md). The evidence button contacts public endpoints even when Gemini is disabled. In an existing clone, check `git ls-files -- .env`: ignore rules do not protect already-tracked files. If a real credential was committed, rotate it and remove the file from tracking before publishing.

## CLI, API, and checks

```powershell
New-Item -ItemType Directory -Force outputs | Out-Null
.\.venv\Scripts\python.exe demo.py --output outputs/demo_results.json
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe scripts/validate_simulation.py
.\.venv\Scripts\python.exe scripts/test_answer_accuracy.py
.\.venv\Scripts\python.exe scripts/test_query_scope.py
```

```python
from src import run_simulation

result = run_simulation('rice_paddy', 'india', year=2026, farm_size=80.94)
print(result.recommended_sell_year, result.recommended_sell_month, result.recommended_market.value)
print(result.net_price_inr_per_tonne, result.selected_plan_status)
```

`requirements.txt` installs dependencies for the app, regression tests, and the optional historical backtest. See [the backtest instructions and results](docs/ADVANCED_FEATURES.md#historical-mandi-backtest). SARIMA and XGBoost are benchmark models, not the production forecaster. The tested sample did not demonstrate higher mean cost-adjusted proceeds than immediate sale.

## Technical and presentation guides

- [Project guide: architecture, data, math, file map and function reference](docs/PROJECT_GUIDE.md)
- [Viva walkthrough and demo questions](docs/VIVA.md)
- [Historical report fact-check](docs/archive/DOCUMENT_FACT_CHECK.md) — archived context, not current output

**Author:** Piyush Rawat, Lovely Professional University. Historical data: [UN FAO FAOSTAT](https://www.fao.org/faostat/). External evidence sources and their scope are documented separately.
