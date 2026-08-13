"""Tests for src.test_discovery.TestDiscovery against PHPUnit fixtures, via the PhpAdapter."""

from pathlib import Path

from src.test_discovery import TestDiscovery


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_scan_finds_test_suffixed_php_files(tmp_path: Path) -> None:
    _write(
        tmp_path / "tests" / "PaymentTest.php",
        (
            "<?php\n"
            "use PHPUnit\\Framework\\TestCase;\n"
            "use App\\Payment\\RefundService;\n\n"
            "class PaymentTest extends TestCase {\n"
            "    public function testRefundSuccess() {\n"
            "        $service = new RefundService();\n"
            "        $this->assertEquals(10, $service->refund(10));\n"
            "    }\n"
            "}\n"
        ),
    )
    _write(
        tmp_path / "src" / "RefundService.php",
        "<?php\nclass RefundService {\n    public function refund($amount) {\n        return $amount;\n    }\n}\n",
    )

    items = TestDiscovery().scan(str(tmp_path))
    test_paths = {item.test_path for item in items}

    assert "tests/PaymentTest.php" in test_paths
    assert "src/RefundService.php" not in test_paths


def test_scan_extracts_imports_and_references(tmp_path: Path) -> None:
    _write(
        tmp_path / "tests" / "PaymentTest.php",
        (
            "<?php\n"
            "use PHPUnit\\Framework\\TestCase;\n"
            "use App\\Payment\\RefundService;\n\n"
            "class PaymentTest extends TestCase {\n"
            "    public function testRefundSuccess() {\n"
            "        $service = new RefundService();\n"
            "        $this->assertEquals(10, $service->refund(10));\n"
            "    }\n"
            "}\n"
        ),
    )

    items = TestDiscovery().scan(str(tmp_path))

    assert len(items) == 1
    item = items[0]
    assert item.test_name == "testRefundSuccess"
    assert "PHPUnit\\Framework\\TestCase" in item.imports
    assert "App\\Payment\\RefundService" in item.imports
    assert "RefundService" in item.source_references
    assert "refund" in item.source_references


def test_scan_finds_attribute_annotated_test_methods(tmp_path: Path) -> None:
    _write(
        tmp_path / "tests" / "OrderTest.php",
        (
            "<?php\n"
            "use PHPUnit\\Framework\\Attributes\\Test;\n"
            "use PHPUnit\\Framework\\TestCase;\n\n"
            "class OrderTest extends TestCase {\n"
            "    #[Test]\n"
            "    public function itCreatesAnOrder() {\n"
            "        $this->assertTrue(true);\n"
            "    }\n"
            "}\n"
        ),
    )

    items = TestDiscovery().scan(str(tmp_path))
    test_names = {item.test_name for item in items}

    assert test_names == {"itCreatesAnOrder"}


def test_scan_excludes_vendor_directory(tmp_path: Path) -> None:
    _write(
        tmp_path / "vendor" / "somepkg" / "FooTest.php",
        "<?php\nclass FooTest {\n    public function testIgnored() {}\n}\n",
    )
    _write(
        tmp_path / "tests" / "RealTest.php",
        "<?php\nclass RealTest {\n    public function testShouldBeFound() {}\n}\n",
    )

    items = TestDiscovery().scan(str(tmp_path))
    test_names = {item.test_name for item in items}

    assert test_names == {"testShouldBeFound"}
