"""Discovers test items across a repository, via the registered language adapters."""

from src.language_adapters import ADAPTERS
from src.models import TestItem

__all__ = ["TestDiscovery", "TestItem"]


class TestDiscovery:
    """Scans a repository for tests recognized by any registered language adapter."""

    def scan(self, repo_path: str) -> list[TestItem]:
        """Returns every test discovered under repo_path, across all registered language adapters."""
        items: list[TestItem] = []
        for adapter in ADAPTERS:
            items.extend(adapter.discover_tests(repo_path))
        return items
