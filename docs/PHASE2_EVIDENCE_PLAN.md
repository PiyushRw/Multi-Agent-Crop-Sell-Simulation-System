# Phase 2: evidence gate

Add a final, user-triggered LangGraph evidence workflow after recommendation. Report freshness and exact geographic/commodity scope from public tools, never certify a simulated forecast from current readings. Gemini can prioritize one allowlisted evidence note, not supply facts, citations or verdicts. Keep model and API configuration server-side. Use optional SQLite checkpoints for the evidence workflow alone, with randomized run IDs and no private chat, farm profiles or credentials stored.

1. Test fresh and stale weather, missing and wrong-market observations, duplicate data, and a hallucinated review result. Run red, then implement fixed endpoints, freshness and scope checks, and conditional bounded review.
2. Test closing and reopening the SQLite store. Persist only the evidence graph state; expose an execution trace and retrieval status. Do not claim completed simulations can resume mid-agent.
3. Add a read-only current-evidence section after the recommendation. No network calls on ordinary scenario runs. Run live source and model checks when configured, plus offline regression and real UI smoke.
