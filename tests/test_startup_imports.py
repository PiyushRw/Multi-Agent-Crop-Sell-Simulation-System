import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class StartupImportsTest(unittest.TestCase):
    def test_importing_models_does_not_import_optional_routing(self):
        self.run_python('from src.agents.models import Country; import sys; '
                        'assert "src.data.road_routes" not in sys.modules; '
                        'assert "src.simulation.orchestrator" not in sys.modules')

    def test_public_api_and_parallel_cold_imports(self):
        self.run_python('from concurrent.futures import ThreadPoolExecutor; from importlib import import_module\n'
                        'with ThreadPoolExecutor(3) as pool:\n'
                        '    list(pool.map(import_module, ["src.agents.models", "src.data.road_routes", '
                        '"src.simulation.orchestrator"]))\n'
                        'from src import run_simulation\n'
                        'from src.simulation import run_simulation as exported\n'
                        'assert callable(exported) and exported is run_simulation')

    def run_python(self, code):
        result = subprocess.run([sys.executable, '-B', '-c', code], cwd=ROOT, capture_output=True,
                                text=True, timeout=25)
        self.assertEqual(result.returncode, 0, result.stderr)
