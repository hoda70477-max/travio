"""Architecture fitness tests: keep the domain layer free of frameworks and keep dependencies one-way."""
import ast
import pathlib
import unittest

APPS = pathlib.Path(__file__).resolve().parents[2]
FORBIDDEN = {"django", "rest_framework", "celery", "redis", "psycopg", "psycopg2"}
ALLOWED_APP_DEPENDENCIES = {
    "common": set(),
    "pricing": {"common"},
    "bookings": {"common"},
    "payments": {"common"},
    "servicing": {"common", "bookings"},
    "travel_documents": set(),
}


def domain_files():
    for app_dir in sorted(p for p in APPS.iterdir() if p.is_dir() and (p / "__init__.py").exists()):
        if app_dir.name == "common":
            yield from (f for f in app_dir.glob("*.py") if f.name != "__init__.py")
        elif (app_dir / "domain.py").exists():
            yield app_dir / "domain.py"


def imported_modules(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name
        elif isinstance(node, ast.ImportFrom) and node.module:
            yield node.module


class ArchitectureTests(unittest.TestCase):
    def test_domain_modules_were_found(self):
        self.assertGreaterEqual(len(list(domain_files())), 8)

    def test_domain_layer_has_no_framework_imports(self):
        for path in domain_files():
            for module in imported_modules(path):
                self.assertNotIn(module.split(".")[0], FORBIDDEN, f"{path.name} imports {module}")

    def test_app_dependencies_are_one_way(self):
        for path in domain_files():
            app = path.parent.name
            for module in imported_modules(path):
                parts = module.split(".")
                if parts[0] == "apps" and len(parts) > 1 and parts[1] != app:
                    self.assertIn(parts[1], ALLOWED_APP_DEPENDENCIES[app],
                                  f"{app} must not depend on {parts[1]} ({path.name})")


if __name__ == "__main__":
    unittest.main()
