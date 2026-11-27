# Roadmap implementation: language, planning, and evaluation

Keep provider credentials and configuration out of the UI. Server-side Gemini extracts allowlisted input fields; pre-existing deterministic fields win, factual MSP answers stay local, and unavailable or invalid model output has a visible offline fallback. No model controls on screen and no model-generated financial figures. Use LangGraph for inspectable execution and checkpoint the conversational result state with its existing Streamlit session history; do not describe session-only state as durable graph memory.

Shipping sequence (test the observable behavior before each change):

1. Server-side extraction with real model probe, enabled only in server configuration; test first use, fallback, and refusal before network use. Verify a real structured extraction in Streamlit.
2. LangGraph agent workflow with explicit state and stage trace. Bounds and hard constraints stay deterministic. Test stage order and trace for a successful simulation.
3. Seeded Monte Carlo price sensitivity with common standardized shocks, fees treated as deterministic, and assumptions clearly labeled. Score = modeled expected net less risk penalty. Compare equal/unequal uncertainty and seed reproducibility. Add optional two-tranche grid search with amount-dependent logistics repricing and a modeled cash target by calendar month; test conservation, deadline accounting and infeasibility.
4. Rolling-origin mandi backtesting with previous-price, seasonal-naive, SARIMA and XGBoost models, no held-out data in model fitting. Ingest an actual AGMARKNET-derived archive if retrievable; measure price errors and modeled cost-adjusted decision outcomes versus immediate sale. Avoid claiming realized earnings; model routes and holding costs as assumptions until sourced.

Remaining work should be called out precisely (live data credentials, external routing coverage, persistent per-farmer storage) if not verified. No pushes or edits to the existing `.env`.
