from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class AcceptanceTest(unittest.TestCase):
    def run_check(self, package, command):
        return subprocess.run(
            [sys.executable, "-X", "utf8", "-B", str(package / "scripts/acceptance.py"), command],
            cwd=package.parent, capture_output=True, text=True, encoding="utf-8",
        )

    def test_archive_is_verified_from_outside_package(self):
        result = self.run_check(ROOT, "archive")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("29 archived files", result.stdout)

    def test_modified_archive_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            package = Path(folder) / "portable package"
            shutil.copytree(ROOT, package)
            with (package / "results/S2/comparison.csv").open("ab") as file:
                file.write(b"tampered\n")
            result = self.run_check(package, "archive")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("integrity mismatch", result.stderr)

    def test_aggregate_reconciliation(self):
        result = self.run_check(ROOT, "numbers")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("718 author-years, 694 candidate authors", result.stdout)
        self.assertIn("S2 aggregate reweighting: 4 methods", result.stdout)

    def test_unlisted_payload_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            package = Path(folder) / "portable package"
            shutil.copytree(ROOT, package)
            (package / "data/unlisted.csv").write_text("dummy", encoding="utf-8")
            result = self.run_check(package, "package")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("manifest coverage mismatch", result.stderr)
