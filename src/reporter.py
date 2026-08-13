"""Formats and displays the final test-selection result."""

import json

from rich.console import Console
from rich.table import Table

_RELEVANCE_STYLES = {"high": "bold green", "medium": "yellow", "low": "dim white"}


class Reporter:
    """Renders a test-selection result as a rich table or as JSON."""

    def __init__(self, console: Console | None = None) -> None:
        self._console = console or Console()

    def print_table(self, result: dict) -> None:
        """Prints the result as a colored table, followed by the command(s) to run the selected tests."""
        table = Table(title=f"AI Test Selector — PR #{result['pr']} ({result['repo']})")
        table.add_column("Test")
        table.add_column("Relevance")
        table.add_column("Confidence", justify="right")
        table.add_column("Reason")

        for test in result["tests"]:
            relevance = test["relevance"]
            style = _RELEVANCE_STYLES.get(relevance, "white")
            table.add_row(
                f"{test['test_path']}::{test['test_name']}",
                f"[{style}]{relevance}[/{style}]",
                f"{test['confidence_score']:.2f}",
                test["reason"],
            )

        self._console.print(table)
        self._console.print(
            f"\n[bold]Selected {result['total_selected']}/{result['total_available']} tests "
            f"(avg confidence: {result['avg_confidence']:.2f})[/bold]"
        )
        if result["run_command"]:
            self._console.print(f"\n[bold cyan]{result['run_command']}[/bold cyan]")

    def print_json(self, result: dict) -> None:
        """Prints the result as formatted JSON."""
        self._console.print_json(self.to_json(result))

    def to_json(self, result: dict) -> str:
        """Returns the result serialized as indented JSON."""
        return json.dumps(result, indent=2, ensure_ascii=False)
