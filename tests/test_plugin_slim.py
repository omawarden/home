import json
import subprocess
import unittest

from gh_support import DEST, ENGINE, all_pages, file_at, gh_api

PLUGIN = DEST


def exists_at(repo, path, ref="develop"):
    try:
        gh_api(f"repos/{repo}/contents/{path}?ref={ref}", "--jq", ".sha")
        return True
    except subprocess.CalledProcessError:
        return False


class PluginSlimGate(unittest.TestCase):
    def test_engine_sources_packaging_and_automation_are_gone(self):
        for path in (
            "omawarden",
            "packaging",
            ".github/dependabot.yml",
            ".github/workflows/release-omawarden.yml",
            ".github/workflows/release-dev-omawarden.yml",
            ".github/workflows/release-aur-git.yml",
            "scripts/package-dev.sh",
            "scripts/package-git.sh",
            "scripts/test-mtls.sh",
        ):
            with self.subTest(path=path):
                self.assertFalse(exists_at(PLUGIN, path), msg=f"engine artefact still present: {path}")

    def test_only_overlay_workflows_remain(self):
        names = {w["name"] for w in all_pages(f"repos/{PLUGIN}/contents/.github/workflows?ref=develop")}
        self.assertEqual(
            names,
            {"auto-release-pr.yml", "auto-tag.yml", "ci.yml", "release-plugin.yml"},
            msg=f"unexpected plugin workflows: {sorted(names)}",
        )

    def test_ci_is_frontend_only(self):
        ci = file_at(PLUGIN, ".github/workflows/ci.yml")
        self.assertIn("frontend:", ci)
        self.assertNotIn("backend:", ci)
        self.assertNotIn("cargo", ci)
        self.assertNotIn("omawarden/**", ci)

    def test_update_check_points_at_the_engine_repository(self):
        script = file_at(PLUGIN, "scripts/check-update.sh")
        self.assertIn("omawarden/omawarden", script)
        self.assertNotIn("icyleaf/omarchy-bitwarden", script)
        qml = file_at(PLUGIN, "OmarchyBitwarden.qml")
        self.assertIn("https://github.com/omawarden/omawarden/releases/tag/", qml)
        self.assertIn(r"\/omawarden\/", qml, msg="release URL validation must accept the engine repository")
        self.assertNotIn("github.com/icyleaf/omarchy-bitwarden", qml)

    def test_plugin_release_tooling_is_plugin_scoped(self):
        auto_tag = file_at(PLUGIN, ".github/workflows/auto-tag.yml")
        self.assertIn("manifest.json", auto_tag)
        self.assertNotIn("omawarden/Cargo.toml", auto_tag)
        self.assertNotIn("release-omawarden.yml", auto_tag)
        release = file_at(PLUGIN, ".github/workflows/release-plugin.yml")
        self.assertNotIn("--exclude-path", release)
        self.assertIn('tag-pattern "^omarchy-bitwarden-v?[0-9].*"', release)
        cliff = file_at(PLUGIN, "cliff.toml")
        self.assertIn('tag_pattern = "^omarchy-bitwarden-v?[0-9].*"', cliff)

    def test_docs_are_thin_pointers_to_home(self):
        for path in ("docs/adr", "docs/agents", "CONTRIBUTING.md", "GLOSSARY.md"):
            with self.subTest(path=path):
                self.assertFalse(exists_at(PLUGIN, path), msg=f"local docs copy still present: {path}")
        agents = file_at(PLUGIN, "AGENTS.md")
        self.assertIn("omawarden/home", agents)
        self.assertIn("ADR", agents)
        self.assertIn("icyleaf.bitwarden", agents)

    def test_plugin_identity_and_release_history_are_unchanged(self):
        manifest = json.loads(file_at(PLUGIN, "manifest.json"))
        self.assertEqual(manifest["id"], "icyleaf.bitwarden")
        self.assertEqual(manifest["entryPoints"]["overlay"], "OmarchyBitwarden.qml")
        tags = {t["name"] for t in all_pages(f"repos/{PLUGIN}/tags?per_page=100")}
        # The plugin repository keeps its full transferred history, including
        # the historical engine tags that predate the split.
        self.assertIn("omarchy-bitwarden-0.15.0", tags)
        self.assertIn("omawarden-0.12.2", tags)
        releases = {r["tag_name"] for r in all_pages(f"repos/{PLUGIN}/releases?per_page=100")}
        self.assertIn("omarchy-bitwarden-0.15.0", releases)

    def test_plugin_repository_does_not_own_engine_releases(self):
        releases = {r["tag_name"] for r in all_pages(f"repos/{ENGINE}/releases?per_page=100")}
        self.assertIn("omawarden-0.12.2", releases)


if __name__ == "__main__":
    unittest.main()
