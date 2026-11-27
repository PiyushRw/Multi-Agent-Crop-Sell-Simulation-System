# Presentation-ready crop decisions

Improve the simulator's decisions before expanding the stack. Keep the deterministic Python engine and Streamlit, and use the existing optional LLM provider only for extraction/explanation. Compared with patching the old single-offer heuristic, bounded enumeration compares modeled cash returns directly. Compared with a LangGraph migration, this fixes the decisions without a new orchestration dependency.

- Evaluate feasible month–destination pairs using a consistent harvest calendar, storage limit, route cost, and forecast. Rank by net return after logistics; disclose shared proxy prices where no destination quotes exist. Do not invent routes or premiums.
- Audit the actual selected plan. Distinguish unanimous acceptance, feasible fallback, and absence of feasible plans. Do not conflate agreement with a calibrated probability.
- Validate optional LLM extraction of supported parameters with an offline fallback; flag unsupported constraints instead of pretending to optimize them. Invalidate stale results for changed inputs.
- Add regression tests and a viva walkthrough. Preserve existing entry points and do not edit or stage `.env`.
- Follow-on: correct yield units and observation order, consider explicit user-entered production costs, then evaluate source quality and historical backtesting before claiming better realized returns. Live prices, route services, LangGraph and split selling are not part of the first pass.
