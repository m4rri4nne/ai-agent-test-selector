"""Tests for src.test_discovery.TestDiscovery."""

from pathlib import Path

from src.test_discovery import TestDiscovery


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_scan_finds_test_prefixed_and_suffixed_files(tmp_path: Path) -> None:
    _write(
        tmp_path / "tests" / "test_payment.py",
        (
            "import pytest\n"
            "from src.payment import process_refund\n\n"
            "def test_refund_success():\n"
            "    assert process_refund(10) == 10\n"
        ),
    )
    _write(
        tmp_path / "tests" / "orders_test.py",
        "def test_create_order():\n    assert True\n",
    )
    _write(
        tmp_path / "src" / "payment.py",
        "def process_refund(amount):\n    return amount\n",
    )

    items = TestDiscovery().scan(str(tmp_path))
    test_paths = {item.test_path for item in items}

    assert "tests/test_payment.py" in test_paths
    assert "tests/orders_test.py" in test_paths
    assert "src/payment.py" not in test_paths


def test_scan_extracts_imports_and_references(tmp_path: Path) -> None:
    _write(
        tmp_path / "tests" / "test_payment.py",
        (
            "import pytest\n"
            "from src.payment import process_refund\n\n"
            "def test_refund_success():\n"
            "    assert process_refund(10) == 10\n"
        ),
    )

    items = TestDiscovery().scan(str(tmp_path))

    assert len(items) == 1
    item = items[0]
    assert item.test_name == "test_refund_success"
    assert item.imports == ["pytest", "src.payment"]
    assert "process_refund" in item.source_references


def test_scan_excludes_common_non_source_directories(tmp_path: Path) -> None:
    _write(
        tmp_path / ".venv" / "lib" / "test_ignored.py",
        "def test_should_not_be_found():\n    assert True\n",
    )
    _write(
        tmp_path / "tests" / "test_real.py",
        "def test_should_be_found():\n    assert True\n",
    )

    items = TestDiscovery().scan(str(tmp_path))

    test_names = {item.test_name for item in items}
    assert test_names == {"test_should_be_found"}
