import re
import unittest
from pathlib import Path

from tests.gh_support import APP, DEST, ENGINE, file_at

ROOT = Path(__file__).resolve().parents[1]
MATRIX_PATH = ROOT / "docs" / "feature-matrix.md"
README_PATH = ROOT / "README.md"

EXPECTED_HEADER = (
    "| Feature | Engine / Capability | CLI | Omawarden App | Overlay (maintenance-only) | Notes |"
)
ALLOWED_STATUSES = {"✅", "🟡", "❌", "—"}


def _parse_rust_string_consts(source: str) -> dict[str, str]:
    """Return a map of `const NAME: &str = "value";` definitions in Rust source."""
    return {
        match.group("name"): match.group("value")
        for match in re.finditer(
            r'const\s+(?P<name>[A-Z0-9_]+)\s*:\s*&str\s*=\s*"(?P<value>[^"]+)"\s*;',
            source,
        )
    }


def _parse_rust_str_slice(source: str, const_name: str) -> set[str]:
    """Parse a `&[&str]` Rust const array, resolving both literals and const identifiers."""
    pattern = re.compile(
        rf"const\s+{re.escape(const_name)}\s*:\s*&\[&str\]\s*=\s*&\[(?P<body>.*?)\]\s*;",
        re.DOTALL,
    )
    match = pattern.search(source)
    if match is None:
        raise AssertionError(f"Could not find `const {const_name}: &[&str]` in source")

    consts = _parse_rust_string_consts(source)
    values: set[str] = set()
    for raw_line in match.group("body").splitlines():
        line = raw_line.split("//", 1)[0].strip().rstrip(",").strip()
        if not line:
            continue
        if line.startswith('"') and line.endswith('"'):
            values.add(line[1:-1])
        elif line in consts:
            values.add(consts[line])
        else:
            raise AssertionError(
                f"Unresolved capability entry `{line}` in `{const_name}`"
            )
    return values


class FeatureMatrixGate(unittest.TestCase):
    def test_matrix_exists_is_indexed_and_has_valid_structure(self):
        self.assertTrue(MATRIX_PATH.is_file(), msg="docs/feature-matrix.md is missing")
        readme_text = README_PATH.read_text(encoding="utf-8")
        self.assertIn(
            "docs/feature-matrix.md",
            readme_text,
            msg="README.md must link to docs/feature-matrix.md",
        )

        text = MATRIX_PATH.read_text(encoding="utf-8")
        self.assertIn("## Verified against", text)
        for repo in (ENGINE, APP, DEST):
            self.assertIn(
                f"`{repo}`",
                text,
                msg=f"Verified against table must record `{repo}`",
            )

        lines = text.splitlines()
        self.assertIn(
            EXPECTED_HEADER,
            lines,
            msg=f"Matrix must use the canonical 6-column header: {EXPECTED_HEADER}",
        )

        in_feature_table = False
        row_count = 0
        for line_no, line in enumerate(lines, start=1):
            stripped = line.strip()
            if stripped == EXPECTED_HEADER:
                in_feature_table = True
                continue
            if in_feature_table:
                if not stripped.startswith("|"):
                    in_feature_table = False
                    continue
                if set(stripped.replace("|", "").replace("-", "").strip()) == set():
                    continue
                cells = [cell.strip() for cell in stripped.strip("|").split("|")]
                self.assertEqual(
                    len(cells),
                    6,
                    msg=f"Line {line_no} in docs/feature-matrix.md must have 6 columns: {stripped}",
                )
                for col_name, status in zip(
                    ("CLI", "Omawarden App", "Overlay"), cells[2:5]
                ):
                    self.assertIn(
                        status,
                        ALLOWED_STATUSES,
                        msg=(
                            f"Line {line_no} column `{col_name}` has invalid status `{status}`; "
                            f"allowed: {sorted(ALLOWED_STATUSES)}"
                        ),
                    )
                row_count += 1

        self.assertGreater(row_count, 0, msg="Feature matrix has no feature rows")

    def test_engine_daemon_capabilities_on_develop_are_documented(self):
        protocol_rs = file_at(ENGINE, "omawarden-engine/src/daemon/protocol.rs", ref="develop")
        engine_caps = _parse_rust_str_slice(protocol_rs, "DAEMON_CAPABILITIES")
        self.assertGreater(len(engine_caps), 0, msg="DAEMON_CAPABILITIES parsed empty")

        matrix_text = MATRIX_PATH.read_text(encoding="utf-8")
        missing = sorted(cap for cap in engine_caps if f"`{cap}`" not in matrix_text)
        self.assertEqual(
            missing,
            [],
            msg=(
                f"docs/feature-matrix.md is missing DAEMON_CAPABILITIES from "
                f"{ENGINE}@develop: {missing}"
            ),
        )

    def test_app_expected_capabilities_on_develop_are_documented(self):
        daemon_source_rs = file_at(APP, "src/daemon_source.rs", ref="develop")
        app_caps = _parse_rust_str_slice(daemon_source_rs, "EXPECTED_CAPABILITIES")
        self.assertGreater(len(app_caps), 0, msg="EXPECTED_CAPABILITIES parsed empty")

        matrix_text = MATRIX_PATH.read_text(encoding="utf-8")
        missing = sorted(cap for cap in app_caps if f"`{cap}`" not in matrix_text)
        self.assertEqual(
            missing,
            [],
            msg=(
                f"docs/feature-matrix.md is missing EXPECTED_CAPABILITIES from "
                f"{APP}@develop: {missing}"
            ),
        )


if __name__ == "__main__":
    unittest.main()
