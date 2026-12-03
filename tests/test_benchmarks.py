import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

_HAS_SMOKE_DEPS = bool(shutil.which("omawarden") and importlib.util.find_spec("cryptography"))

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "docs" / "benchmarks" / "run_benchmarks.py"
REPORT = ROOT / "docs" / "benchmarks" / "overlay-vs-omawarden-app-2026-12-03.md"
RESULTS = ROOT / "docs" / "benchmarks" / "results-2026-12-03.json"
GLOSSARY = ROOT / "GLOSSARY.md"


class BenchmarkRunnerSeamTest(unittest.TestCase):
    def test_glossary_defines_omawarden_app_without_implementation_details(self):
        text = GLOSSARY.read_text(encoding="utf-8")
        self.assertIn("**Omawarden App**:", text)
        # Extract the Omawarden App entry block up to the next blank line
        start = text.index("**Omawarden App**:")
        entry = text[start:].split("\n\n", 1)[0]
        self.assertIn("_Avoid_:", entry)
        for impl_detail in ("GTK", "NSH", "TSX", "Rust", "QML", "Quickshell"):
            self.assertNotIn(
                impl_detail,
                entry,
                msg=f"GLOSSARY.md entry for Omawarden App should not contain implementation detail {impl_detail!r}",
            )

    def test_benchmark_report_and_results_meet_contract(self):
        self.assertTrue(REPORT.is_file(), msg=f"Benchmark report missing: {REPORT}")
        self.assertTrue(RESULTS.is_file(), msg=f"Benchmark results JSON missing: {RESULTS}")

        report_text = REPORT.read_text(encoding="utf-8")
        for required in (
            "Overlay",
            "Omawarden App",
            "Omawarden Engine",
            "100",
            "1,000",
            "5,000",
            "0.4.0",
            "0.6.0",
            "Pss_Anon",
            "special:bench",
        ):
            self.assertIn(required, report_text, msg=f"Report missing expected section/term: {required}")

        # Ensure zero personal home directory paths or real credential leaks
        self.assertNotIn("/home/", report_text)
        self.assertNotIn("/home/", RESULTS.read_text(encoding="utf-8"))

        raw = json.loads(RESULTS.read_text(encoding="utf-8"))
        for scale in ("100", "1000", "5000"):
            self.assertIn(scale, raw["scales"])
            self.assertEqual(raw["scales"][scale]["vault"]["cipher_count"], int(scale))

    @unittest.skipUnless(_HAS_SMOKE_DEPS, "requires omawarden binary and cryptography package")
    def test_smoke_mode_seeds_isolated_vault_unlocks_daemon_and_cleans_up(self):
        self.assertTrue(RUNNER.is_file(), msg=f"Benchmark runner missing: {RUNNER}")
        with tempfile.TemporaryDirectory(prefix="omawarden-bench-test-") as tmp:
            out_json = Path(tmp) / "smoke.json"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(RUNNER),
                    "--smoke",
                    "--skip-gui",
                    "--output",
                    str(out_json),
                ],
                capture_output=True,
                text=True,
                timeout=120,
            )
            self.assertEqual(
                proc.returncode,
                0,
                msg=f"Runner failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}",
            )
            self.assertTrue(out_json.is_file(), msg="Runner did not write JSON output")
            data = json.loads(out_json.read_text(encoding="utf-8"))

            self.assertIn("environment", data)
            self.assertIn("scales", data)
            self.assertIn("10", data["scales"])

            scale_10 = data["scales"]["10"]
            self.assertEqual(scale_10["vault"]["cipher_count"], 10)
            self.assertGreater(scale_10["vault"]["json_bytes"], 0)
            self.assertIn("daemon", scale_10)
            self.assertGreater(scale_10["daemon"]["rss_mb"], 0)
            self.assertIn("ipc", scale_10)
            self.assertGreater(scale_10["ipc"]["cli_list_ms"]["median"], 0)
            self.assertGreater(scale_10["ipc"]["socket_list_ms"]["median"], 0)

            # Verify no isolated daemon PID leaked after runner exit
            isolated_pid = scale_10["daemon"].get("pid")
            if isolated_pid is not None:
                self.assertFalse(
                    Path(f"/proc/{isolated_pid}").exists(),
                    msg=f"Isolated daemon PID {isolated_pid} was not cleaned up",
                )


if __name__ == "__main__":
    unittest.main()
