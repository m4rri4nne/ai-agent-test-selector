"""Tests for src.diff_parser.DiffParser."""

from src.diff_parser import DiffParser


def test_parse_simple_function_modified() -> None:
    files = [
        {
            "filename": "src/sample.py",
            "status": "modified",
            "patch": (
                "@@ -1,4 +1,4 @@\n"
                " def foo(x):\n"
                "-    return x\n"
                "+    return x + 1\n"
                " \n"
            ),
            "additions": 1,
            "deletions": 1,
        }
    ]

    symbols = DiffParser().parse(files)

    assert len(symbols) == 1
    symbol = symbols[0]
    assert symbol.file_path == "src/sample.py"
    assert symbol.symbol_name == "foo"
    assert symbol.symbol_type == "function"
    assert symbol.lines_changed == [2]


def test_parse_method_modified() -> None:
    files = [
        {
            "filename": "src/account.py",
            "status": "modified",
            "patch": (
                "@@ -1,7 +1,7 @@\n"
                " class Account:\n"
                "     def __init__(self, balance):\n"
                "         self.balance = balance\n"
                " \n"
                "     def deposit(self, amount):\n"
                "-        self.balance += amount\n"
                "+        self.balance += amount * 1.0\n"
            ),
            "additions": 1,
            "deletions": 1,
        }
    ]

    symbols = DiffParser().parse(files)

    assert len(symbols) == 1
    symbol = symbols[0]
    assert symbol.file_path == "src/account.py"
    assert symbol.symbol_name == "deposit"
    assert symbol.symbol_type == "method"
    assert symbol.lines_changed == [6]


def test_parse_non_python_file() -> None:
    files = [
        {
            "filename": "README.md",
            "status": "modified",
            "patch": "@@ -1,2 +1,2 @@\n-Old title\n+New title\n line two\n",
            "additions": 1,
            "deletions": 1,
        }
    ]

    symbols = DiffParser().parse(files)

    assert len(symbols) == 1
    symbol = symbols[0]
    assert symbol.file_path == "README.md"
    assert symbol.symbol_name == "README.md"
    assert symbol.symbol_type == "unknown"
    assert symbol.lines_changed == []
