"""Tests for src.language_adapters (the LanguageAdapter registry)."""

from src.language_adapters import PhpAdapter, PythonAdapter, adapter_for_file


def test_adapter_for_file_returns_python_adapter_for_py_files() -> None:
    adapter = adapter_for_file("src/sample.py")

    assert adapter is not None
    assert adapter.name == "python"


def test_adapter_for_file_returns_php_adapter_for_php_files() -> None:
    adapter = adapter_for_file("src/Sample.php")

    assert adapter is not None
    assert adapter.name == "php"


def test_adapter_for_file_returns_none_for_unrecognized_extension() -> None:
    assert adapter_for_file("README.md") is None


def test_python_adapter_format_run_command() -> None:
    adapter = PythonAdapter()

    assert adapter.format_run_command([]) == "pytest"
    assert adapter.format_run_command(["tests/test_a.py", "tests/test_b.py"]) == (
        "pytest tests/test_a.py tests/test_b.py -v"
    )


def test_php_adapter_format_run_command() -> None:
    adapter = PhpAdapter()

    assert adapter.format_run_command([]) == "vendor/bin/phpunit"
    assert adapter.format_run_command(["tests/ATest.php", "tests/BTest.php"]) == (
        "vendor/bin/phpunit tests/ATest.php tests/BTest.php"
    )
