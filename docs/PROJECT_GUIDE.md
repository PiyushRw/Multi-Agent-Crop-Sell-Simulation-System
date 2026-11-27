# Crop Sell Advisor — Technical Project Guide

Read this for onboarding, maintenance, or viva preparation. The first half explains the system as a whole. The [source reference](#source-reference) covers every project Python module and its named classes, functions, and methods, including internal helpers and tests. It links to definitions in this checkout; rerun the index tool after changing code. This guide describes the current code, not the original proposal.

## 1. Problem and scope

The project compares plausible selling windows for one crop harvest. It asks: **given estimated quantity, expected price, feasible destinations, and logistics, which modeled sale best fits the chosen risk preference?** The solver is deterministic. It neither trades nor predicts an exact sale price. The LLM converts user text into structured inputs; it is not the pricing model or an economic decision-maker.

| Input | Meaning | Where it comes from |
|---|---|---|
| Crop and country | Enum keys such as `rice_paddy`, `india` | Form, validated chat, or Python API |
| Harvest year and farm area | Scenario year and hectares, not national acreage | Form or chat; chat can convert acres |
| Risk preference | Low, moderate, or high tolerance for modeled price volatility | Advanced form or chat/API |
| Cash target and deadline | Optional USD net-cash target by the end of a month | Advanced form or Python API |
| Production cost | Optional total growing expenses for the entire modeled crop, in USD | Python API |
| Road profile | Optional saved distance for a named domestic truck scenario | Server configuration or Python API |

`Domestic` is a within-country category; it is not a state, route endpoint, or buyer. A location such as Kerala can identify the country for the chat, but there is no state selector in the engine or state-to-state pricing. Adding Gemini does not create missing local data.

## 2. Architecture and state

```mermaid
flowchart TD
  U[Streamlit form or chat] --> I[Validated scenario inputs]
  C[CLI and Python API] --> O[SimulationConfig and FAOSTATLoader]
  I --> O
  G[Optional Gemini extraction] --> I
  O --> F[Farmer: crop volume and harvest calendar]
  F --> M[Market: seasonal forecast]
  M --> L[Logistics: suitable routes and estimated costs]
  L --> N[Evaluate and rank feasible sale candidates]
  N --> R[Recommendation and agent vote trace]
  R -->|If cash deadline supplied| S[Split sale comparison]
  R --> E[Optional current-evidence panel]
  S --> E
  E --> A[Weather, market and policy connectors]
  A --> B[Validate freshness and scope]
  B --> H[Optional Gemini caveat and SQLite evidence checkpoint]
```

- **UI:** Streamlit renders the scenario draft, active recommendation, chat history, and recent analyses. Chat merges changes against the latest successful recommendation when the form has not changed. The form can therefore still show wheat while a chat-generated recommendation is rice. Clicking **Run scenario** always submits form values. Profile JSON contains inputs, not chat or credentials.
- **Language boundary:** The crop-scope guard blocks recognized unsupported commodities. When enabled, Gemini returns a bounded JSON extraction; values are validated and explicit locally parsed values take precedence. Known unmodeled requests are not ignored. An unavailable or invalid result falls back to local parsing, with an explanation. MSP questions use a deterministic reference lookup. No keys or provider controls appear in the UI.
- **Core workflow:** LangGraph executes the agents in sequence, records the nodes reached, and conditionally runs split-sale planning. The simulation object in the runtime context holds each agent's results; the main workflow does not use durable checkpoints. The optional evidence graph is independent and cannot rewrite a recommendation.
- **Data boundary:** `FAOSTATLoader` reads named tables directly from normalized ZIP archives, coerces numeric fields, and caches loaded DataFrames per loader instance. Production and price observations come from before the target harvest year. Mode rates, generic routes, policy references and conversion factors are model configuration rather than live feed values.
- **Evidence boundary:** On request, current evidence uses fixed Ludhiana reference coordinates and a scoped mandi connector. It checks dates, units, matching market and commodity, and rejects incompatible or ambiguous data. The policy connector compares specific crops against the same marketing season in a fixed official release. Gemini can choose a preapproved note; it cannot invent a quote, citation, or verification status. Optional SQLite stores public evidence state and a run ID, not user accounts or chat.

## 3. Model mathematics and decisions

1. **Farmer:** Select eligible historical yield rows, convert supported yield units to kg/ha, aggregate by year, and average up to the latest five eligible years. `harvest_tonnes = yield_kg_per_ha × farm_area_ha / 1000`. The yield-based confidence score is a dispersion heuristic, not a calibrated probability. Harvest calendars and storage constraints determine when a given delivery month is feasible; calendar arithmetic accounts for year wrap.
2. **Market:** Use national annual producer prices where available, or scale historical price indices against a reference. A linear trend or last-value fallback is combined with seasonal multipliers over a harvest-aligned forecast horizon. The India model uses a fixed 2026–27 MSP reference for covered crop/season combinations; it is not a purchase guarantee. The forecast is shared across candidate destinations.
3. **Logistics:** Quote a feasible modeled route and transport mode. The cost model includes a distance-based freight rate, a fixed shipment fee spread over tonnes, duration-dependent storage, handling, and insurance. A saved OSRM car-route distance can inform a domestic truck estimate; it does not validate truck access or replace other modes' distances.
4. **Ranking:** Compute `net_per_tonne = forecast_price_per_tonne − logistics_cost_per_tonne`. Rank feasible options by `net_per_tonne − risk_weight × price_sensitivity_std`. Sensitivity uses a seeded sample of price shocks; displayed net percentiles are illustrative. Record up to three actual candidate evaluations. The top plan is `consensus` only if all three agents accept that exact plan; otherwise it is a `feasible_fallback`. If all options are infeasible, fail explicitly.
5. **Split sales:** Search a 1%-of-volume grid across pairs of distinct sale months. Requote logistics for each shipment and compare modeled receipts by the end of the specified month. The comparison maximizes modeled total net subject to that cash constraint; it is not portfolio risk optimization. The model assumes dispatch on the first day of the sale month and cash at arrival.
6. **Financial units:** Internals use USD and tonnes; the UI shows INR for India. Legacy `net_profit_*` fields mean **net after logistics**, not full farm profit. A separately supplied growing cost gives `net_after_production_*`. A fixed growing cost changes the comparison figure, not the rank order. MSP and mandi reference values are expressed in INR/quintal; one tonne is ten quintals.

## 4. Follow a request in the code

1. Start at [`chatbot_ui.py`](../chatbot_ui.py): `main()` displays the form and dispatches input; `respond()` handles a chat turn; `run_scenario()` calls the engine.
2. Read [`query_input.py`](../src/query_input.py), [`query_guard.py`](../src/query_guard.py), and [`language_service.py`](../src/language_service.py) to see the boundary between optional language inference and validated inputs.
3. Open [`orchestrator.py`](../src/simulation/orchestrator.py) and [`workflow.py`](../src/simulation/workflow.py). Trace `run_simulation()` → `CropSellSimulation.run()` → farmer, market, logistics, evaluation, and synthesis. `src.__getattr__()` preserves the public API while avoiding unrelated startup imports.
4. Open the three agents to see assumptions: [`farmer.py`](../src/agents/farmer.py), [`market.py`](../src/agents/market.py), and [`logistics.py`](../src/agents/logistics.py). Shared types and reference tables live in [`models.py`](../src/agents/models.py).
5. Read [`planning.py`](../src/simulation/planning.py) for Monte Carlo sensitivity and two-sale search. Read [`evidence.py`](../src/simulation/evidence.py) and [`current_evidence.py`](../src/data/current_evidence.py) for current source checks.
6. Compare [`test_sell_plans.py`](../tests/test_sell_plans.py), [`test_workspace_ui.py`](../tests/test_workspace_ui.py), and [`test_evidence.py`](../tests/test_evidence.py): their assertions show intended behavior and common failure modes.

## 5. Non-Python file map

| Path | Role |
|---|---|
| [`README.md`](../README.md) | Setup, user workflow, configuration and limitations |
| [`requirements.txt`](../requirements.txt) | Single dependency list for the workspace, tests, and historical forecasting benchmarks |
| [`.streamlit/config.toml`](../.streamlit/config.toml), [`ui/workspace.css`](../ui/workspace.css) | Default dark palette, native widget styling, responsive layout and focus outline |
| [`.env.example`](../.env.example), `.env` | Safe configuration template and private local overrides; never publish local values |
| [`.gitignore`](../.gitignore) | Ignore local build, cache, data archive, output, and credential files; it does not untrack files |
| `data/` | Local normalized FAOSTAT ZIPs; not committed |
| `outputs/`, `.venv/`, `__pycache__/` | Generated exports, local environment, and bytecode; not application source |
| [`VIVA.md`](VIVA.md) | Demo script and examiner questions |
| [`ADVANCED_FEATURES.md`](ADVANCED_FEATURES.md) | Gemini, risk, routing, profiles, and benchmark reproduction |
| [`PHASE2_EVIDENCE.md`](PHASE2_EVIDENCE.md) | Source scope, privacy, checkpoint configuration and verification |
| [`PHASE2_EVIDENCE_PLAN.md`](PHASE2_EVIDENCE_PLAN.md), [`ROADMAP_IMPLEMENTATION.md`](ROADMAP_IMPLEMENTATION.md) | Implementation notes; not the source of truth for current behavior |
| [`evidence/mandi-backtest-results.json`](evidence/mandi-backtest-results.json) | Observed-price backtest output and source archive checksum |
| [`examples/india-road-profile.json`](examples/india-road-profile.json) | Example saved Ludhiana–Delhi road distance, not default geography |
| [`archive/DOCUMENT_FACT_CHECK.md`](archive/DOCUMENT_FACT_CHECK.md) | Archived verification notes on earlier reports, not current benchmark numbers |
| [`superpowers/plans/2026-11-27-crop-decisions.md`](superpowers/plans/2026-11-27-crop-decisions.md), [`superpowers/specs/2026-11-27-crop-decisions-design.md`](superpowers/specs/2026-11-27-crop-decisions-design.md) | Earlier design scope and implementation checklist |

## 6. Evaluation and next steps

- **Tests vs. proof:** Unit tests cover intended code behavior. The three-scenario CLI demo exercises the real local historical data. The historical mandi backtest scores forecast errors and simulated decision outcomes from one market series; it did not show higher average modeled net proceeds than immediately selling. Do not present test counts, agreement, or modeled risk percentiles as forecast accuracy.
- **State-to-state recommendations:** Introduce explicit origin and destination state/mandi IDs, comparable date/variety/grade prices, distance and credible logistics costs. Verify those data before changing ranking. Reject missing or stale local evidence instead of backfilling with a national number silently.
- **Troubleshooting:** Missing datasets usually mean a wrong ZIP/member name, wrong directory, or a release with insufficient rows for that crop/country/year. For changes in imported Python code, fully restart Streamlit. If the market check says `not configured`, no market credential was provided to the process. If Gemini is disabled/unavailable, local parsing is expected; use the form for ambiguous inputs.
- **Maintenance:** Regenerate this guide's reference with `python scripts/build_project_reference.py`; validate with `python scripts/build_project_reference.py --check`. The generator parses source and does not import application modules or contact providers.

<!-- generated-source-reference -->
## Source reference

Generated from the Python syntax tree. Includes private methods, nested callables, and regression tests. Names link to the defining lines; entries with no symbols describe module-level behavior above.

### [chatbot_ui.py](../chatbot_ui.py)

Streamlit workspace, state, chat and scenario actions.

- [`money`](../chatbot_ui.py#L30) (callable) — Format currency for display without changing the underlying value.
- [`market_name`](../chatbot_ui.py#L34) (callable) — Turn a market identifier into a user-facing label.
- [`init_session`](../chatbot_ui.py#L38) (callable) — Create missing Streamlit session and form defaults.
- [`reset_workspace`](../chatbot_ui.py#L49) (callable) — Save recent analysis state and reset the active workspace.
- [`restore_workspace`](../chatbot_ui.py#L61) (callable) — Restore a saved analysis or defaults into session state and form widgets.
- [`run_scenario`](../chatbot_ui.py#L73) (callable) — Build optional parameters, run the engine, and update success/error state.
- [`apply_profile`](../chatbot_ui.py#L100) (callable) — Read an uploaded profile and populate form inputs after validation.
- [`scenario_panel`](../chatbot_ui.py#L115) (callable) — Render scenario controls, history and profile actions; return draft inputs and submit state.
- [`show_recommendation`](../chatbot_ui.py#L154) (callable) — Render output metrics, alternatives, agent votes, risk and any split sale.
- [`respond`](../chatbot_ui.py#L222) (callable) — Turn a user message into an MSP lookup, clarified response or updated simulation.
- [`respond.extract`](../chatbot_ui.py#L234) (callable) — Call the configured provider and track whether model extraction was attempted.
- [`main`](../chatbot_ui.py#L272) (callable) — Application entry point: configure and run the workflow defined in this file.

### [demo.py](../demo.py)

Three-scenario India CLI demonstration and JSON export.

- [`run_demo`](../demo.py#L21) (callable) — Run the demo simulation for multiple crop/country combinations.
- [`print_recommendation`](../demo.py#L96) (callable) — Print a formatted sell recommendation.
- [`month_name`](../demo.py#L181) (callable) — Get month name from number.
- [`serialize_recommendation`](../demo.py#L188) (callable) — Serialize recommendation to dict.
- [`print_summary`](../demo.py#L230) (callable) — Print a summary table of all scenarios.
- [`save_results`](../demo.py#L258) (callable) — Save detailed results to JSON file.

### [scripts/backtest_mandi.py](../scripts/backtest_mandi.py)

CLI for benchmark models and exported out-of-sample metrics.

- [`main`](../scripts/backtest_mandi.py#L12) (callable) — Application entry point: configure and run the workflow defined in this file.

### [scripts/build_project_reference.py](../scripts/build_project_reference.py)

AST-based source inventory generator and freshness check.

- [`definitions`](../scripts/build_project_reference.py#L144) (callable) — Yield qualified definitions in source order, including functions under guards and closures.
- [`describe`](../scripts/build_project_reference.py#L155) (callable) — Use maintained usage notes, original docstrings, or readable test/fixture names.
- [`render`](../scripts/build_project_reference.py#L169) (callable) — Build the Markdown reference and calculate module and symbol coverage.
- [`main`](../scripts/build_project_reference.py#L187) (callable) — Regenerate the reference, or assert that the checked-in guide is up to date.

### [scripts/fetch_road_route.py](../scripts/fetch_road_route.py)

CLI for fetching and saving an OSRM road distance.

- [`main`](../scripts/fetch_road_route.py#L10) (callable) — Application entry point: configure and run the workflow defined in this file.

### [scripts/test_answer_accuracy.py](../scripts/test_answer_accuracy.py)

Executable checks for configured MSP references and farm scaling; checks run at module level.


### [scripts/test_query_scope.py](../scripts/test_query_scope.py)

Executable crop-scope and alias regression cases; checks run at module level.


### [scripts/validate_simulation.py](../scripts/validate_simulation.py)

Runs sample crop/country cases against local FAOSTAT data.

- [`test_wheat_usa`](../scripts/validate_simulation.py#L12) (callable) — Regression check: wheat usa.
- [`test_maize_brazil`](../scripts/validate_simulation.py#L21) (callable) — Regression check: maize brazil.
- [`test_soybeans_argentina`](../scripts/validate_simulation.py#L28) (callable) — Regression check: soybeans argentina.
- [`test_rice_india`](../scripts/validate_simulation.py#L34) (callable) — Regression check: rice india.
- [`test_structure`](../scripts/validate_simulation.py#L41) (callable) — Verify SellRecommendation has all expected fields.

### [src/__init__.py](../src/__init__.py)

Public package exports, including lazily loaded simulation entry points.

- [`__getattr__`](../src/__init__.py#L31) (callable) — Resolve and cache a simulation API export when first requested.

### [src/agents/__init__.py](../src/agents/__init__.py)

Public exports for deterministic agents and shared domain types.


### [src/agents/base.py](../src/agents/base.py)

Base agent, state and message coordinator.

- [`AgentState`](../src/agents/base.py#L18) (class) — Internal state of an agent.
- [`BaseAgent`](../src/agents/base.py#L27) (class) — Base class for all agents in the simulation.
- [`BaseAgent.__init__`](../src/agents/base.py#L30) (callable) — Initialize this instance and capture configuration or dependencies.
- [`BaseAgent.register_peer`](../src/agents/base.py#L35) (callable) — Register another agent as a communication peer.
- [`BaseAgent.send_message`](../src/agents/base.py#L40) (callable) — Send a message to another agent and get response.
- [`BaseAgent.receive_message`](../src/agents/base.py#L62) (callable) — Receive and process a message from another agent.
- [`BaseAgent.process_message`](../src/agents/base.py#L69) (callable) — Process an incoming message and return a response.
- [`BaseAgent.act`](../src/agents/base.py#L74) (callable) — Perform the agent's primary action given a context.
- [`BaseAgent.get_context`](../src/agents/base.py#L78) (callable) — Get the agent's current context.
- [`BaseAgent.update_context`](../src/agents/base.py#L82) (callable) — Update the agent's context.
- [`AgentCoordinator`](../src/agents/base.py#L88) (class) — Coordinates communication between multiple agents.
- [`AgentCoordinator.__init__`](../src/agents/base.py#L91) (callable) — Initialize this instance and capture configuration or dependencies.
- [`AgentCoordinator.register`](../src/agents/base.py#L95) (callable) — Register an agent with the coordinator.
- [`AgentCoordinator.broadcast`](../src/agents/base.py#L104) (callable) — Broadcast a message from sender to all other agents.
- [`AgentCoordinator.run_negotiation`](../src/agents/base.py#L120) (callable) — Run a multi-round negotiation between agents.
- [`AgentCoordinator._check_consensus`](../src/agents/base.py#L148) (callable) — Check if all agents agree (simplified).
- [`AgentCoordinator.get_message_log`](../src/agents/base.py#L155) (callable) — Get the full message log.

### [src/agents/farmer.py](../src/agents/farmer.py)

Yield and harvest estimation; farmer-side assessment.

- [`FarmerContext`](../src/agents/farmer.py#L21) (class) — Context for the farmer agent.
- [`FarmerAgent`](../src/agents/farmer.py#L31) (class) — Farmer Agent - Responsible for: - Production planning and yield estimation - Harvest timing optimization - Volume forecasting - Risk assessment for production decisions
- [`FarmerAgent.__init__`](../src/agents/farmer.py#L40) (callable) — Initialize this instance and capture configuration or dependencies.
- [`FarmerAgent.process_message`](../src/agents/farmer.py#L45) (callable) — Process incoming messages from other agents.
- [`FarmerAgent._handle_query`](../src/agents/farmer.py#L55) (callable) — Handle query messages from other agents.
- [`FarmerAgent._handle_proposal`](../src/agents/farmer.py#L111) (callable) — Handle sell proposals from market/logistics agents.
- [`FarmerAgent._handle_counter_proposal`](../src/agents/farmer.py#L130) (callable) — Handle counter-proposals.
- [`FarmerAgent.act`](../src/agents/farmer.py#L134) (callable) — Main action: generate production plan and sell timing preferences.
- [`FarmerAgent._load_historical_data`](../src/agents/farmer.py#L176) (callable) — Load historical production data for the crop/country.
- [`FarmerAgent._estimate_production`](../src/agents/farmer.py#L210) (callable) — Estimate production for the current year.
- [`FarmerAgent._get_sell_timing_preferences`](../src/agents/farmer.py#L245) (callable) — Determine farmer's preferred sell timing based on harvest and storage.
- [`FarmerAgent._assess_production_risks`](../src/agents/farmer.py#L275) (callable) — Assess risks for the current production year.
- [`FarmerAgent._evaluate_sell_proposal`](../src/agents/farmer.py#L306) (callable) — Evaluate a sell proposal from market/logistics perspective.
- [`FarmerAgent._generate_reasoning`](../src/agents/farmer.py#L362) (callable) — Generate human-readable reasoning.
- [`FarmerAgent._get_crop_code`](../src/agents/farmer.py#L373) (callable) — Map a crop enum to the corresponding FAOSTAT item code.
- [`FarmerAgent._get_country_code`](../src/agents/farmer.py#L380) (callable) — Map a country enum to the corresponding FAOSTAT area code.

### [src/agents/llm_advisor.py](../src/agents/llm_advisor.py)

Legacy provider adapters and response generation; not the current UI or decision path.

- [`LLMConfig`](../src/agents/llm_advisor.py#L18) (class) — Configuration for LLM provider.
- [`LLMProvider`](../src/agents/llm_advisor.py#L29) (class) — Abstract base class for LLM providers.
- [`LLMProvider.generate`](../src/agents/llm_advisor.py#L33) (callable) — Generate response from prompt.
- [`LLMProvider.is_available`](../src/agents/llm_advisor.py#L38) (callable) — Check if provider is available.
- [`OllamaProvider`](../src/agents/llm_advisor.py#L43) (class) — Local Ollama provider (recommended for privacy).
- [`OllamaProvider.__init__`](../src/agents/llm_advisor.py#L46) (callable) — Initialize this instance and capture configuration or dependencies.
- [`OllamaProvider.is_available`](../src/agents/llm_advisor.py#L50) (callable) — Check whether this language provider is configured or reachable without generating a reply.
- [`OllamaProvider.generate`](../src/agents/llm_advisor.py#L60) (callable) — Send the supplied prompt to this provider and return generated text.
- [`OpenAIProvider`](../src/agents/llm_advisor.py#L82) (class) — OpenAI API provider.
- [`OpenAIProvider.__init__`](../src/agents/llm_advisor.py#L85) (callable) — Initialize this instance and capture configuration or dependencies.
- [`OpenAIProvider.is_available`](../src/agents/llm_advisor.py#L90) (callable) — Check whether this language provider is configured or reachable without generating a reply.
- [`OpenAIProvider.generate`](../src/agents/llm_advisor.py#L93) (callable) — Send the supplied prompt to this provider and return generated text.
- [`AnthropicProvider`](../src/agents/llm_advisor.py#L120) (class) — Anthropic Claude API provider.
- [`AnthropicProvider.__init__`](../src/agents/llm_advisor.py#L123) (callable) — Initialize this instance and capture configuration or dependencies.
- [`AnthropicProvider.is_available`](../src/agents/llm_advisor.py#L128) (callable) — Check whether this language provider is configured or reachable without generating a reply.
- [`AnthropicProvider.generate`](../src/agents/llm_advisor.py#L131) (callable) — Send the supplied prompt to this provider and return generated text.
- [`OpenRouterProvider`](../src/agents/llm_advisor.py#L157) (class) — OpenRouter API provider (access to many models).
- [`OpenRouterProvider.__init__`](../src/agents/llm_advisor.py#L160) (callable) — Initialize this instance and capture configuration or dependencies.
- [`OpenRouterProvider.is_available`](../src/agents/llm_advisor.py#L165) (callable) — Check whether this language provider is configured or reachable without generating a reply.
- [`OpenRouterProvider.generate`](../src/agents/llm_advisor.py#L168) (callable) — Send the supplied prompt to this provider and return generated text.
- [`GeminiProvider`](../src/agents/llm_advisor.py#L197) (class) — Google Gemini API provider (free tier available).
- [`GeminiProvider.__init__`](../src/agents/llm_advisor.py#L200) (callable) — Initialize this instance and capture configuration or dependencies.
- [`GeminiProvider.is_available`](../src/agents/llm_advisor.py#L205) (callable) — Check whether this language provider is configured or reachable without generating a reply.
- [`GeminiProvider.generate`](../src/agents/llm_advisor.py#L208) (callable) — Send the supplied prompt to this provider and return generated text.
- [`create_llm_provider`](../src/agents/llm_advisor.py#L268) (callable) — Factory function to create LLM provider.
- [`LLMAdvisor`](../src/agents/llm_advisor.py#L331) (class) — Optional LLM layer for natural language explanations.
- [`LLMAdvisor.__init__`](../src/agents/llm_advisor.py#L334) (callable) — Initialize this instance and capture configuration or dependencies.
- [`LLMAdvisor.enable`](../src/agents/llm_advisor.py#L343) (callable) — Enable LLM with given configuration.
- [`LLMAdvisor.disable`](../src/agents/llm_advisor.py#L355) (callable) — Disable LLM - fall back to template-based responses.
- [`LLMAdvisor.explain_recommendation`](../src/agents/llm_advisor.py#L360) (callable) — Generate farmer-friendly explanation of recommendation.
- [`LLMAdvisor.answer_followup`](../src/agents/llm_advisor.py#L428) (callable) — Answer follow-up questions from farmer.
- [`LLMAdvisor._template_response`](../src/agents/llm_advisor.py#L475) (callable) — Fallback template-based response (current implementation).
- [`LLMAdvisor._template_followup`](../src/agents/llm_advisor.py#L518) (callable) — Template fallback for follow-up questions.
- [`get_llm_advisor`](../src/agents/llm_advisor.py#L527) (callable) — Get configured LLM advisor instance.
- [`quick_setup_ollama`](../src/agents/llm_advisor.py#L545) (callable) — Quick setup for local Ollama (recommended).
- [`quick_setup_openai`](../src/agents/llm_advisor.py#L550) (callable) — Quick setup for OpenAI API.
- [`quick_setup_openrouter`](../src/agents/llm_advisor.py#L555) (callable) — Quick setup for OpenRouter (free models available).
- [`quick_setup_gemini`](../src/agents/llm_advisor.py#L560) (callable) — Quick setup for Google Gemini (free tier: 15 RPM, 1M tokens/day).

### [src/agents/llm_agents.py](../src/agents/llm_agents.py)

Experimental LLM agent wrappers; not used for current financial decisions.

- [`LLMConfig`](../src/agents/llm_agents.py#L24) (class) — Configuration for LLM-enhanced agents.
- [`LLMFarmerAgent`](../src/agents/llm_agents.py#L32) (class) — LLM-enhanced Farmer Agent for production and harvest decisions.
- [`LLMFarmerAgent.__init__`](../src/agents/llm_agents.py#L35) (callable) — Initialize this instance and capture configuration or dependencies.
- [`LLMFarmerAgent.estimate_production`](../src/agents/llm_agents.py#L42) (callable) — Use LLM to estimate production with context.
- [`LLMFarmerAgent.assess_harvest_timing`](../src/agents/llm_agents.py#L71) (callable) — Use LLM to assess optimal harvest/sell timing.
- [`LLMFarmerAgent._fallback_production`](../src/agents/llm_agents.py#L103) (callable) — Provide fallback production output for the experimental wrapper.
- [`LLMFarmerAgent._fallback_timing`](../src/agents/llm_agents.py#L113) (callable) — Provide fallback timing output for the experimental wrapper.
- [`LLMMarketAgent`](../src/agents/llm_agents.py#L124) (class) — LLM-enhanced Market Agent for price forecasting and window optimization.
- [`LLMMarketAgent.__init__`](../src/agents/llm_agents.py#L127) (callable) — Initialize this instance and capture configuration or dependencies.
- [`LLMMarketAgent.forecast_prices`](../src/agents/llm_agents.py#L134) (callable) — Use LLM to forecast prices with market context.
- [`LLMMarketAgent._fallback_forecast`](../src/agents/llm_agents.py#L166) (callable) — Provide fallback forecast output for the experimental wrapper.
- [`LLMLogisticsAgent`](../src/agents/llm_agents.py#L179) (class) — LLM-enhanced Logistics Agent for route and mode optimization.
- [`LLMLogisticsAgent.__init__`](../src/agents/llm_agents.py#L182) (callable) — Initialize this instance and capture configuration or dependencies.
- [`LLMLogisticsAgent.optimize_route`](../src/agents/llm_agents.py#L189) (callable) — Use LLM to optimize logistics route and mode.
- [`LLMLogisticsAgent._fallback_route`](../src/agents/llm_agents.py#L227) (callable) — Provide fallback routing output for the experimental wrapper.
- [`LLMCoordinator`](../src/agents/llm_agents.py#L242) (class) — LLM-enhanced Coordinator for multi-agent negotiation.
- [`LLMCoordinator.__init__`](../src/agents/llm_agents.py#L245) (callable) — Initialize this instance and capture configuration or dependencies.
- [`LLMCoordinator.negotiate`](../src/agents/llm_agents.py#L252) (callable) — Use LLM to mediate multi-agent negotiation.
- [`LLMCoordinator._fallback_negotiate`](../src/agents/llm_agents.py#L292) (callable) — Provide fallback negotiation output for the experimental wrapper.
- [`create_llm_agents`](../src/agents/llm_agents.py#L306) (callable) — Factory function to create all LLM-enhanced agents.

### [src/agents/logistics.py](../src/agents/logistics.py)

Route, freight, handling, storage and insurance modeling.

- [`LogisticsContext`](../src/agents/logistics.py#L20) (class) — Context for the logistics agent.
- [`LogisticsAgent`](../src/agents/logistics.py#L29) (class) — Logistics Agent - Responsible for: - Transport cost calculation (multiple modes) - Storage cost estimation - Route optimization - Transit time estimation - Risk assessment for logistics
- [`LogisticsAgent.__init__`](../src/agents/logistics.py#L170) (callable) — Initialize this instance and capture configuration or dependencies.
- [`LogisticsAgent.process_message`](../src/agents/logistics.py#L174) (callable) — Process incoming messages from other agents.
- [`LogisticsAgent._handle_query`](../src/agents/logistics.py#L184) (callable) — Handle query messages.
- [`LogisticsAgent._handle_proposal`](../src/agents/logistics.py#L229) (callable) — Evaluate a sell proposal from logistics perspective.
- [`LogisticsAgent._handle_counter_proposal`](../src/agents/logistics.py#L246) (callable) — Handle a counter-proposal through this agent’s message interface.
- [`LogisticsAgent.act`](../src/agents/logistics.py#L249) (callable) — Main action: calculate logistics costs for all market options.
- [`LogisticsAgent._get_transport_options`](../src/agents/logistics.py#L279) (callable) — Get available transport options for a destination.
- [`LogisticsAgent._calculate_transport_cost`](../src/agents/logistics.py#L306) (callable) — Calculate transport cost for a mode.
- [`LogisticsAgent._estimate_transit_time`](../src/agents/logistics.py#L320) (callable) — Estimate transit time in days.
- [`LogisticsAgent._calculate_storage_cost`](../src/agents/logistics.py#L336) (callable) — Calculate storage cost for given months.
- [`LogisticsAgent._calculate_full_logistics_cost`](../src/agents/logistics.py#L352) (callable) — Calculate complete logistics cost for a destination.
- [`LogisticsAgent._is_mode_suitable`](../src/agents/logistics.py#L398) (callable) — Check if transport mode is suitable for the route.
- [`LogisticsAgent._find_optimal_logistics`](../src/agents/logistics.py#L412) (callable) — Find the optimal logistics option.
- [`LogisticsAgent._evaluate_logistics_proposal`](../src/agents/logistics.py#L441) (callable) — Evaluate a sell proposal from logistics perspective.
- [`LogisticsAgent._generate_reasoning`](../src/agents/logistics.py#L501) (callable) — Generate human-readable reasoning.

### [src/agents/market.py](../src/agents/market.py)

Historical price modeling and market-side assessment.

- [`MarketContext`](../src/agents/market.py#L22) (class) — Context for the market agent.
- [`MarketAgent`](../src/agents/market.py#L31) (class) — Market Agent - Responsible for: - Price trend analysis and forecasting - Seasonal pattern detection - Supply/demand balance assessment - Market opportunity identification - Price risk assessment
- [`MarketAgent.__init__`](../src/agents/market.py#L41) (callable) — Initialize this instance and capture configuration or dependencies.
- [`MarketAgent.process_message`](../src/agents/market.py#L48) (callable) — Process incoming messages from other agents.
- [`MarketAgent._handle_query`](../src/agents/market.py#L58) (callable) — Handle query messages.
- [`MarketAgent._handle_proposal`](../src/agents/market.py#L110) (callable) — Evaluate a sell proposal from market perspective.
- [`MarketAgent._handle_counter_proposal`](../src/agents/market.py#L127) (callable) — Handle a counter-proposal through this agent’s message interface.
- [`MarketAgent.act`](../src/agents/market.py#L130) (callable) — Main action: analyze market conditions and generate price forecasts.
- [`MarketAgent._load_price_history`](../src/agents/market.py#L168) (callable) — Load historical producer price data.
- [`MarketAgent._get_base_price_for_country`](../src/agents/market.py#L271) (callable) — Get base price (USD/tonne) for a crop/country combination.
- [`MarketAgent._analyze_seasonal_patterns`](../src/agents/market.py#L293) (callable) — Analyze seasonal price patterns using harvest calendar and price data.
- [`MarketAgent._forecast_prices`](../src/agents/market.py#L374) (callable) — Forecast prices for the next horizon_months.
- [`MarketAgent._analyze_market_conditions`](../src/agents/market.py#L456) (callable) — Analyze current market conditions.
- [`MarketAgent._identify_optimal_sell_windows`](../src/agents/market.py#L487) (callable) — Identify optimal months to sell based on price forecasts and seasonal patterns.
- [`MarketAgent._get_peak_price_months`](../src/agents/market.py#L571) (callable) — Get months with highest seasonal prices.
- [`MarketAgent._get_trough_price_months`](../src/agents/market.py#L576) (callable) — Get months with lowest seasonal prices.
- [`MarketAgent._estimate_price_at_month`](../src/agents/market.py#L581) (callable) — Estimate price for a specific month.
- [`MarketAgent._evaluate_market_proposal`](../src/agents/market.py#L592) (callable) — Evaluate a sell proposal from market perspective.
- [`MarketAgent._generate_reasoning`](../src/agents/market.py#L671) (callable) — Generate human-readable reasoning.
- [`MarketAgent._get_crop_code`](../src/agents/market.py#L693) (callable) — Map a crop enum to the corresponding FAOSTAT item code.
- [`MarketAgent._get_country_code`](../src/agents/market.py#L700) (callable) — Map a country enum to the corresponding FAOSTAT area code.

### [src/agents/models.py](../src/agents/models.py)

Enums, data contracts, market windows and reference values.

- [`CropType`](../src/agents/models.py#L12) (class) — Supported crop identifiers.
- [`Country`](../src/agents/models.py#L21) (class) — Supported country identifiers.
- [`MarketRegion`](../src/agents/models.py#L35) (class) — Generic domestic and export destination categories, not specific mandis.
- [`TransportMode`](../src/agents/models.py#L45) (class) — Transport mode identifiers used by the logistics model.
- [`PricePoint`](../src/agents/models.py#L71) (class) — A single price observation.
- [`ProductionData`](../src/agents/models.py#L82) (class) — Production statistics for a crop/country/year.
- [`HarvestCalendar`](../src/agents/models.py#L94) (class) — Harvest timing for a crop in a country.
- [`HarvestCalendar.storage_months`](../src/agents/models.py#L103) (callable) — Count required storage for a sale month with calendar wrap handling.
- [`LogisticsCost`](../src/agents/models.py#L110) (class) — Transport and storage cost breakdown.
- [`SellRecommendation`](../src/agents/models.py#L125) (class) — A complete sell recommendation from the multi-agent system.
- [`AgentMessage`](../src/agents/models.py#L211) (class) — Message passed between agents.
- [`get_harvest_calendar`](../src/agents/models.py#L311) (callable) — Get harvest calendar for a crop/country combination.

### [src/data/__init__.py](../src/data/__init__.py)

FAOSTAT loader and code-map exports.


### [src/data/current_evidence.py](../src/data/current_evidence.py)

Public weather and policy lookups, scoped mandi access and validation.

- [`fetch_weather`](../src/data/current_evidence.py#L19) (callable) — Retrieve current modeled weather for public Ludhiana coordinates.
- [`fetch_policy`](../src/data/current_evidence.py#L26) (callable) — Fetch the scoped government MSP release.
- [`market_fetcher`](../src/data/current_evidence.py#L32) (callable) — Build a credentialed, fixed-scope market connector; return None without a key.
- [`market_fetcher.fetch`](../src/data/current_evidence.py#L35) (callable) — Request one bounded page of market records with fixed filters and inspect its completeness.
- [`weather_evidence`](../src/data/current_evidence.py#L53) (callable) — Check weather units, timestamp, location and freshness.
- [`market_evidence`](../src/data/current_evidence.py#L75) (callable) — Match commodity and market records, deduplicate and classify the latest quote.
- [`policy_evidence`](../src/data/current_evidence.py#L102) (callable) — Parse crop and season columns and compare the matching MSP reference.

### [src/data/faostat_loader.py](../src/data/faostat_loader.py)

Normalized FAOSTAT ZIP reader, filters and code maps.

- [`FAOSTATLoader`](../src/data/faostat_loader.py#L17) (class) — Loads FAOSTAT bulk download datasets from ZIP files.
- [`FAOSTATLoader.__init__`](../src/data/faostat_loader.py#L55) (callable) — Initialize this instance and capture configuration or dependencies.
- [`FAOSTATLoader.load_dataset`](../src/data/faostat_loader.py#L59) (callable) — Load a FAOSTAT dataset, returning the main data DataFrame.
- [`FAOSTATLoader.get_production_data`](../src/data/faostat_loader.py#L96) (callable) — Get filtered production data.
- [`FAOSTATLoader.get_price_data`](../src/data/faostat_loader.py#L116) (callable) — Get filtered price data.
- [`FAOSTATLoader.get_value_data`](../src/data/faostat_loader.py#L139) (callable) — Get filtered value of production data.
- [`FAOSTATLoader.get_item_catalog`](../src/data/faostat_loader.py#L159) (callable) — Get item code catalog for a dataset.
- [`FAOSTATLoader.get_area_catalog`](../src/data/faostat_loader.py#L176) (callable) — Get area/country code catalog for a dataset.
- [`FAOSTATLoader.get_element_catalog`](../src/data/faostat_loader.py#L193) (callable) — Get element code catalog for a dataset.
- [`load_faostat`](../src/data/faostat_loader.py#L213) (callable) — Create a FAOSTATLoader instance.

### [src/data/mandi_backtest.py](../src/data/mandi_backtest.py)

Isolated historical mandi validation and rolling-origin forecasting benchmark.

- [`load_observed`](../src/data/mandi_backtest.py#L14) (callable) — Return one market/variety/grade's daily median modal price in INR/tonne.
- [`last_price`](../src/data/mandi_backtest.py#L27) (callable) — Repeat the latest observed price as a benchmark.
- [`seasonal_naive`](../src/data/mandi_backtest.py#L31) (callable) — Repeat the latest weekly pattern as a benchmark.
- [`sarima`](../src/data/mandi_backtest.py#L35) (callable) — Fit a log-price seasonal time-series benchmark using only training data.
- [`gradient_boosted`](../src/data/mandi_backtest.py#L45) (callable) — Train XGBoost on lagged prices and recursively forecast the holdout horizon.
- [`gradient_boosted.features`](../src/data/mandi_backtest.py#L48) (callable) — Build lag and trailing-average features from past values.
- [`evaluate`](../src/data/mandi_backtest.py#L63) (callable) — Use non-overlapping holdouts; charge fixed freight and daily holding in INR/t.

### [src/data/road_routes.py](../src/data/road_routes.py)

Optional OSRM car-route distance profiles and serialization.

- [`RoadRoute`](../src/data/road_routes.py#L14) (class) — Saved domestic road snapshot with country, distance, duration and provenance.
- [`RoadRoute.__post_init__`](../src/data/road_routes.py#L22) (callable) — Normalize defaults or enforce invariants after dataclass construction.
- [`load_road_route`](../src/data/road_routes.py#L29) (callable) — Decode and validate a saved road profile.
- [`fetch_road_route`](../src/data/road_routes.py#L33) (callable) — Fetch a public OSRM car route for (latitude, longitude) endpoints.
- [`save_road_route`](../src/data/road_routes.py#L52) (callable) — Write a validated road profile to JSON.

### [src/evidence_panel.py](../src/evidence_panel.py)

Read-only Streamlit evidence panel and optional checkpoint configuration.

- [`show_current_evidence`](../src/evidence_panel.py#L13) (callable) — Show dated evidence after an explicit click without changing the recommendation.

### [src/farm_profiles.py](../src/farm_profiles.py)

Validated local scenario profile import and export.

- [`_normalize`](../src/farm_profiles.py#L12) (callable) — Validate and normalize profile inputs to the allowed schema.
- [`export_profile`](../src/farm_profiles.py#L33) (callable) — Serialize only allowed scenario inputs as versioned JSON.
- [`import_profile`](../src/farm_profiles.py#L39) (callable) — Enforce the upload size, JSON format and versioned scenario schema.

### [src/language_service.py](../src/language_service.py)

Server-side Gemini JSON completion capability and bounded retry.

- [`configured_completion`](../src/language_service.py#L13) (callable) — Return a JSON completion callable, or None if explicitly offline.
- [`configured_completion.complete`](../src/language_service.py#L25) (callable) — Perform a bounded Gemini JSON request without returning secrets or raw transport errors.

### [src/query_guard.py](../src/query_guard.py)

Supported crop aliases and unsupported commodity guard.

- [`_compile`](../src/query_guard.py#L59) (callable) — Compile supported or unsupported crop vocabulary into boundary-aware patterns.
- [`detect_supported_crop`](../src/query_guard.py#L70) (callable) — Return the first supported crop named in *query*, else None.
- [`detect_unsupported_commodity`](../src/query_guard.py#L80) (callable) — Return the recognised-but-unsupported commodity named in *query*, else None.

### [src/query_input.py](../src/query_input.py)

Chat field extraction, validation, conflict handling and fallback.

- [`indian_locality`](../src/query_input.py#L17) (callable) — Identify an explicitly known Indian locality without implying local forecasts.
- [`needs_simulation`](../src/query_input.py#L25) (callable) — Compare effective chat fields against the last successful result.
- [`_validate`](../src/query_input.py#L29) (callable) — Validate extracted values, supported enums and numeric bounds.
- [`parse_query`](../src/query_input.py#L45) (callable) — Merge recognized explicit fields and validated optional LLM output with the current scenario.

### [src/simulation/__init__.py](../src/simulation/__init__.py)

Simulation API exports.


### [src/simulation/evidence.py](../src/simulation/evidence.py)

LangGraph post-result verification and SQLite evidence checkpoints.

- [`EvidenceState`](../src/simulation/evidence.py#L25) (class) — Serializable evidence channels and trace stored by the graph.
- [`EvidenceTools`](../src/simulation/evidence.py#L39) (class) — Runtime-only data loaders and optional model callback.
- [`_record`](../src/simulation/evidence.py#L46) (callable) — Append a graph step to the trace and return updated channels.
- [`_fetch`](../src/simulation/evidence.py#L50) (callable) — Invoke a configured connector and turn expected source failures into an unavailable status.
- [`weather_node`](../src/simulation/evidence.py#L59) (callable) — Run weather retrieval and validation and record evidence.
- [`market_node`](../src/simulation/evidence.py#L65) (callable) — Run scoped mandi retrieval for a supported crop.
- [`policy_node`](../src/simulation/evidence.py#L74) (callable) — Run the scoped policy check for wheat or barley.
- [`reconcile`](../src/simulation/evidence.py#L81) (callable) — Determine caveat options and set the forecast to not verified.
- [`review_route`](../src/simulation/evidence.py#L91) (callable) — Call the optional LLM review only if it has multiple eligible caveats to choose from.
- [`review`](../src/simulation/evidence.py#L95) (callable) — Validate an optional model-selected caveat against the deterministic options.
- [`build_graph`](../src/simulation/evidence.py#L110) (callable) — Compile the evidence graph, optionally supplying a checkpointer.
- [`check_current_sources`](../src/simulation/evidence.py#L124) (callable) — Create a dated evidence run and invoke the graph with explicitly supplied tools.
- [`read_checkpoint`](../src/simulation/evidence.py#L138) (callable) — Read stored public evidence by its graph run ID.

### [src/simulation/orchestrator.py](../src/simulation/orchestrator.py)

Candidate ranking, agent evaluation, synthesis and simulation API.

- [`SimulationConfig`](../src/simulation/orchestrator.py#L34) (class) — Configuration for a simulation run.
- [`SimulationConfig.__post_init__`](../src/simulation/orchestrator.py#L47) (callable) — Normalize defaults or enforce invariants after dataclass construction.
- [`CropSellSimulation`](../src/simulation/orchestrator.py#L69) (class) — Main simulation class that orchestrates the three agents and produces a unified sell recommendation. Financial decisions use deterministic agents.
- [`CropSellSimulation.__init__`](../src/simulation/orchestrator.py#L76) (callable) — Initialize this instance and capture configuration or dependencies.
- [`CropSellSimulation.run`](../src/simulation/orchestrator.py#L101) (callable) — Execute the graph, then attach the actual node trace to the result.
- [`CropSellSimulation._agent_context`](../src/simulation/orchestrator.py#L108) (callable) — Assemble common fields passed to simulation agents.
- [`CropSellSimulation._run_farmer`](../src/simulation/orchestrator.py#L114) (callable) — Execute the farmer stage and store its estimate and preferences.
- [`CropSellSimulation._run_market`](../src/simulation/orchestrator.py#L117) (callable) — Execute the market stage and store forecast results.
- [`CropSellSimulation._run_logistics`](../src/simulation/orchestrator.py#L120) (callable) — Quote routes using the harvest volume and storage capacity from the farmer.
- [`CropSellSimulation._finish_recommendation`](../src/simulation/orchestrator.py#L128) (callable) — Synthesize the output from evaluated candidates and votes.
- [`CropSellSimulation._run_split`](../src/simulation/orchestrator.py#L131) (callable) — Compare eligible delivery options against the configured cash constraint.
- [`CropSellSimulation._rank_candidates`](../src/simulation/orchestrator.py#L139) (callable) — Enumerate quotable month/destination pairs, estimate risk and sort by utility.
- [`CropSellSimulation._run_negotiation`](../src/simulation/orchestrator.py#L180) (callable) — Audit up to three ranked proposals without changing their inputs.
- [`CropSellSimulation._synthesize_recommendation`](../src/simulation/orchestrator.py#L206) (callable) — Synthesize final sell recommendation from all agent outputs.
- [`CropSellSimulation._route_basis`](../src/simulation/orchestrator.py#L368) (callable) — Describe whether the selected distance is scenario-modeled or from a saved road profile.
- [`CropSellSimulation._calculate_storage_months`](../src/simulation/orchestrator.py#L374) (callable) — Apply the crop/country harvest calendar to a sale month.
- [`CropSellSimulation._generate_consensus_reasoning`](../src/simulation/orchestrator.py#L378) (callable) — Generate consensus reasoning from all evaluations.
- [`CropSellSimulation.to_dict`](../src/simulation/orchestrator.py#L386) (callable) — Convert simulation results to dictionary for serialization.
- [`CropSellSimulation.save_results`](../src/simulation/orchestrator.py#L416) (callable) — Save simulation results to JSON file.
- [`run_simulation`](../src/simulation/orchestrator.py#L423) (callable) — Convenience function to run a simulation.

### [src/simulation/planning.py](../src/simulation/planning.py)

Price sensitivity and two-tranche planning utilities.

- [`simulate_price_risk`](../src/simulation/planning.py#L16) (callable) — Illustrative price-only stress test; forecast bounds are not calibrated intervals.
- [`optimize_two_sales`](../src/simulation/planning.py#L29) (callable) — Rank <=2 distinct sale dates on a 1%-of-volume grid; each load gets its own quote.
- [`optimize_two_sales.build`](../src/simulation/planning.py#L36) (callable) — Memoize and quote one candidate shipment size for two-tranche comparison.

### [src/simulation/workflow.py](../src/simulation/workflow.py)

LangGraph core execution and conditional split-sale branch.

- [`WorkflowState`](../src/simulation/workflow.py#L8) (class) — Core graph state carrying the ordered execution trace.
- [`WorkflowContext`](../src/simulation/workflow.py#L12) (class) — Runtime container for the active simulation instance.
- [`stage`](../src/simulation/workflow.py#L16) (callable) — Wrap a simulation method as a named LangGraph node.
- [`stage.execute`](../src/simulation/workflow.py#L17) (callable) — Invoke the bound simulation stage and append its label.
- [`split_route`](../src/simulation/workflow.py#L23) (callable) — Select the split branch only when a cash deadline was supplied.
- [`compile_workflow`](../src/simulation/workflow.py#L27) (callable) — Define and compile the core simulation graph.

### [tests/test_evidence.py](../tests/test_evidence.py)

Freshness, scope, ambiguous records, policy comparison and SQLite replay.

- [`weather_at`](../tests/test_evidence.py#L10) (callable) — Test suite or test-only fixture/helper for weather at.
- [`row`](../tests/test_evidence.py#L16) (callable) — Test suite or test-only fixture/helper for row.
- [`EvidenceTest`](../tests/test_evidence.py#L21) (class) — Test suite or test-only fixture/helper for EvidenceTest.
- [`EvidenceTest.test_exact_scope_and_freshness_and_no_forecast_certification`](../tests/test_evidence.py#L22) (callable) — Regression check: exact scope and freshness and no forecast certification.
- [`EvidenceTest.test_policy_compares_only_the_same_season`](../tests/test_evidence.py#L34) (callable) — Regression check: policy compares only the same season.
- [`EvidenceTest.test_stale_data_and_unsupported_review_never_turn_into_verified`](../tests/test_evidence.py#L42) (callable) — Regression check: stale data and unsupported review never turn into verified.
- [`EvidenceTest.test_conflicting_local_quotes_and_checkpoint_after_reopen`](../tests/test_evidence.py#L52) (callable) — Regression check: conflicting local quotes and checkpoint after reopen.
- [`EvidenceTest.test_market_without_rows_and_no_network_for_unsupported_commodity`](../tests/test_evidence.py#L68) (callable) — Regression check: market without rows and no network for unsupported commodity.

### [tests/test_farm_profiles.py](../tests/test_farm_profiles.py)

Profile round trip and rejection of invalid or sensitive fields.

- [`FarmProfileTest`](../tests/test_farm_profiles.py#L5) (class) — Test suite or test-only fixture/helper for FarmProfileTest.
- [`FarmProfileTest.test_profile_round_trip_and_credentials_are_not_accepted`](../tests/test_farm_profiles.py#L6) (callable) — Regression check: profile round trip and credentials are not accepted.

### [tests/test_forecast_dates.py](../tests/test_forecast_dates.py)

Forecast horizon and exclusion of target-year observations.

- [`ForecastDatesTest`](../tests/test_forecast_dates.py#L6) (class) — Test suite or test-only fixture/helper for ForecastDatesTest.
- [`ForecastDatesTest.test_horizon_begins_at_harvest_and_never_loads_future_prices`](../tests/test_forecast_dates.py#L7) (callable) — Regression check: horizon begins at harvest and never loads future prices.
- [`ForecastDatesTest.test_horizon_begins_at_harvest_and_never_loads_future_prices.Data`](../tests/test_forecast_dates.py#L8) (class) — Test suite or test-only fixture/helper for ForecastDatesTest.test horizon begins at harvest and never loads future prices.Data.
- [`ForecastDatesTest.test_horizon_begins_at_harvest_and_never_loads_future_prices.Data.get_price_data`](../tests/test_forecast_dates.py#L9) (callable) — Test suite or test-only fixture/helper for ForecastDatesTest.test horizon begins at harvest and never loads future prices.Data.get price data.

### [tests/test_mandi_backtest.py](../tests/test_mandi_backtest.py)

Train/holdout isolation, missing observations and cost-aware decisions.

- [`MandiBacktestTest`](../tests/test_mandi_backtest.py#L6) (class) — Test suite or test-only fixture/helper for MandiBacktestTest.
- [`MandiBacktestTest.test_training_never_contains_held_out_quotes_and_costs_affect_strategy`](../tests/test_mandi_backtest.py#L7) (callable) — Regression check: training never contains held out quotes and costs affect strategy.
- [`MandiBacktestTest.test_training_never_contains_held_out_quotes_and_costs_affect_strategy.shadow`](../tests/test_mandi_backtest.py#L11) (callable) — Test suite or test-only fixture/helper for MandiBacktestTest.test training never contains held out quotes and costs affect strategy.shadow.
- [`MandiBacktestTest.test_missing_holdout_is_not_filled`](../tests/test_mandi_backtest.py#L21) (callable) — Regression check: missing holdout is not filled.

### [tests/test_production_costs.py](../tests/test_production_costs.py)

Optional growing-cost validation and separately reported totals.

- [`ProductionCostsTest`](../tests/test_production_costs.py#L7) (class) — Test suite or test-only fixture/helper for ProductionCostsTest.
- [`ProductionCostsTest.test_explicit_cost_does_not_change_ranking_or_legacy_net`](../tests/test_production_costs.py#L8) (callable) — Regression check: explicit cost does not change ranking or legacy net.
- [`ProductionCostsTest.test_invalid_production_cost_rejected`](../tests/test_production_costs.py#L18) (callable) — Regression check: invalid production cost rejected.

### [tests/test_query_input.py](../tests/test_query_input.py)

Field parsing, units, provider fallback and unsupported constraints.

- [`QueryInputTest`](../tests/test_query_input.py#L8) (class) — Test suite or test-only fixture/helper for QueryInputTest.
- [`QueryInputTest.test_area_year_and_risk_each_invalidate_same_crop_country`](../tests/test_query_input.py#L9) (callable) — Regression check: area year and risk each invalidate same crop country.
- [`QueryInputTest.test_invalid_online_answers_and_failure_fall_back`](../tests/test_query_input.py#L16) (callable) — Regression check: invalid online answers and failure fall back.
- [`QueryInputTest.test_invalid_online_answers_and_failure_fall_back.unavailable`](../tests/test_query_input.py#L21) (callable) — Test suite or test-only fixture/helper for QueryInputTest.test invalid online answers and failure fall back.unavailable.
- [`QueryInputTest.test_valid_online_fields_and_offline_precedence`](../tests/test_query_input.py#L25) (callable) — Regression check: valid online fields and offline precedence.
- [`QueryInputTest.test_unsupported_constraints_are_flagged`](../tests/test_query_input.py#L32) (callable) — Regression check: unsupported constraints are flagged.
- [`QueryInputTest.test_invalid_explicit_area_is_rejected`](../tests/test_query_input.py#L36) (callable) — Regression check: invalid explicit area is rejected.

### [tests/test_road_routes.py](../tests/test_road_routes.py)

Domestic road override, mode restriction and country match.

- [`RoadRouteTest`](../tests/test_road_routes.py#L7) (class) — Test suite or test-only fixture/helper for RoadRouteTest.
- [`RoadRouteTest.test_osrm_road_profile_does_not_become_a_rail_quote`](../tests/test_road_routes.py#L8) (callable) — Regression check: osrm road profile does not become a rail quote.
- [`RoadRouteTest.test_cross_country_profile_is_rejected`](../tests/test_road_routes.py#L20) (callable) — Regression check: cross country profile is rejected.

### [tests/test_roadmap.py](../tests/test_roadmap.py)

Provider setup/retry, LangGraph execution, risk and split planning.

- [`RoadmapTest`](../tests/test_roadmap.py#L7) (class) — Test suite or test-only fixture/helper for RoadmapTest.
- [`RoadmapTest.test_live_path_is_configured_on_server_only`](../tests/test_roadmap.py#L8) (callable) — Regression check: live path is configured on server only.
- [`RoadmapTest.test_transient_error_uses_one_retry`](../tests/test_roadmap.py#L16) (callable) — Regression check: transient error uses one retry.
- [`RoadmapTest.test_graph_emits_agent_steps_in_order`](../tests/test_roadmap.py#L29) (callable) — Regression check: graph emits agent steps in order.
- [`RoadmapTest.test_graph_conditionally_routes_split_cash_plan`](../tests/test_roadmap.py#L33) (callable) — Regression check: graph conditionally routes split cash plan.
- [`RoadmapTest.test_risk_preference_changes_a_risky_choice_and_is_reproducible`](../tests/test_roadmap.py#L42) (callable) — Regression check: risk preference changes a risky choice and is reproducible.
- [`RoadmapTest.test_split_reprices_each_load_meets_deadline_and_conserves_volume`](../tests/test_roadmap.py#L51) (callable) — Regression check: split reprices each load meets deadline and conserves volume.
- [`RoadmapTest.test_split_reprices_each_load_meets_deadline_and_conserves_volume.quote`](../tests/test_roadmap.py#L55) (callable) — Test suite or test-only fixture/helper for RoadmapTest.test split reprices each load meets deadline and conserves volume.quote.

### [tests/test_sell_plans.py](../tests/test_sell_plans.py)

Ranking, feasibility, storage and agreement semantics.

- [`Data`](../tests/test_sell_plans.py#L13) (class) — Test suite or test-only fixture/helper for Data.
- [`Data.get_production_data`](../tests/test_sell_plans.py#L14) (callable) — Test suite or test-only fixture/helper for Data.get production data.
- [`Data.get_price_data`](../tests/test_sell_plans.py#L17) (callable) — Test suite or test-only fixture/helper for Data.get price data.
- [`simulation`](../tests/test_sell_plans.py#L21) (callable) — Test suite or test-only fixture/helper for simulation.
- [`SellPlansTest`](../tests/test_sell_plans.py#L25) (class) — Test suite or test-only fixture/helper for SellPlansTest.
- [`SellPlansTest.test_gross_price_can_lose_and_trace_matches_net_winner`](../tests/test_sell_plans.py#L26) (callable) — Regression check: gross price can lose and trace matches net winner.
- [`SellPlansTest.test_blocks_unavailable_routes_and_storage_over_capacity`](../tests/test_sell_plans.py#L52) (callable) — Regression check: blocks unavailable routes and storage over capacity.
- [`SellPlansTest.test_explicit_error_if_all_routes_blocked_or_none_configured`](../tests/test_sell_plans.py#L62) (callable) — Regression check: explicit error if all routes blocked or none configured.
- [`SellPlansTest.test_no_suitable_mode_means_no_route`](../tests/test_sell_plans.py#L67) (callable) — Regression check: no suitable mode means no route.
- [`SellPlansTest.test_no_votes_is_evaluated_feasible_fallback_not_consensus`](../tests/test_sell_plans.py#L73) (callable) — Regression check: no votes is evaluated feasible fallback not consensus.
- [`SellPlansTest.test_unanimous_vote_on_best_plan`](../tests/test_sell_plans.py#L86) (callable) — Regression check: unanimous vote on best plan.
- [`SellPlansTest.test_modular_storage_and_default_calendar`](../tests/test_sell_plans.py#L97) (callable) — Regression check: modular storage and default calendar.
- [`SellPlansTest.test_legacy_llm_config_does_not_initialize_llm_agents`](../tests/test_sell_plans.py#L103) (callable) — Regression check: legacy llm config does not initialize llm agents.

### [tests/test_startup_imports.py](../tests/test_startup_imports.py)

Cold and parallel imports and preserved public API.

- [`StartupImportsTest`](../tests/test_startup_imports.py#L9) (class) — Test suite or test-only fixture/helper for StartupImportsTest.
- [`StartupImportsTest.test_importing_models_does_not_import_optional_routing`](../tests/test_startup_imports.py#L10) (callable) — Regression check: importing models does not import optional routing.
- [`StartupImportsTest.test_public_api_and_parallel_cold_imports`](../tests/test_startup_imports.py#L15) (callable) — Regression check: public api and parallel cold imports.
- [`StartupImportsTest.run_python`](../tests/test_startup_imports.py#L24) (callable) — Test suite or test-only fixture/helper for StartupImportsTest.run python.

### [tests/test_workspace_ui.py](../tests/test_workspace_ui.py)

Streamlit form/chat, evidence flow and credential-control regressions.

- [`simulate`](../tests/test_workspace_ui.py#L12) (callable) — Test suite or test-only fixture/helper for simulate.
- [`WorkspaceUITest`](../tests/test_workspace_ui.py#L16) (class) — Test suite or test-only fixture/helper for WorkspaceUITest.
- [`WorkspaceUITest.app`](../tests/test_workspace_ui.py#L17) (callable) — Test suite or test-only fixture/helper for WorkspaceUITest.app.
- [`WorkspaceUITest.test_workspace_has_no_provider_or_key_controls`](../tests/test_workspace_ui.py#L23) (callable) — Regression check: workspace has no provider or key controls.
- [`WorkspaceUITest.test_server_extractor_changes_effective_inputs_without_key_controls`](../tests/test_workspace_ui.py#L33) (callable) — Regression check: server extractor changes effective inputs without key controls.
- [`WorkspaceUITest.test_current_evidence_runs_only_on_click_and_leaves_recommendation_intact`](../tests/test_workspace_ui.py#L43) (callable) — Regression check: current evidence runs only on click and leaves recommendation intact.
- [`WorkspaceUITest.test_gemini_does_not_block_first_turn_for_a_known_indian_state`](../tests/test_workspace_ui.py#L58) (callable) — Regression check: gemini does not block first turn for a known indian state.
- [`WorkspaceUITest.test_zero_area_is_a_clear_form_error`](../tests/test_workspace_ui.py#L72) (callable) — Regression check: zero area is a clear form error.
- [`WorkspaceUITest.test_form_run_follow_up_and_unsupported_constraint`](../tests/test_workspace_ui.py#L80) (callable) — Regression check: form run follow up and unsupported constraint.

### [tests/test_yield_data.py](../tests/test_yield_data.py)

Yield units, chronological selection and target-year exclusion.

- [`YieldDataTest`](../tests/test_yield_data.py#L8) (class) — Test suite or test-only fixture/helper for YieldDataTest.
- [`YieldDataTest.test_latest_five_supported_units_only_and_no_target_year`](../tests/test_yield_data.py#L9) (callable) — Regression check: latest five supported units only and no target year.
- [`YieldDataTest.test_latest_five_supported_units_only_and_no_target_year.Data`](../tests/test_yield_data.py#L10) (class) — Test suite or test-only fixture/helper for YieldDataTest.test latest five supported units only and no target year.Data.
- [`YieldDataTest.test_latest_five_supported_units_only_and_no_target_year.Data.get_production_data`](../tests/test_yield_data.py#L11) (callable) — Test suite or test-only fixture/helper for YieldDataTest.test latest five supported units only and no target year.Data.get production data.
