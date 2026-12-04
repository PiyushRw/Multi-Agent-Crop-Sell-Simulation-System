"""Run with python -m pytest -q tests/browser_smoke.py after installing Chromium."""
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import urlopen
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright
from src.data.faostat_loader import FAOSTATLoader


def test_scenario_runs_on_mobile_with_synthetic_data(tmp_path):
    root = Path(__file__).resolve().parents[1]
    shutil.copy(root / 'chatbot_ui.py', tmp_path)
    (tmp_path / 'ui').mkdir()
    shutil.copy(root / 'ui/workspace.css', tmp_path / 'ui')
    (tmp_path / 'data').mkdir()
    samples = {
        'production': ('', '5412,Yield,2024,kg/ha,4000'),
        'prices': (',Months Code', '5532,Price,2024,USD/t,200,7021'),
    }
    for source, (extra_header, sample) in samples.items():
        config = FAOSTATLoader.DATASETS[source]
        with ZipFile(tmp_path / 'data' / config['zip_name'], 'w') as archive:
            archive.writestr(config['data_file'],
                             f'Area Code,Area,Item Code,Item,Element Code,Element,Year,Unit,Value{extra_header}\n'
                             f'100,India,15,Wheat,{sample}\n')
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    url = f'http://127.0.0.1:{port}'
    env = {k: v for k, v in os.environ.items() if not k.startswith(('CROP_', 'GEMINI_', 'GOOGLE_', 'LANGSMITH_', 'LANGCHAIN_'))}
    env['PYTHONPATH'] = str(root)
    with subprocess.Popen([sys.executable, '-m', 'streamlit', 'run', 'chatbot_ui.py',
                           '--server.headless=true', '--server.address=127.0.0.1',
                           f'--server.port={port}', '--browser.gatherUsageStats=false'], cwd=tmp_path, env=env) as server:
        try:
            deadline = time.monotonic() + 30
            while True:
                try:
                    with urlopen(f'{url}/_stcore/health', timeout=1):
                        break
                except URLError:
                    if server.poll() is not None or time.monotonic() > deadline:
                        raise
                    time.sleep(.25)
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                page = browser.new_page(viewport={'width': 390, 'height': 844})
                page.route('**/*', lambda route: route.continue_() if route.request.url.startswith(url + '/') else route.abort())
                page.goto(url)
                expect(page.get_by_role('heading', name='Crop Sell Advisor')).to_be_visible(timeout=20000)
                expect(page.get_by_text('Start with a scenario', exact=False)).to_be_visible()
                run = page.get_by_role('button', name='Run scenario')
                run.focus()
                run.press('Enter')
                expect(page.get_by_text('Net after logistics / t', exact=True)).to_be_visible(timeout=20000)
                area = page.get_by_role('spinbutton', name='Farm area (ha)')
                area.fill('0')
                area.press('Tab')
                run.click()
                expect(page.get_by_text('Area must be greater than zero.', exact=True)).to_be_visible()
                expect(page.get_by_test_id('stException')).to_have_count(0)
                browser.close()
        finally:
            server.terminate()
