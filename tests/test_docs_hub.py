import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADR_DIR = ROOT / "docs" / "adr"
AGENTS_DIR = ROOT / "docs" / "agents"


class DocsHubGate(unittest.TestCase):
    def test_all_adrs_present_with_original_numbering(self):
        files = sorted(ADR_DIR.glob("[0-9][0-9][0-9][0-9]-*.md"))
        numbers = [int(path.name[:4]) for path in files]
        # Numbering is preserved across the split, and new ADRs keep appending.
        # Assert contiguous, gap-free numbering from 1 rather than a frozen
        # upper bound: a hardcoded range turns every new ADR into a gate
        # failure, which is the wrong signal for normal development.
        self.assertEqual(
            numbers,
            list(range(1, len(numbers) + 1)),
            msg="ADR numbers must be contiguous and start at 1",
        )
        for path in files:
            first_line = path.read_text(encoding="utf-8").splitlines()[0]
            self.assertTrue(
                first_line.startswith(f"# ADR {path.name[:4]}: "),
                msg=f"{path.name} has an unexpected heading: {first_line}",
            )

    def test_new_adr_records_repository_boundary_and_plugin_contract(self):
        adr_0040 = ADR_DIR.glob("0040-*.md")
        path = next(adr_0040, None)
        self.assertIsNotNone(path, msg="ADR 0040 is missing")
        text = path.read_text(encoding="utf-8")
        for repository in (
            "omawarden/omawarden",
            "omawarden/omarchy-bitwarden-plugin",
            "omawarden/omawarden-app",
            "omawarden/home",
        ):
            self.assertIn(repository, text)
        self.assertIn("icyleaf.bitwarden", text)
        self.assertIn("Overlay", text)

    def test_canonical_glossary_and_agent_docs_live_in_home(self):
        glossary = ROOT / "GLOSSARY.md"
        self.assertTrue(glossary.is_file(), msg="canonical GLOSSARY.md is missing")
        text = glossary.read_text(encoding="utf-8")
        for term in ("Omawarden Engine", "Overlay", "Daemon Protocol", "Keyring"):
            self.assertIn(term, text)

        expected = {
            "README.md",
            "contracts.md",
            "domain.md",
            "git.md",
            "issue-tracker.md",
            "security.md",
            "triage-labels.md",
            "ui.md",
        }
        actual = {path.name for path in AGENTS_DIR.glob("*.md")}
        self.assertTrue(expected <= actual, msg=f"missing agent docs: {expected - actual}")

    def test_adr_index_notes_supersession_without_rewriting_history(self):
        index = ADR_DIR / "README.md"
        self.assertTrue(index.is_file(), msg="ADR index is missing")
        text = index.read_text(encoding="utf-8").lower()
        self.assertIn("0040", text)
        self.assertIn("supersede", text)


if __name__ == "__main__":
    unittest.main()
