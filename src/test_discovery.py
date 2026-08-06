"""Indexes pytest test functions available in a repository."""

import ast
import logging
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

_EXCLUDED_DIRS = {".git", ".venv", "venv", "__pycache__", "node_modules", ".tox", "build", "dist"}


@dataclass
class TestItem:
    """A single discovered pytest test function."""

    test_path: str
    test_name: str
    imports: list[str] = field(default_factory=list)
    source_references: list[str] = field(default_factory=list)


class TestDiscovery:
    """Scans a repository for test_*.py / *_test.py files and indexes their test functions."""

    def scan(self, repo_path: str) -> list[TestItem]:
        """Returns every test function found under repo_path, with its imports and references."""
        items: list[TestItem] = []
        for file_path in self._find_test_files(repo_path):
            items.extend(self._parse_test_file(file_path, repo_path))
        return items

    @staticmethod
    def _find_test_files(repo_path: str) -> list[Path]:
        root = Path(repo_path)
        found: list[Path] = []
        for path in root.rglob("*.py"):
            if any(part in _EXCLUDED_DIRS for part in path.parts):
                continue
            if path.name.startswith("test_") or path.name.endswith("_test.py"):
                found.append(path)
        return sorted(found)

    def _parse_test_file(self, file_path: Path, repo_path: str) -> list[TestItem]:
        try:
            source = file_path.read_text(encoding="utf-8")
            tree = ast.parse(source)
        except (SyntaxError, OSError) as exc:
            logger.warning("Skipping unparsable test file %s: %s", file_path, exc)
            return []

        try:
            rel_path = str(file_path.relative_to(repo_path))
        except ValueError:
            rel_path = str(file_path)

        imports = self._extract_imports(tree)

        items: list[TestItem] = []
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
                items.append(
                    TestItem(
                        test_path=rel_path,
                        test_name=node.name,
                        imports=imports,
                        source_references=self._extract_references(node),
                    )
                )
        return items

    @staticmethod
    def _extract_imports(tree: ast.AST) -> list[str]:
        imports: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module)
        return sorted(imports)

    @staticmethod
    def _extract_references(func_node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
        references: set[str] = set()
        for node in ast.walk(func_node):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                references.add(node.id)
            elif isinstance(node, ast.Attribute):
                references.add(node.attr)
        references.discard(func_node.name)
        references.discard("self")
        return sorted(references)
