"""Generate or check the source reference embedded in the technical guide."""
import argparse
import ast
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / 'docs' / 'PROJECT_GUIDE.md'
MARKER = '<!-- generated-source-reference -->\n'

MODULES = {
    'chatbot_ui.py': 'Streamlit workspace, state, chat and scenario actions.',
    'demo.py': 'Three-scenario India CLI demonstration and JSON export.',
    'src/__init__.py': 'Public package exports, including lazily loaded simulation entry points.',
    'src/agents/__init__.py': 'Public exports for deterministic agents and shared domain types.',
    'src/agents/base.py': 'Base agent, state and message coordinator.',
    'src/agents/farmer.py': 'Yield and harvest estimation; farmer-side assessment.',
    'src/agents/market.py': 'Historical price modeling and market-side assessment.',
    'src/agents/logistics.py': 'Route, freight, handling, storage and insurance modeling.',
    'src/agents/models.py': 'Enums, data contracts, market windows and reference values.',
    'src/agents/llm_advisor.py': 'Legacy provider adapters and response generation; not the current UI or decision path.',
    'src/agents/llm_agents.py': 'Experimental LLM agent wrappers; not used for current financial decisions.',
    'src/data/__init__.py': 'FAOSTAT loader and code-map exports.',
    'src/data/faostat_loader.py': 'Normalized FAOSTAT ZIP reader, filters and code maps.',
    'src/data/current_evidence.py': 'Public weather and policy lookups, scoped mandi access and validation.',
    'src/data/mandi_backtest.py': 'Isolated historical mandi validation and rolling-origin forecasting benchmark.',
    'src/data/road_routes.py': 'Optional OSRM car-route distance profiles and serialization.',
    'src/evidence_panel.py': 'Read-only Streamlit evidence panel and optional checkpoint configuration.',
    'src/farm_profiles.py': 'Validated local scenario profile import and export.',
    'src/language_service.py': 'Server-side Gemini JSON completion capability and bounded retry.',
    'src/query_guard.py': 'Supported crop aliases and unsupported commodity guard.',
    'src/query_input.py': 'Chat field extraction, validation, conflict handling and fallback.',
    'src/simulation/__init__.py': 'Simulation API exports.',
    'src/simulation/orchestrator.py': 'Candidate ranking, agent evaluation, synthesis and simulation API.',
    'src/simulation/workflow.py': 'LangGraph core execution and conditional split-sale branch.',
    'src/simulation/planning.py': 'Price sensitivity and two-tranche planning utilities.',
    'src/simulation/evidence.py': 'LangGraph post-result verification and SQLite evidence checkpoints.',
    'scripts/backtest_mandi.py': 'CLI for benchmark models and exported out-of-sample metrics.',
    'scripts/build_project_reference.py': 'AST-based source inventory generator and freshness check.',
    'scripts/fetch_road_route.py': 'CLI for fetching and saving an OSRM road distance.',
    'scripts/test_answer_accuracy.py': 'Executable checks for configured MSP references and farm scaling; checks run at module level.',
    'scripts/test_query_scope.py': 'Executable crop-scope and alias regression cases; checks run at module level.',
    'scripts/validate_simulation.py': 'Runs sample crop/country cases against local FAOSTAT data.',
    'tests/test_evidence.py': 'Freshness, scope, ambiguous records, policy comparison and SQLite replay.',
    'tests/test_farm_profiles.py': 'Profile round trip and rejection of invalid or sensitive fields.',
    'tests/test_forecast_dates.py': 'Forecast horizon and exclusion of target-year observations.',
    'tests/test_mandi_backtest.py': 'Train/holdout isolation, missing observations and cost-aware decisions.',
    'tests/test_production_costs.py': 'Optional growing-cost validation and separately reported totals.',
    'tests/test_query_input.py': 'Field parsing, units, provider fallback and unsupported constraints.',
    'tests/test_road_routes.py': 'Domestic road override, mode restriction and country match.',
    'tests/test_roadmap.py': 'Provider setup/retry, LangGraph execution, risk and split planning.',
    'tests/test_sell_plans.py': 'Ranking, feasibility, storage and agreement semantics.',
    'tests/test_startup_imports.py': 'Cold and parallel imports and preserved public API.',
    'tests/test_workspace_ui.py': 'Streamlit form/chat, evidence flow and credential-control regressions.',
    'tests/test_yield_data.py': 'Yield units, chronological selection and target-year exclusion.',
}

