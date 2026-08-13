"""Result types shared by every language adapter."""

from dataclasses import dataclass, field
from typing import Literal

SymbolType = Literal["function", "class", "method", "unknown"]


@dataclass
class ChangedSymbol:
    """A single function/class/method (or whole file) touched by a diff."""

    file_path: str
    symbol_name: str
    symbol_type: SymbolType
    lines_changed: list[int] = field(default_factory=list)


@dataclass
class TestItem:
    """A single discovered test function/method."""

    test_path: str
    test_name: str
    imports: list[str] = field(default_factory=list)
    source_references: list[str] = field(default_factory=list)
