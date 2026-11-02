import importlib.util
import os
import subprocess
import sys
from pathlib import Path


def test_runner_loads_project_dotenv_into_environment_before_client_setup(tmp_path, monkeypatch):
    root = tmp_path / 'project'
    root.mkdir()
    (root / 'config').mkdir()
    (root / 'config' / 'sandbox.json').write_text('{}')
    (root / '.env').write_text('LATTICE_REDIS_PASSWORD=sentinel-only\n')
    runner = Path(__file__).resolve().parents[1] / 'run.py'
    target = root / 'run.py'
    target.write_text(runner.read_text())
    env = {k: v for k, v in os.environ.items() if k != 'LATTICE_REDIS_PASSWORD'}
    env['PYTHONPATH'] = str(root)
    code = "import run,os; assert os.environ.get('LATTICE_REDIS_PASSWORD') == 'sentinel-only'; print('dotenv_loaded')"
    result = subprocess.run([sys.executable, '-c', code], cwd=root, env=env,
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert 'dotenv_loaded' in result.stdout
    assert 'sentinel-only' not in result.stdout + result.stderr
    assert 'sentinel-only' not in target.read_text()