USAGE = {
    '__init__': 'Initialize this instance and capture configuration or dependencies.',
    '__getattr__': 'Resolve and cache a simulation API export when first requested.',
    '__post_init__': 'Normalize defaults or enforce invariants after dataclass construction.',
    'money': 'Format currency for display without changing the underlying value.',
    'market_name': 'Turn a market identifier into a user-facing label.',
    'init_session': 'Create missing Streamlit session and form defaults.',
    'reset_workspace': 'Save recent analysis state and reset the active workspace.',
    'restore_workspace': 'Restore a saved analysis or defaults into session state and form widgets.',
    'run_scenario': 'Build optional parameters, run the engine, and update success/error state.',
    'apply_profile': 'Read an uploaded profile and populate form inputs after validation.',
    'scenario_panel': 'Render scenario controls, history and profile actions; return draft inputs and submit state.',
    'show_recommendation': 'Render output metrics, alternatives, agent votes, risk and any split sale.',
    'respond': 'Turn a user message into an MSP lookup, clarified response or updated simulation.',
    'extract': 'Call the configured provider and track whether model extraction was attempted.',
    'main': 'Application entry point: configure and run the workflow defined in this file.',
    '_get_crop_code': 'Map a crop enum to the corresponding FAOSTAT item code.',
    '_get_country_code': 'Map a country enum to the corresponding FAOSTAT area code.',
    'is_available': 'Check whether this language provider is configured or reachable without generating a reply.',
    'generate': 'Send the supplied prompt to this provider and return generated text.',
    '_fallback_production': 'Provide fallback production output for the experimental wrapper.',
    '_fallback_timing': 'Provide fallback timing output for the experimental wrapper.',
    '_fallback_forecast': 'Provide fallback forecast output for the experimental wrapper.',
    '_fallback_route': 'Provide fallback routing output for the experimental wrapper.',
    '_fallback_negotiate': 'Provide fallback negotiation output for the experimental wrapper.',
    '_handle_counter_proposal': 'Handle a counter-proposal through this agent’s message interface.',
    'CropType': 'Supported crop identifiers.', 'Country': 'Supported country identifiers.',
    'MarketRegion': 'Generic domestic and export destination categories, not specific mandis.',
    'TransportMode': 'Transport mode identifiers used by the logistics model.',
    'storage_months': 'Count required storage for a sale month with calendar wrap handling.',
    'fetch_weather': 'Retrieve current modeled weather for public Ludhiana coordinates.',
    'fetch_policy': 'Fetch the scoped government MSP release.',
    'market_fetcher': 'Build a credentialed, fixed-scope market connector; return None without a key.',
    'fetch': 'Request one bounded page of market records with fixed filters and inspect its completeness.',
    'weather_evidence': 'Check weather units, timestamp, location and freshness.',
    'market_evidence': 'Match commodity and market records, deduplicate and classify the latest quote.',
    'policy_evidence': 'Parse crop and season columns and compare the matching MSP reference.',
    'last_price': 'Repeat the latest observed price as a benchmark.',
    'seasonal_naive': 'Repeat the latest weekly pattern as a benchmark.',
    'sarima': 'Fit a log-price seasonal time-series benchmark using only training data.',
    'gradient_boosted': 'Train XGBoost on lagged prices and recursively forecast the holdout horizon.',
    'features': 'Build lag and trailing-average features from past values.',
    'RoadRoute': 'Saved domestic road snapshot with country, distance, duration and provenance.',
    'load_road_route': 'Decode and validate a saved road profile.',
    'save_road_route': 'Write a validated road profile to JSON.',
    'show_current_evidence': 'Show dated evidence after an explicit click without changing the recommendation.',
    '_normalize': 'Validate and normalize profile inputs to the allowed schema.',
    'export_profile': 'Serialize only allowed scenario inputs as versioned JSON.',
    'import_profile': 'Enforce the upload size, JSON format and versioned scenario schema.',
    'complete': 'Perform a bounded Gemini JSON request without returning secrets or raw transport errors.',
    '_compile': 'Compile supported or unsupported crop vocabulary into boundary-aware patterns.',
    'needs_simulation': 'Compare effective chat fields against the last successful result.',
    '_validate': 'Validate extracted values, supported enums and numeric bounds.',
    'parse_query': 'Merge recognized explicit fields and validated optional LLM output with the current scenario.',
    'EvidenceState': 'Serializable evidence channels and trace stored by the graph.',
    'EvidenceTools': 'Runtime-only data loaders and optional model callback.',
    '_record': 'Append a graph step to the trace and return updated channels.',
    '_fetch': 'Invoke a configured connector and turn expected source failures into an unavailable status.',
    'weather_node': 'Run weather retrieval and validation and record evidence.',
    'market_node': 'Run scoped mandi retrieval for a supported crop.',
    'policy_node': 'Run the scoped policy check for wheat or barley.',
    'reconcile': 'Determine caveat options and set the forecast to not verified.',
    'review_route': 'Call the optional LLM review only if it has multiple eligible caveats to choose from.',
    'review': 'Validate an optional model-selected caveat against the deterministic options.',
    'build_graph': 'Compile the evidence graph, optionally supplying a checkpointer.',
    'check_current_sources': 'Create a dated evidence run and invoke the graph with explicitly supplied tools.',
    'read_checkpoint': 'Read stored public evidence by its graph run ID.',
    '_agent_context': 'Assemble common fields passed to simulation agents.',
    '_run_farmer': 'Execute the farmer stage and store its estimate and preferences.',
    '_run_market': 'Execute the market stage and store forecast results.',
    '_run_logistics': 'Quote routes using the harvest volume and storage capacity from the farmer.',
    '_finish_recommendation': 'Synthesize the output from evaluated candidates and votes.',
    '_run_split': 'Compare eligible delivery options against the configured cash constraint.',
    '_rank_candidates': 'Enumerate quotable month/destination pairs, estimate risk and sort by utility.',
    '_route_basis': 'Describe whether the selected distance is scenario-modeled or from a saved road profile.',
    '_calculate_storage_months': 'Apply the crop/country harvest calendar to a sale month.',
    'build': 'Memoize and quote one candidate shipment size for two-tranche comparison.',
    'WorkflowState': 'Core graph state carrying the ordered execution trace.',
    'WorkflowContext': 'Runtime container for the active simulation instance.',
    'stage': 'Wrap a simulation method as a named LangGraph node.',
    'split_route': 'Select the split branch only when a cash deadline was supplied.',
    'compile_workflow': 'Define and compile the core simulation graph.',
    'execute': 'Invoke the bound simulation stage and append its label.',
}


