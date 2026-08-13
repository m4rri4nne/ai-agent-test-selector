"""Extracts the symbols (functions/classes/methods) touched by a PR diff, via the registered language adapters."""

from src.language_adapters import adapter_for_file
from src.models import ChangedSymbol, SymbolType

__all__ = ["ChangedSymbol", "DiffParser", "SymbolType"]


class DiffParser:
    """Parses PR file diffs and identifies which symbols were changed."""

    def parse(self, files: list[dict]) -> list[ChangedSymbol]:
        """Returns the list of changed symbols across all given PR files."""
        symbols: list[ChangedSymbol] = []
        for pr_file in files:
            filename = pr_file.get("filename", "")
            patch = pr_file.get("patch")
            adapter = adapter_for_file(filename)

            if adapter is None or not patch:
                symbols.append(
                    ChangedSymbol(file_path=filename, symbol_name=filename, symbol_type="unknown")
                )
                continue

            symbols.extend(adapter.extract_symbols(filename, patch))
        return symbols
