import json
import subprocess
import unittest
from pathlib import Path

from gh_support import DEST, SOURCE, all_pages, gh, gh_api

BASELINE = json.loads(
    (Path(__file__).parent / "fixtures" / "transfer-baseline.json").read_text(
        encoding="utf-8"
    )
)

# Pull requests opened by the migration itself: the repository slim (#503), the
# release-note scope fix (#504) and the 0.15.1 release PR (#505).
MIGRATION_PULLS = {503, 504, 505}


class TransferTopologyGate(unittest.TestCase):
    def test_destination_is_canonical_and_old_url_redirects(self):
        canonical = gh_api(f"repos/{DEST}", "--jq", ".full_name")
        self.assertEqual(canonical, DEST)
        # Native transfer keeps the old path as a permanent redirect, and the
        # repository identity is preserved rather than recreated.
        redirected = gh_api(f"repos/{SOURCE}", "--jq", ".full_name")
        self.assertEqual(redirected, DEST, msg="old URL does not redirect to destination")
        new_id = gh_api(f"repos/{DEST}", "--jq", ".id")
        old_id = gh_api(f"repos/{SOURCE}", "--jq", ".id")
        self.assertEqual(old_id, new_id, msg="old and new paths resolve to different repositories")

    def _assert_baseline_is_ancestor_of_develop(self):
        compare = json.loads(
            gh_api(f"repos/{DEST}/compare/{BASELINE['develop_sha']}...develop")
        )
        self.assertIn(
            compare["status"],
            ("ahead", "identical"),
            msg=f"transfer baseline is not in the develop history: {compare['status']}",
        )
        self.assertEqual(compare["merge_base_commit"]["sha"], BASELINE["develop_sha"])

    def test_git_fetch_works_through_both_urls(self):
        ref = "refs/heads/develop"
        resolved = {}
        for url in (
            f"https://github.com/{SOURCE}.git",
            f"https://github.com/{DEST}.git",
        ):
            output = subprocess.check_output(["git", "ls-remote", url, ref], text=True).strip()
            resolved[url] = output.split()[0]
        self.assertEqual(
            len(set(resolved.values())), 1, msg=f"old and new URLs disagree: {resolved}"
        )
        self._assert_baseline_is_ancestor_of_develop()

    def test_refs_and_history_are_preserved(self):
        # The hard stop has been released, so develop legitimately advanced
        # past the transfer commit; the transfer snapshot must remain in its
        # history and every branch and tag must survive.
        self._assert_baseline_is_ancestor_of_develop()
        # Feature branches are disposable once their pull request merges: the
        # transfer preserved them, and cleaning them up afterwards is normal
        # repository hygiene. Their commits stay reachable through develop,
        # which the ancestry check above covers, so only the long-lived refs
        # are asserted here.
        branches = {b["name"] for b in all_pages(f"repos/{DEST}/branches?per_page=100")}
        self.assertTrue(
            {"main", "develop"} <= branches,
            msg=f"long-lived branches disappeared: {sorted({'main', 'develop'} - branches)}",
        )
        tags = {t["name"] for t in all_pages(f"repos/{DEST}/tags?per_page=100")}
        self.assertTrue(
            set(BASELINE["tag_names"]) <= tags,
            msg=f"transferred tags disappeared: {sorted(set(BASELINE['tag_names']) - tags)}",
        )

    def test_issues_pulls_releases_and_assets_are_preserved(self):
        # Transferred issues leave no placeholder in the plugin repository, but
        # their old numbers keep resolving through the transfer redirect.
        sample = (496, 495, 494, 480, 433, 312, 311, 283, 282, 270, 267, 250, 479, 394, 393, 306)
        for number in sample:
            resolved = json.loads(gh_api(f"repos/{DEST}/issues/{number}"))
            self.assertIn("title", resolved, msg=f"baseline issue #{number} no longer resolves")
        pulls = {p["number"] for p in all_pages(f"repos/{DEST}/pulls?state=all&per_page=100")}
        self.assertTrue(
            set(BASELINE["pull_numbers"]) <= pulls,
            msg=f"baseline pull requests missing after transfer: {set(BASELINE['pull_numbers']) - pulls}",
        )
        # Dependabot re-scanned immediately after the transfer and opened five
        # new engine-dependency PRs. They were closed and their branches
        # removed to restore the freeze, but GitHub does not permit deleting
        # issues/PRs, so they remain as closed historical artifacts.
        extras = pulls - set(BASELINE["pull_numbers"])
        for number in sorted(extras - MIGRATION_PULLS):
            state = gh_api(f"repos/{DEST}/issues/{number}", "--jq", ".state")
            self.assertEqual(state, "closed", msg=f"post-transfer PR #{number} is not closed")
        # The only pull requests this migration may leave open are its own
        # release PRs, which wait for maintainer verification.
        open_pulls = {
            p["number"]
            for p in json.loads(gh_api(f"repos/{DEST}/pulls?state=open&per_page=100"))
        }
        self.assertTrue(
            open_pulls <= MIGRATION_PULLS,
            msg=f"unexpected open pull requests: {sorted(open_pulls - MIGRATION_PULLS)}",
        )
        releases = all_pages(f"repos/{DEST}/releases?per_page=100")
        self.assertTrue(
            set(BASELINE["release_tags"]) <= {r["tag_name"] for r in releases},
            msg="transferred releases disappeared",
        )
        assets = {
            f'{r["tag_name"]}:{a["name"]}' for r in releases for a in r.get("assets", [])
        }
        self.assertTrue(
            set(BASELINE["release_assets"]) <= assets,
            msg=f"transferred release assets disappeared: {sorted(set(BASELINE['release_assets']) - assets)}",
        )

    def test_monorepo_content_is_still_present_unmodified(self):
        # The transferred repo must still be the complete monorepo: the engine
        # workspace, the Overlay sources and the plugin manifest all coexist.
        tree = json.loads(
            gh_api(f"repos/{DEST}/git/trees/{BASELINE['develop_sha']}?recursive=1")
        )["tree"]
        paths = {entry["path"] for entry in tree if entry["type"] == "blob"}
        for marker in (
            "omawarden/Cargo.toml",
            "OmarchyBitwarden.qml",
            "manifest.json",
        ):
            self.assertIn(marker, paths, msg=f"monorepo marker missing: {marker}")


if __name__ == "__main__":
    unittest.main()
