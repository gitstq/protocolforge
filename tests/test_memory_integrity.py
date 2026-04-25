"""Tests for ProtocolForge memory and integrity modules."""

import unittest
import tempfile
from pathlib import Path
from protocolforge.memory import MemoryManager
from protocolforge.integrity import SupplyChainVerifier
from protocolforge.report import Report, ReportSection, generate_execution_report


class TestMemoryManager(unittest.TestCase):
    def test_append_entry(self):
        mgr = MemoryManager()
        entry = mgr.append(
            file="session-handoff", kind="state", status="done",
            summary="Completed task X", author="agent",
            correlation_id="sess-001",
        )
        self.assertEqual(entry.kind, "state")
        self.assertEqual(entry.summary, "Completed task X")

    def test_duplicate_rejection(self):
        mgr = MemoryManager()
        mgr.append("session-handoff", "state", "done", "Same summary")
        with self.assertRaises(ValueError):
            mgr.append("session-handoff", "state", "done", "Same summary")

    def test_duplicate_allowed(self):
        mgr = MemoryManager()
        mgr.append("session-handoff", "state", "done", "Same summary")
        entry = mgr.append("session-handoff", "state", "done", "Same summary", allow_duplicate=True)
        self.assertIsNotNone(entry)

    def test_secret_detection(self):
        mgr = MemoryManager()
        with self.assertRaises(ValueError):
            mgr.append("session-handoff", "state", "done", 
                       "Key: sk-abcdefghijklmnopqrstuvwxyz1234567890")

    def test_github_pat_detection(self):
        mgr = MemoryManager()
        with self.assertRaises(ValueError):
            mgr.append("session-handoff", "state", "done",
                       "Token: github_pat_11ANPVICI0hYHkYbgX2bDS_1234567890")

    def test_placeholder_suppression(self):
        mgr = MemoryManager()
        # Should not raise - placeholders are allowed
        mgr.append("session-handoff", "state", "done",
                   "Use ${API_KEY} for authentication")

    def test_search(self):
        mgr = MemoryManager()
        mgr.append("session-handoff", "state", "done", "Auth work", tags=["auth"])
        mgr.append("session-handoff", "state", "done", "DB work", tags=["database"])
        results = mgr.search(tag="auth")
        self.assertEqual(len(results), 1)

    def test_latest(self):
        mgr = MemoryManager()
        for i in range(5):
            mgr.append("session-handoff", "state", "done", f"Entry {i}")
        latest = mgr.latest("session-handoff", 3)
        self.assertEqual(len(latest), 3)

    def test_rotate(self):
        mgr = MemoryManager()
        for i in range(10):
            mgr.append("session-handoff", "state", "done", f"Entry {i}", allow_duplicate=True)
        archived = mgr.rotate("session-handoff", keep_last=5)
        self.assertEqual(archived, 5)

    def test_save_and_load(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            mgr1 = MemoryManager()
            mgr1.append("session-handoff", "state", "done", "Test entry", tags=["test"])
            mgr1.save(Path(tmpdir))

            mgr2 = MemoryManager()
            mgr2.load(Path(tmpdir))
            latest = mgr2.latest("session-handoff", 1)
            self.assertEqual(len(latest), 1)
            self.assertEqual(latest[0].summary, "Test entry")


class TestSupplyChainVerifier(unittest.TestCase):
    def test_compute_sha256(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write("test content")
            f.flush()
            sha = SupplyChainVerifier.compute_sha256(Path(f.name))
            self.assertEqual(len(sha), 64)

    def test_build_manifest(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create test files
            (Path(tmpdir) / "test.py").write_text("print('hello')", encoding="utf-8")
            (Path(tmpdir) / "test.md").write_text("# Hello", encoding="utf-8")

            verifier = SupplyChainVerifier()
            manifest = verifier.build_manifest(Path(tmpdir))
            self.assertTrue(len(manifest) >= 2)

    def test_verify_clean(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "test.py").write_text("print('hello')", encoding="utf-8")
            verifier = SupplyChainVerifier()
            verifier.build_manifest(root)
            report = verifier.verify(root)
            self.assertTrue(report.is_clean)

    def test_verify_tampered(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            test_file = root / "test.py"
            test_file.write_text("original", encoding="utf-8")
            verifier = SupplyChainVerifier()
            verifier.build_manifest(root)
            # Tamper the file
            test_file.write_text("tampered", encoding="utf-8")
            report = verifier.verify(root)
            self.assertFalse(report.is_clean)
            self.assertTrue(len(report.tampered) > 0)

    def test_verify_missing(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "test.py").write_text("content", encoding="utf-8")
            verifier = SupplyChainVerifier()
            verifier.build_manifest(root)
            # Delete the file
            (root / "test.py").unlink()
            report = verifier.verify(root)
            self.assertFalse(report.is_clean)

    def test_save_and_load_manifest(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "test.py").write_text("content", encoding="utf-8")
            manifest_path = root / "MANIFEST.sha256"
            verifier = SupplyChainVerifier(manifest_path=manifest_path)
            verifier.build_manifest(root)
            verifier.save_manifest()

            verifier2 = SupplyChainVerifier(manifest_path=manifest_path)
            verifier2.load_manifest()
            self.assertEqual(len(verifier2.get_manifest()), len(verifier.get_manifest()))


class TestReport(unittest.TestCase):
    def test_markdown_report(self):
        report = Report(title="Test Report")
        report.add_section("Summary", "All tests passed")
        md = report.to_markdown()
        self.assertIn("Test Report", md)
        self.assertIn("All tests passed", md)

    def test_html_report(self):
        report = Report(title="Test Report")
        report.add_section("Summary", "All tests passed")
        html = report.to_html()
        self.assertIn("<!DOCTYPE html>", html)
        self.assertIn("Test Report", html)

    def test_json_report(self):
        report = Report(title="Test Report")
        report.add_section("Summary", "Details here")
        j = report.to_json()
        self.assertIn("Test Report", j)

    def test_execution_report(self):
        result = {
            "protocol_name": "code-review",
            "success": True,
            "steps_completed": 4,
            "steps_total": 4,
            "duration_seconds": 1.5,
        }
        report = generate_execution_report(result)
        md = report.to_markdown()
        self.assertIn("code-review", md)
        self.assertIn("✅", md)

    def test_save_report(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            report = Report(title="Test")
            report.add_section("Section", "Content")
            path = Path(tmpdir) / "report.md"
            report.save(path, format="markdown")
            self.assertTrue(path.exists())
            content = path.read_text(encoding="utf-8")
            self.assertIn("Test", content)


if __name__ == "__main__":
    unittest.main()
