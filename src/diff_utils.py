"""Unified-diff hunk parsing shared by every language adapter (the patch format itself isn't language-specific)."""

import re
from collections.abc import Callable
from dataclasses import dataclass

from src.models import ChangedSymbol

_HUNK_HEADER_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")

# Maps a reconstructed-source line number to the (symbol_name, symbol_type) enclosing it.
SymbolMap = dict[int, tuple[str, str]]


@dataclass
class Hunk:
    new_start: int
    lines: list[tuple[str, str]]  # (marker, content) where marker in {" ", "+", "-"}


def iter_hunks(patch: str) -> list[Hunk]:
    """Splits a unified-diff patch into its hunks."""
    hunks: list[Hunk] = []
    current: Hunk | None = None

    for line in patch.splitlines():
        header_match = _HUNK_HEADER_RE.match(line)
        if header_match:
            current = Hunk(new_start=int(header_match.group(1)), lines=[])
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


def changed_lines(hunk: Hunk) -> list[int]:
    """Returns the new-file line numbers that were added or kept in this hunk."""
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


def reconstruct_source(hunk: Hunk) -> tuple[str, dict[int, int]]:
    """Rebuilds the post-change source for a hunk, plus a map from reconstructed line -> new-file line."""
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


def _recon_line_for(line_map: dict[int, int], new_line: int) -> int | None:
    for recon_line, mapped_new_line in line_map.items():
        if mapped_new_line == new_line:
            return recon_line
    return None


def extract_changed_symbols(
    filename: str, patch: str, symbol_map_for_source: Callable[[str], SymbolMap | None]
) -> list[ChangedSymbol]:
    """Maps a file's diff patch to the symbols it touched.

    This bookkeeping (walk hunks, reconstruct source, map changed lines to a symbol, group by
    symbol) is identical across languages; the only per-language piece is symbol_map_for_source,
    which turns one hunk's reconstructed source into a {line: (name, type)} map, or None if the
    hunk couldn't be parsed.
    """
    found: dict[tuple[str, str], ChangedSymbol] = {}
    unmatched_lines: list[int] = []

    for hunk in iter_hunks(patch):
        source, line_map = reconstruct_source(hunk)
        hunk_changed_lines = changed_lines(hunk)

        symbol_map = symbol_map_for_source(source)
        if symbol_map is None:
            unmatched_lines.extend(hunk_changed_lines)
            continue

        for new_line in hunk_changed_lines:
            recon_line = _recon_line_for(line_map, new_line)
            symbol = symbol_map.get(recon_line) if recon_line is not None else None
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
