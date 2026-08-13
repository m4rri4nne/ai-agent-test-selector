"""Tests for src.diff_parser.DiffParser against PHP diffs, via the PhpAdapter."""

from src.diff_parser import DiffParser


def test_parse_simple_function_modified() -> None:
    files = [
        {
            "filename": "src/sample.php",
            "status": "modified",
            "patch": (
                "@@ -1,4 +1,4 @@\n"
                " function foo($x) {\n"
                "-    return $x;\n"
                "+    return $x + 1;\n"
                " }\n"
            ),
            "additions": 1,
            "deletions": 1,
        }
    ]

    symbols = DiffParser().parse(files)

    assert len(symbols) == 1
    symbol = symbols[0]
    assert symbol.file_path == "src/sample.php"
    assert symbol.symbol_name == "foo"
    assert symbol.symbol_type == "function"
    assert symbol.lines_changed == [2]


def test_parse_method_modified() -> None:
    files = [
        {
            "filename": "src/Account.php",
            "status": "modified",
            "patch": (
                "@@ -1,9 +1,9 @@\n"
                " class Account {\n"
                "     public function __construct($balance) {\n"
                "         $this->balance = $balance;\n"
                "     }\n"
                " \n"
                "     public function deposit($amount) {\n"
                "-        $this->balance += $amount;\n"
                "+        $this->balance += $amount * 1.0;\n"
                "     }\n"
                " }\n"
            ),
            "additions": 1,
            "deletions": 1,
        }
    ]

    symbols = DiffParser().parse(files)

    assert len(symbols) == 1
    symbol = symbols[0]
    assert symbol.file_path == "src/Account.php"
    assert symbol.symbol_name == "deposit"
    assert symbol.symbol_type == "method"
    assert symbol.lines_changed == [7]


def test_parse_non_php_file() -> None:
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
