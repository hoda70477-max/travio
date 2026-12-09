"""Verify that every project-internal ``from x import name`` points at a real module and a real top-level name.

Usage (from the repo root): python scripts/check_imports.py backend
Standard library only. Exits 1 if anything is wrong.
"""
import ast
import pathlib
import sys

PROJECT_ROOTS = {"apps", "config", "tests", "integrations"}


def module_path(root, dotted):
    base = root.joinpath(*dotted.split("."))
    if base.with_suffix(".py").exists():
        return base.with_suffix(".py")
    return base / "__init__.py" if (base / "__init__.py").exists() else None


def top_level_names(path):
    names = set()
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            names.update(n.id for t in node.targets for n in ast.walk(t) if isinstance(n, ast.Name))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names.update((a.asname or a.name).split(".")[0] for a in node.names)
    return names


def main(root_arg):
    root = pathlib.Path(root_arg).resolve()
    problems, checked = [], 0
    for f in (p for p in root.rglob("*.py") if "__pycache__" not in p.parts):
        parts = list(f.relative_to(root).with_suffix("").parts)
        is_pkg = parts[-1] == "__init__"
        if is_pkg:
            parts = parts[:-1]
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.ImportFrom):
                continue
            if node.level:
                anchor = (parts if is_pkg else parts[:-1])
                anchor = anchor[: len(anchor) - (node.level - 1)]
                target = ".".join(anchor + ([node.module] if node.module else []))
            else:
                target = node.module or ""
            if target.split(".")[0] not in PROJECT_ROOTS:
                continue
            target_file = module_path(root, target)
            if target_file is None:
                problems.append(f"{f.relative_to(root)}: module '{target}' does not exist")
                continue
            defined = top_level_names(target_file)
            for alias in node.names:
                if alias.name == "*":
                    continue
                checked += 1
                if alias.name not in defined and module_path(root, f"{target}.{alias.name}") is None:
                    problems.append(f"{f.relative_to(root)}: '{alias.name}' is not defined in {target}")
    print("\n".join(problems) if problems else f"OK: {checked} project-internal imported names all resolve")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "backend"))
