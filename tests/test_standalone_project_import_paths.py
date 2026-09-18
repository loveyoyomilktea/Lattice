import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"


def test_scripts_with_project_imports_initialize_repository_root():
    missing = []
    for path in sorted(SCRIPTS.glob("*.py")):
        tree = ast.parse(path.read_text())
        uses_project_import = any(
            isinstance(node, ast.ImportFrom)
            and node.module is not None
            and node.module.startswith("scripts")
            for node in ast.walk(tree)
        )
        if not uses_project_import:
            continue
        text = path.read_text()
        if "parents[1]" not in text or "sys.path" not in text:
            missing.append(path.name)
    assert missing == [], f"standalone project-import paths missing root initialization: {missing}"
