"""Per-language plugins for diff symbol extraction, test discovery, and run-command formatting.

Mirrors the LLMProvider pattern in llm_providers.py: a Protocol interface, one concrete class
per language, and a small registry used to route a file or repo to the adapter that owns it.
Adding a new language means adding one adapter here and registering it in ADAPTERS - nothing
in diff_parser.py, test_discovery.py, or main.py needs to know which languages are supported.
"""

import ast
import logging
import textwrap
from collections.abc import Iterator
from pathlib import Path
from typing import Protocol

import tree_sitter_php
from tree_sitter import Language, Node, Parser

from src.diff_utils import SymbolMap, extract_changed_symbols
from src.models import ChangedSymbol, TestItem

logger = logging.getLogger(__name__)


class LanguageAdapter(Protocol):
    """Something that can extract changed symbols, discover tests, and format a run command for one language."""

    name: str

    def owns_file(self, filename: str) -> bool:
        """Returns True if this adapter handles the given file path."""
        ...

    def extract_symbols(self, filename: str, patch: str) -> list[ChangedSymbol]:
        """Parses one file's diff patch and returns the symbols it touched."""
        ...

    def discover_tests(self, repo_path: str) -> list[TestItem]:
        """Scans repo_path for this language's test files and returns their test items."""
        ...

    def format_run_command(self, test_paths: list[str]) -> str:
        """Builds the shell command that runs the given set of test files."""
        ...


# ---------------------------------------------------------------------------
# Python
# ---------------------------------------------------------------------------


class _PythonSymbolVisitor(ast.NodeVisitor):
    """Maps each line of a parsed AST to its innermost enclosing function/class/method."""

    def __init__(self) -> None:
        self.assignments: SymbolMap = {}
        self._stack: list[str] = []

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._assign_range(node, node.name, "class")
        self._stack.append("class")
        self.generic_visit(node)
        self._stack.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_function(node)

    def _visit_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        symbol_type = "method" if self._stack and self._stack[-1] == "class" else "function"
        self._assign_range(node, node.name, symbol_type)
        self._stack.append("function")
        self.generic_visit(node)
        self._stack.pop()

    def _assign_range(self, node: ast.AST, name: str, symbol_type: str) -> None:
        end_lineno = getattr(node, "end_lineno", node.lineno)
        for lineno in range(node.lineno, end_lineno + 1):
            self.assignments[lineno] = (name, symbol_type)


class PythonAdapter:
    """Handles Python source: ast-based symbol extraction and pytest-style test discovery."""

    name = "python"

    _EXCLUDED_DIRS = {".git", ".venv", "venv", "__pycache__", "node_modules", ".tox", "build", "dist"}

    def owns_file(self, filename: str) -> bool:
        return filename.endswith(".py")

    def extract_symbols(self, filename: str, patch: str) -> list[ChangedSymbol]:
        return extract_changed_symbols(filename, patch, self._symbol_map_for_source)

    def discover_tests(self, repo_path: str) -> list[TestItem]:
        items: list[TestItem] = []
        for file_path in self._find_test_files(repo_path):
            items.extend(self._parse_test_file(file_path, repo_path))
        return items

    def format_run_command(self, test_paths: list[str]) -> str:
        if not test_paths:
            return "pytest"
        return f"pytest {' '.join(sorted(set(test_paths)))} -v"

    @staticmethod
    def _symbol_map_for_source(source: str) -> SymbolMap | None:
        try:
            tree = ast.parse(textwrap.dedent(source))
        except SyntaxError:
            logger.debug("Could not parse hunk as Python; skipping symbol mapping")
            return None
        visitor = _PythonSymbolVisitor()
        visitor.visit(tree)
        return visitor.assignments

    def _find_test_files(self, repo_path: str) -> list[Path]:
        root = Path(repo_path)
        found: list[Path] = []
        for path in root.rglob("*.py"):
            if any(part in self._EXCLUDED_DIRS for part in path.parts):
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
            rel_path = file_path.relative_to(repo_path).as_posix()
        except ValueError:
            rel_path = file_path.as_posix()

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


# ---------------------------------------------------------------------------
# PHP
# ---------------------------------------------------------------------------

# tree-sitter node types that introduce a symbol, mapped to our symbol_type taxonomy.
# Interfaces/traits/enums are grouped under "class" since ChangedSymbol has no finer category.
_PHP_CONTAINER_NODE_TYPES = {
    "class_declaration": "class",
    "interface_declaration": "class",
    "trait_declaration": "class",
    "enum_declaration": "class",
}
_PHP_CALLABLE_NODE_TYPES = {
    "method_declaration": "method",
    "function_definition": "function",
}
_PHP_SYMBOL_NODE_TYPES = {**_PHP_CONTAINER_NODE_TYPES, **_PHP_CALLABLE_NODE_TYPES}


def _iter_nodes(node: Node, node_type: str) -> Iterator[Node]:
    """Depth-first walk yielding every descendant (including node itself) of the given type."""
    if node.type == node_type:
        yield node
    for child in node.children:
        yield from _iter_nodes(child, node_type)


