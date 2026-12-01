"""End-to-end acceptance gates for the multi-repository migration.

These assert externally observable state at each repository seam: which
repositories exist, whether a published URL still downloads, what the generated
AUR definitions point at, and whether the user-data contract survived the move.
"""

import json
import subprocess
import tempfile
import unittest
import urllib.request
from pathlib import Path

from gh_support import DEST, ENGINE, all_pages, file_at, gh_api

APP = "omawarden/omawarden-app"
HOME = "omawarden/home"
PLUGIN_TAG = "omarchy-bitwarden-0.15.0"
# Legacy pre-split release; the asset and redirect gates pin it. The update
# check follows the engine's actual latest release instead of this constant.
ENGINE_TAG = "omawarden-0.12.2"


def release(repo, tag):
    return json.loads(gh_api(f"repos/{repo}/releases/tags/{tag}"))


def download_head(url):
    """Return (status, length) for a URL, following GitHub's redirects."""
    request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "omawarden-gate"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.status, int(response.headers.get("content-length", 0))


class AcceptanceGate(unittest.TestCase):
    def test_four_repositories_exist_and_are_public(self):
        for repo in (ENGINE, DEST, APP, HOME):
            with self.subTest(repo=repo):
                data = json.loads(gh_api(f"repos/{repo}"))
                self.assertFalse(data["private"], msg=f"{repo} is private")
                self.assertFalse(data["archived"], msg=f"{repo} is archived")

    def test_the_old_repository_url_still_reaches_the_plugin_history(self):
        # The transfer redirects the old path to the plugin repository, which
        # keeps every branch, tag and release of the pre-split history.
        old = subprocess.check_output(
            ["git", "ls-remote", "https://github.com/icyleaf/omarchy-bitwarden.git", "refs/heads/develop"],
            text=True,
        ).split()[0]
        new = subprocess.check_output(
            ["git", "ls-remote", f"https://github.com/{DEST}.git", "refs/heads/develop"], text=True
        ).split()[0]
        self.assertEqual(old, new)

    def test_published_release_assets_still_download(self):
        for repo, tag in ((ENGINE, ENGINE_TAG), (DEST, PLUGIN_TAG)):
            data = release(repo, tag)
            self.assertTrue(data["assets"], msg=f"{tag} has no assets")
            for asset in data["assets"]:
                with self.subTest(asset=f"{tag}:{asset['name']}"):
                    self.assertEqual(asset["state"], "uploaded")
                    self.assertGreater(asset["size"], 0)
            smallest = min(data["assets"], key=lambda a: a["size"])
            status, length = download_head(smallest["browser_download_url"])
            self.assertEqual(status, 200)
            self.assertEqual(length, smallest["size"])

    def test_the_aur_0122_asset_survives_the_redirect(self):
        # `omawarden-bin` still references the pre-split release until the
        # engine publishes 0.20.0; that URL must keep serving the artifact.
        url = (
            "https://github.com/icyleaf/omarchy-bitwarden/releases/download/"
            f"{ENGINE_TAG}/omawarden-0.12.2-x86_64-unknown-linux-gnu.tar.gz"
        )
        status, length = download_head(url)
        self.assertEqual(status, 200)
        self.assertGreater(length, 1_000_000)

    def test_aur_definitions_keep_their_names_and_target_the_engine(self):
        git_pkgbuild = file_at(ENGINE, ".github/workflows/release-aur-git.yml")
        self.assertIn("pkgname=omawarden-git", git_pkgbuild)
        self.assertIn("provides=('omawarden' 'omawarden-bin')", git_pkgbuild)
        self.assertIn("conflicts=('omawarden' 'omawarden-bin')", git_pkgbuild)
        self.assertIn("git+https://github.com/${{ github.repository }}.git#branch=develop", git_pkgbuild)

        bin_pkgbuild = file_at(ENGINE, ".github/workflows/release-omawarden.yml")
        self.assertIn("pkgname=omawarden-bin", bin_pkgbuild)
        self.assertIn("provides=('omawarden')", bin_pkgbuild)
        self.assertIn(
            "https://github.com/${{ github.repository }}/releases/download/${RAW_TAG}", bin_pkgbuild
        )

    def test_user_data_contract_survived_the_move(self):
        # The pre-split engine lives in the plugin repository's history; the
        # post-split engine is the root workspace. Same socket, same Keyring
        # service, same XDG directory names.
        pairs = (
            ("keyring service", "omawarden/src/keyring.rs", "omawarden-engine/src/keyring/mod.rs",
             'SERVICE_NAME: &str = "omarchy-bitwarden"'),
            ("daemon socket", "omawarden/src/daemon/protocol.rs", "omawarden-engine/src/daemon/protocol.rs",
             'join("omawarden.sock")'),
            ("protocol version", "omawarden/src/daemon/protocol.rs",
             "omawarden-engine/src/daemon/protocol.rs", "CURRENT_PROTOCOL_VERSION: u32 = 1"),
        )
        for name, before_path, after_path, needle in pairs:
            before = file_at(DEST, before_path, ref=PLUGIN_TAG)
            after = file_at(ENGINE, after_path)
            with self.subTest(contract=name):
                self.assertIn(needle, before)
                self.assertIn(needle, after)

    def test_the_overlay_update_check_reads_the_engine_releases(self):
        script = file_at(DEST, "scripts/check-update.sh")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "check-update.sh"
            path.write_text(script, encoding="utf-8")
            output = subprocess.run(
                ["bash", str(path)], capture_output=True, text=True, timeout=120
            ).stdout.strip()
        self.assertTrue(output, msg="update check produced no output")
        payload = json.loads(output)
        self.assertTrue(payload["ok"])
        # The check must follow whatever the engine repository publishes now,
        # not the release that happened to be newest during the migration.
        latest = gh_api(f"repos/{ENGINE}/releases/latest", "--jq", ".tag_name")
        self.assertEqual(payload["tag"], latest, msg="update check ignores the engine's latest release")
        self.assertTrue(payload["tag"].startswith("omawarden-"))
        self.assertIn(f"https://github.com/{ENGINE}/releases/tag/", payload["url"])

    def test_the_app_pins_the_engine_repository(self):
        manifest = file_at(APP, "Cargo.toml")
        if "github.com/icyleaf/omarchy-bitwarden" in manifest:
            self.skipTest("the app repoint pull request is still awaiting maintainer merge")
        self.assertIn('git = "https://github.com/omawarden/omawarden.git"', manifest)
        self.assertIn('package = "omawarden-engine"', manifest)
        revision = manifest.split('rev = "')[1].split('"')[0]
        commit = json.loads(gh_api(f"repos/{ENGINE}/commits/{revision}"))
        self.assertEqual(commit["sha"], revision)


if __name__ == "__main__":
    unittest.main()
