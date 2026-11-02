"""The canonical Python path must not depend on the retired app owner."""
import ast
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_sink_and_reference_support_have_new_owner():
    assert (ROOT / 'runtime_support/bounded_event_sink.py').is_file(), 'sink still owned by legacy app'
    assert (ROOT / 'runtime_support/continuous_references.py').is_file()
    assert not (ROOT / 'app/lattice_live.py').exists(), 'legacy trading owner still present'
    assert importlib.util.find_spec('runtime_support.bounded_event_sink') is not None


def test_canonical_python_never_imports_app():
    paths = [ROOT / 'run.py']
    for directory in ('strategies', 'quotes', 'bridge', 'runtime_support'):
        paths.extend((ROOT / directory).rglob('*.py'))
    violations = []
    for path in paths:
        for node in ast.walk(ast.parse(path.read_text())):
            modules = []
            if isinstance(node, ast.ImportFrom):
                modules.append(node.module or '')
            elif isinstance(node, ast.Import):
                modules.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant):
                if isinstance(node.func, ast.Name) and node.func.id == '__import__' or isinstance(node.func, ast.Attribute) and node.func.attr == 'import_module':
                    modules.append(node.args[0].value)
            for module in modules:
                if isinstance(module, str) and (module == 'app' or module.startswith('app.')):
                    violations.append((str(path.relative_to(ROOT)), node.lineno, module))
    assert not violations, violations