def _node_text(node: Node | None) -> str | None:
    return node.text.decode("utf-8") if node is not None else None


class PhpAdapter:
    """Handles PHP source: tree-sitter-based symbol extraction and PHPUnit-style test discovery."""

    name = "php"

    _EXCLUDED_DIRS = {".git", "vendor", "node_modules", "build", "dist", "storage", "bootstrap"}

    def __init__(self) -> None:
        # language_php_only() (rather than language_php()) parses code as if it were already
        # inside a <?php ?> block, which is what we need for reconstructed diff-hunk fragments.
        self._parser = Parser(Language(tree_sitter_php.language_php_only()))

    def owns_file(self, filename: str) -> bool:
        return filename.endswith(".php")

    def extract_symbols(self, filename: str, patch: str) -> list[ChangedSymbol]:
        return extract_changed_symbols(filename, patch, self._symbol_map_for_source)

    def discover_tests(self, repo_path: str) -> list[TestItem]:
        items: list[TestItem] = []
        for file_path in self._find_test_files(repo_path):
            items.extend(self._parse_test_file(file_path, repo_path))
        return items

    def format_run_command(self, test_paths: list[str]) -> str:
        if not test_paths:
            return "vendor/bin/phpunit"
        return f"vendor/bin/phpunit {' '.join(sorted(set(test_paths)))}"

    def _symbol_map_for_source(self, source: str) -> SymbolMap | None:
        tree = self._parser.parse(source.encode("utf-8"))
        assignments: SymbolMap = {}
        self._assign_symbol_ranges(tree.root_node, assignments)
        return assignments

    def _assign_symbol_ranges(self, node: Node, assignments: SymbolMap) -> None:
        symbol_type = _PHP_SYMBOL_NODE_TYPES.get(node.type)
        if symbol_type is not None:
            name = _node_text(node.child_by_field_name("name")) or "<anonymous>"
            for lineno in range(node.start_point.row + 1, node.end_point.row + 2):
                assignments[lineno] = (name, symbol_type)
        for child in node.children:
            self._assign_symbol_ranges(child, assignments)

    def _find_test_files(self, repo_path: str) -> list[Path]:
        root = Path(repo_path)
        found: list[Path] = []
        for path in root.rglob("*.php"):
            if any(part in self._EXCLUDED_DIRS for part in path.parts):
                continue
            if path.name.endswith("Test.php"):
                found.append(path)
        return sorted(found)

    def _parse_test_file(self, file_path: Path, repo_path: str) -> list[TestItem]:
        try:
            source = file_path.read_text(encoding="utf-8")
        except OSError as exc:
            logger.warning("Skipping unreadable test file %s: %s", file_path, exc)
            return []

        tree = self._parser.parse(source.encode("utf-8"))
        try:
            rel_path = file_path.relative_to(repo_path).as_posix()
        except ValueError:
            rel_path = file_path.as_posix()

        imports = self._extract_imports(tree.root_node)

        items: list[TestItem] = []
        for method_node in _iter_nodes(tree.root_node, "method_declaration"):
            method_name = _node_text(method_node.child_by_field_name("name"))
            if method_name is None or not self._is_test_method(method_node, method_name):
                continue
            items.append(
                TestItem(
                    test_path=rel_path,
                    test_name=method_name,
                    imports=imports,
                    source_references=self._extract_references(method_node, method_name),
                )
            )
        return items

    @staticmethod
    def _is_test_method(method_node: Node, method_name: str) -> bool:
        """A PHPUnit test is a `test*` method, or any method carrying a `#[Test]` attribute."""
        if method_name.startswith("test"):
            return True
        for attribute_list in (c for c in method_node.children if c.type == "attribute_list"):
            for attribute in _iter_nodes(attribute_list, "attribute"):
                attr_name = attribute.children[0].text.decode("utf-8") if attribute.children else ""
                if attr_name.rsplit("\\", 1)[-1] == "Test":
                    return True
        return False

    @staticmethod
    def _extract_imports(root_node: Node) -> list[str]:
        imports: set[str] = set()
        for use_clause in _iter_nodes(root_node, "namespace_use_clause"):
            if use_clause.children:
                imports.add(use_clause.children[0].text.decode("utf-8"))
        return sorted(imports)

    @staticmethod
    def _extract_references(method_node: Node, own_name: str) -> list[str]:
        body = method_node.child_by_field_name("body")
        if body is None:
            return []
        references = {node.text.decode("utf-8") for node in _iter_nodes(body, "name")}
        references.discard(own_name)
        references.discard("this")
        return sorted(references)


ADAPTERS: list[LanguageAdapter] = [PythonAdapter(), PhpAdapter()]


def adapter_for_file(filename: str) -> LanguageAdapter | None:
    """Returns the first registered adapter that owns filename, or None if no adapter recognizes it."""
    for adapter in ADAPTERS:
        if adapter.owns_file(filename):
            return adapter
    return None
