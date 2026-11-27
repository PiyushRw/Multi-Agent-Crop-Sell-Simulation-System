# Crop Sell Advisor — presentation and viva

## 45-second opening

A higher selling price does not always mean a better sale. Travelling farther or holding stock longer can consume the difference. Our simulator combines production estimates, a seasonal forecast, and modeled logistics to compare feasible selling dates and markets. It recommends the modeled net-return leader, shows alternatives, and tells you whether all three agents agreed with the selected plan. It's advisory, not a live marketplace or a farm-profit calculator.

## Live demo, no key required

1. Start `python -m streamlit run chatbot_ui.py`. No API key is required.
2. Ask `When should I sell wheat in India from 20 acres in 2026?`. Expand **Compare alternatives and review agent votes** to point out gross price, logistics, and the selected vote trace.
3. Ask `40 acres`. The estimated tonnage doubles under the same yield, but the pricing and costs are re-evaluated rather than reusing stale output.
4. Ask `I need to repay my loan by June`. The app directs you to **Scenario → Advanced** to specify a structured cash target and compare a split sale; it does not infer an amount or promise repayment.
5. Run `python demo.py --output demo_results.json` for three 1,000-ha India scenarios. The exported JSON contains actual ranked alternatives and the audit trace.

### Local demo snapshot

| Scenario | Selected window | Market | Net after logistics per tonne | Status |
|---|---|---|---:|---|
| Wheat | May 2026 | Domestic | ₹26,227 | Feasible fallback |
| Rice paddy | December 2026 | Domestic | ₹25,740 | Feasible fallback |
| Maize | December 2026 | Domestic | ₹24,395 | Feasible fallback |

Rounded local CLI output. These are modeled estimates, not farmer receipts or backtest results. Fixed assumptions and updated FAOSTAT archives can change the numbers.

## Cross-questions and defensible answers

| Examiner question | Answer |
|---|---|
| Why not just maximize price per tonne? | In the regression scenario, the higher gross price loses because the longer storage period increases total costs. Ranking uses net price, not gross. See `tests/test_sell_plans.py`. |
| What happens when one agent rejects? | A soft vote does not override the risk-adjusted economic objective. If the selected plan meets hard constraints but lacks unanimous approval, it is explicitly labeled a feasible fallback. The trace shows exactly which proposals were checked; the engine never changes a plan after scoring and returns an error if none is feasible. |
| Why did all three demo cases show fallback? | The selected domestic modeled costs were above the logistics agent's unanimous-approval threshold. A route can still be feasible under the model even if the agent considers the cost unattractive. |
| Why not reinforcement learning? | This is a small, explicit search over month–destination combinations. With fixed tonnes and additive per-tonne costs, enumeration and rank ordering are transparent; no reward-training loop is needed. |
| How does the year boundary work? | The horizon begins at harvest. Months in the harvest period cost zero storage; afterwards, modular distance from harvest end gives the number of months. February after a January harvest end is one month, not two. |
| Can you predict prices at individual mandis? | No. FAOSTAT here supplies origin-country history; all destinations share that proxy. Route cost is modeled, but the system cannot infer a local price premium without destination data. |
| Does the LLM determine when to sell? | No. Gemini can extract structured query inputs if the administrator enabled it. There are no credential fields or model controls in the UI. The engine validates extracted inputs and always computes the financial recommendation deterministically. |
| Did you train a model? | The price agent fits a lightweight historical regression and applies modeled seasonal factors. There is no neural training pipeline. The agent score is not a calibrated probability. |
| Is this net profit? | No. The figure subtracts freight, storage, handling and insurance, but excludes production expenses and other farm costs. |
| How do you know farmers earn more? | We do not claim that. A rolling backtest on one observed mandi series found no positive mean cost-adjusted lift over immediate sale. We need more markets and observed freight and holding costs. See [the backtest](ADVANCED_FEATURES.md#historical-mandi-backtest). |

**Code to open during questions:** `chatbot_ui.py` → `src/query_input.py` → `src/simulation/orchestrator.py` → `src/agents/{farmer,market,logistics}.py`. The lightweight regression uses historical inputs; no live calls are needed for this walkthrough.
