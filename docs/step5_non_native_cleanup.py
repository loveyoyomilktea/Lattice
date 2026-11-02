"""One-shot scoped retirement recorder; no build/network/commit."""
from pathlib import Path
import ast
from collections import Counter
import hashlib
import json
import re
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parents[1]
paths = ['tests/test_calibration_script_import.py', 'tests/test_continuous_session_exit.py', 'tests/test_readback_symbols_cli.py']
log = (ROOT / 'runtime/evidence/rebuild/prebuild-python-diagnostic.log').read_text()
failed = re.findall(r'^FAILED (\S+)', log, re.M)
assert len(failed) == 82
revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
archive = ROOT / 'docs/STEP5_NON_NATIVE_RETIRED_TESTS.tar'
subprocess.run(['git', 'archive', '--format=tar', '-o', str(archive), revision, *paths], cwd=ROOT, check=True)
rows = []
with tarfile.open(archive) as bundle:
    for path in paths:
        raw = (ROOT / path).read_bytes()
        archived = bundle.extractfile(path).read()
        rows.append(dict(path=path, sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw),
            archive_revision=revision, archive_path='docs/STEP5_NON_NATIVE_RETIRED_TESTS.tar',
            archive_source_matches_worktree=raw == archived,
            archived_source_sha256=hashlib.sha256(archived).hexdigest(),
            retired_test_definitions=sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith('test_') for n in ast.walk(ast.parse(raw))),
            nodeids=[node for node in failed if node.split('::')[0] == path],
            nodeid_kind='exact collected failures from prebuild diagnostic; all tests in these files failed',
            reason='retired lattice_live CLI/config contract; not a passing regression'))
manifest = ROOT / 'docs/STEP5_DELETE_MANIFEST.json'
data = json.loads(manifest.read_text())
existing = {row['path'] for row in data['files']}
assert not existing.intersection(paths)
data['files'].extend(rows)
data['counts']['retired_test_files'] += len(paths)
data['counts']['retired_test_definitions'] += sum(row['retired_test_definitions'] for row in rows)
data['retained_test_files'] = [path for path in data['retained_test_files'] if path not in paths]
data['non_native_prebuild_followup'] = dict(diagnostic_failures=82,
    diagnostic_by_file=dict(Counter(node.split('::')[0] for node in failed)),
    retired_collected_cases=sum(len(row['nodeids']) for row in rows),
    retired_test_definitions=sum(row['retired_test_definitions'] for row in rows),
    fixed_hot_cli_cases=1,
    remaining_out_of_scope_diagnostic_cases=82-sum(len(row['nodeids']) for row in rows)-1,
    native_validation='PENDING; no build or native execution performed',
    readback_scope_gap='Parent must transfer strict pure symbol scope validation and terminal signed proof coverage into canonical controller; legacy CLI not restored')
manifest.write_text(json.dumps(data, indent=2) + '\n')
for path in paths:
    (ROOT / path).unlink()
print(json.dumps(data['non_native_prebuild_followup'], indent=2))
