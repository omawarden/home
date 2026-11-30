import base64
import unittest

from gh_support import ENGINE, gh_api


def file_at(path):
    encoded = gh_api(f"repos/{ENGINE}/contents/{path}?ref=develop", "--jq", ".content")
    return base64.b64decode(encoded).decode("utf-8")


class EngineMiseConfigGate(unittest.TestCase):
    def test_mise_config_builds_workspace_from_root(self):
        mise = file_at(".mise.toml")
        self.assertIn("rust = \"1.99.1\"", mise)
        self.assertIn("cargo build", mise)
        self.assertIn("cargo run --", mise)
        self.assertNotIn("cd omawarden", mise, msg="mise tasks still cd into the old subdirectory")

    def test_mise_config_has_no_plugin_tasks(self):
        mise = file_at(".mise.toml")
        for plugin_marker in (
            "dev-update-omarchy-plugin",
            "dev-restart-omarchy",
            "dev-deploy-full",
            "dev-deploy-plugin",
            "manifest.json",
            "omarchy-bitwarden",
        ):
            self.assertNotIn(plugin_marker, mise, msg=f"plugin task remains in engine mise config: {plugin_marker}")
        self.assertIn("pkg-dev", mise)
        self.assertIn("pkg-git", mise)
        self.assertIn("bump-dev", mise)

    def test_packaging_scripts_point_at_engine_repository(self):
        dev = file_at("scripts/package-dev.sh")
        git = file_at("scripts/package-git.sh")
        for script in (dev, git):
            self.assertIn("github.com/omawarden/omawarden", script)
            self.assertNotIn("github.com/icyleaf/omarchy-bitwarden", script)
        self.assertIn('${ROOT_DIR}/Cargo.toml', dev)
        self.assertNotIn('${ROOT_DIR}/omawarden/Cargo.toml', dev)
        self.assertIn("pkgver=0.12.2", git, msg="stale git-package version seed was not corrected")
        self.assertIn("omawarden::git+", git)
        self.assertNotIn("omarchy-bitwarden::git+", git)

    def test_packaging_assets_and_changelog_config_are_present(self):
        for path in (
            "packaging/omawarden-policy.install",
            "packaging/org.omarchy.plugin.icyleaf.omarchy-bitwarden.policy",
            "cliff.toml",
        ):
            self.assertTrue(file_at(path).strip(), msg=f"missing packaging asset: {path}")
        self.assertIn(
            "github.com/omawarden/omawarden/commit/",
            file_at("cliff.toml"),
            msg="changelog commit links still point at the old repository",
        )


if __name__ == "__main__":
    unittest.main()
