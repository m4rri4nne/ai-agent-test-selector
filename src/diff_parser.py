"""Extracts the symbols (functions/classes/methods) touched by a PR diff."""

import ast
import logging
import re
import textwrap
from dataclasses import dataclass, field
from typing import Literal

logger = logging.getLogger(__name__)

SymbolType = Literal["function", "class", "method", "unknown"]

_HUNK_HEADER_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


@dataclass
class ChangedSymbol:
    """A single function/class/method (or whole file) touched by a diff."""

    file_path: str
    symbol_name: str
    symbol_type: SymbolType
    lines_changed: list[int] = field(default_factory=list)


@dataclass
class _Hunk:
    new_start: int
    lines: list[tuple[str, str]]  # (marker, content) where marker in {" ", "+", "-"}


class _SymbolVisitor(ast.NodeVisitor):
    """Maps each line of a parsed AST to its innermost enclosing function/class/method."""

    def __init__(self) -> None:
        self.assignments: dict[int, tuple[str, str]] = {}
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


class DiffParser:
    """Parses PR file diffs and identifies which symbols were changed."""

    def parse(self, files: list[dict]) -> list[ChangedSymbol]:
        """Returns the list of changed symbols across all given PR files."""
        symbols: list[ChangedSymbol] = []
        for pr_file in files:
            filename = pr_file.get("filename", "")
            patch = pr_file.get("patch")

            if not filename.endswith(".py") or not patch:
                symbols.append(
                    ChangedSymbol(file_path=filename, symbol_name=filename, symbol_type="unknown")
                )
                continue

            symbols.extend(self._parse_python_file(filename, patch))
        return symbols

    def _parse_python_file(self, filename: str, patch: str) -> list[ChangedSymbol]:
        hunks = self._iter_hunks(patch)
        found: dict[tuple[str, str], ChangedSymbol] = {}
        unmatched_lines: list[int] = []

        for hunk in hunks:
            source, line_map = self._reconstruct_source(hunk)
            changed_lines = self._changed_lines(hunk)

            try:
                tree = ast.parse(textwrap.dedent(source))
            except SyntaxError:
                logger.debug("Could not parse hunk in %s as Python; skipping symbol mapping", filename)
                unmatched_lines.extend(changed_lines)
                continue

            visitor = _SymbolVisitor()
            visitor.visit(tree)

            for new_line in changed_lines:
                recon_line = self._recon_line_for(line_map, new_line)
                symbol = visitor.assignments.get(recon_line) if recon_line is not None else None
                if symbol is None:
                    unmatched_lines.append(new_line)
                    continue
                name, symbol_type = symbol
                key = (name, symbol_type)
                if key in found:
                    found[key].lines_changed.append(new_line)
                else:
                    found[key] = ChangedSymbol(
                        file_path=filename, symbol_name=name, symbol_type=symbol_type, lines_changed=[new_line]
                    )

        for symbol in found.values():
            symbol.lines_changed = sorted(set(symbol.lines_changed))

        if found:
            return list(found.values())

        # No symbol could be identified for any changed line in this file.
        return [
            ChangedSymbol(
                file_path=filename,
                symbol_name=filename,
                symbol_type="unknown",
                lines_changed=sorted(set(unmatched_lines)),
            )
        ]

    @staticmethod
    def _recon_line_for(line_map: dict[int, int], new_line: int) -> int | None:
        for recon_line, mapped_new_line in line_map.items():
            if mapped_new_line == new_line:
                return recon_line
        return None

    @staticmethod
    def _iter_hunks(patch: str) -> list[_Hunk]:
        hunks: list[_Hunk] = []
        current: _Hunk | None = None

        for line in patch.splitlines():
            header_match = _HUNK_HEADER_RE.match(line)
            if header_match:
                current = _Hunk(new_start=int(header_match.group(1)), lines=[])
                hunks.append(current)
                continue
            if current is None:
                continue
            if not line:
                current.lines.append((" ", ""))
                continue
            marker, content = line[0], line[1:]
            if marker not in (" ", "+", "-"):
                continue
            current.lines.append((marker, content))

        return hunks

    @staticmethod
    def _changed_lines(hunk: _Hunk) -> list[int]:
        changed: list[int] = []
        new_line = hunk.new_start
        for marker, _content in hunk.lines:
            if marker == "+":
                changed.append(new_line)
                new_line += 1
            elif marker == " ":
                new_line += 1
            # marker == "-": line only existed in the old file, no new-line number
        return changed

    @staticmethod
    def _reconstruct_source(hunk: _Hunk) -> tuple[str, dict[int, int]]:
        new_line = hunk.new_start
        src_lines: list[str] = []
        line_map: dict[int, int] = {}
        recon_idx = 1

        for marker, content in hunk.lines:
            if marker == "-":
                continue
            src_lines.append(content)
            line_map[recon_idx] = new_line
            recon_idx += 1
            new_line += 1

        return "\n".join(src_lines), line_map
