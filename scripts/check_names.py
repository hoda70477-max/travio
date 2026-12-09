"""Poor man's pyflakes: report names that are used but never defined or imported.

Usage: python scripts/check_names.py <files or dirs>. Exits 1 if anything is found.
Uses only the standard library (symtable), so it runs without installing any linter.
"""
import builtins
import pathlib
import symtable
import sys


def module_names(table):
    return {s.get_name() for s in table.get_symbols()
            if s.is_assigned() or s.is_imported() or s.is_namespace() or s.is_parameter()}


def walk(table, defined, path, problems):
    for sym in table.get_symbols():
        name = sym.get_name()
        if sym.is_referenced() and sym.is_global() and name not in defined and not hasattr(builtins, name):
            problems.append(f"{path}: undefined name '{name}' (in {table.get_name()})")
    for child in table.get_children():
        walk(child, defined, path, problems)


def check(path):
    source = pathlib.Path(path).read_text(encoding="utf-8")
    top = symtable.symtable(source, str(path), "exec")
    problems = []
    defined = module_names(top) | {"__file__", "__name__", "__doc__"}
    for sym in top.get_symbols():          # module level: referenced but never bound
        name = sym.get_name()
        if sym.is_referenced() and not (sym.is_assigned() or sym.is_imported() or sym.is_namespace()) \
                and not hasattr(builtins, name) and name not in defined:
            problems.append(f"{path}: undefined name '{name}' (module level)")
    for child in top.get_children():
        walk(child, defined, path, problems)
    return problems


def main(args):
    files = []
    for arg in args:
        p = pathlib.Path(arg)
        files += sorted(p.rglob("*.py")) if p.is_dir() else [p]
    problems = [msg for f in files if "migrations" not in f.parts for msg in check(f)]
    print("\n".join(problems) if problems else f"OK: no undefined names in {len(files)} files")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