def definitions(tree, prefix=''):
    """Yield qualified definitions in source order, including functions under guards and closures."""
    for child in ast.iter_child_nodes(tree):
        if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            name = f'{prefix}{child.name}'
            yield name, child
            yield from definitions(child, name + '.')
        else:
            yield from definitions(child, prefix)


def describe(node, name, path):
    """Use maintained usage notes, original docstrings, or readable test/fixture names."""
    doc = ast.get_docstring(node)
    if doc:
        return ' '.join(doc.split('\n\n', 1)[0].split())
    if node.name in USAGE:
        return USAGE[node.name]
    if node.name.startswith('test_'):
        return 'Regression check: ' + node.name.removeprefix('test_').replace('_', ' ') + '.'
    if path.startswith('tests/'):
        return f'Test suite or test-only fixture/helper for {name.replace("_", " ")}.'
    raise ValueError(f'Missing usage description: {path}:{name}')


def render():
    """Build the Markdown reference and calculate module and symbol coverage."""
    paths = sorted([*ROOT.glob('*.py'), *(p for folder in ('src', 'scripts', 'tests')
                                         for p in (ROOT / folder).rglob('*.py'))])
    lines = ['## Source reference', '', 'Generated from the Python syntax tree. Includes private methods, nested callables, and regression tests. Names link to the defining lines; entries with no symbols describe module-level behavior above.', '']
    count = 0
    for file in paths:
        path = file.relative_to(ROOT).as_posix()
        lines += [f'### [{path}](../{path})', '', MODULES[path], '']
        for name, node in definitions(ast.parse(file.read_text(encoding='utf-8-sig'))):
            kind = 'class' if isinstance(node, ast.ClassDef) else 'callable'
            summary = re.sub(r'\s+', ' ', describe(node, name, path))
            lines.append(f'- [`{name}`](../{path}#L{node.lineno}) ({kind}) — {summary}')
            count += 1
        lines.append('')
    return '\n'.join(lines).rstrip() + '\n', len(paths), count


def main():
    """Regenerate the reference, or assert that the checked-in guide is up to date."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Fail instead of rewriting stale documentation')
    args = parser.parse_args()
    current = GUIDE.read_text(encoding='utf-8')
    index, modules, symbols = render()
    expected = current.split(MARKER, 1)[0].rstrip() + '\n\n' + MARKER + index
    if args.check:
        if expected != current:
            parser.exit(1, 'Source reference is stale. Run scripts/build_project_reference.py.\n')
    else:
        GUIDE.write_text(expected, encoding='utf-8')
    print(f'Source reference: {modules} Python modules, {symbols} named definitions.')


if __name__ == '__main__':
    main()
