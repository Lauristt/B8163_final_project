"""Every named application function must have executable documentation."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_every_application_function_has_doctests():
    paths = [ROOT / "project.py", ROOT / "workflow.py"]
    for folder in [
        "dcf",
        "research",
        "analytics",
        "acquisition",
        "diagnostics",
        "webbook",
    ]:
        paths.extend((ROOT / folder).glob("*.py"))
    missing = []
    for path in paths:
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if ">>>" not in (ast.get_docstring(node) or ""):
                    missing.append(f"{path.relative_to(ROOT)}:{node.name}")
    assert not missing, missing
