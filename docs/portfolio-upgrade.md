# Portfolio upgrade: Crop Sell Advisor

Local branch: `portfolio-upgrade`. Run from the clone root with Python 3.12:

```bash
python -m pip install -r requirements.txt pytest playwright
python -m playwright install chromium
CROP_LLM_ENABLED=0 LANGSMITH_TRACING=false python -m pytest -q tests
CROP_LLM_ENABLED=0 LANGSMITH_TRACING=false python -m pytest -q tests/browser_smoke.py
CROP_LLM_ENABLED=0 LANGSMITH_TRACING=false python -m streamlit run chatbot_ui.py --server.port 8502
```

Use Bash for the inline environment assignments or set those variables in your shell. Linux CI installs browser system packages with `python -m playwright install --with-deps chromium`. The Chromium test stages synthetic FAOSTAT-format ZIPs beside a temporary copy of the UI. Normal app runs require the local FAOSTAT ZIPs described in the README.

- **MSP:** the ordinary historical prices, market forecast and export candidates get no MSP rebasing, floor or voting bonus. Scenario → Advanced defaults to **Not confirmed**. Only select **Confirmed** if you have verified an applicable local buyer, registration, crop grade and terms. The simulator then considers a separate conditional option for a modeled domestic delivery in the supported crop window in 2026, alongside ordinary market sales. Program eligibility and local routes are not verified by the software; acceptance, capacity and payment are not guaranteed. This is a single configured season, not a live policy feed. Country, crop or harvest year edits clear confirmation; exported profiles do not store it. Chat can still show the configured policy reference without opting into procurement.
- **Deadlines:** common explicit English date constraints in chat are rejected rather than discarded or used as a harvest year. Use Scenario → Advanced → Compare split sale to set the deadline **month** and optional cash target. The model plans at month resolution and assumes cash at modeled arrival. The offline parser is not a general natural-language date parser.
- **Validity and accessibility:** the scenario and chat validate using the same simulation configuration before starting or reusing decisions. Draft input changes do not silently recompute the visible result. The mobile Chromium smoke tests labeled form controls, keyboard submission, successful results and invalid area feedback. No production credentials, network data calls, or live price validation are needed by the tests.
