import json
import unittest
from pathlib import Path

from gh_support import (
    DEST,
    ENGINE,
    MIGRATION_CUTOFF,
    PRE_TRANSFER_DEVELOP_SHA,
    all_pages,
    gh_api,
    published_runs,
)

BASELINE = json.loads(
    (Path(__file__).parent / "fixtures" / "transfer-baseline.json").read_text(encoding="utf-8")
)


class EngineBootstrapGate(unittest.TestCase):
    def test_engine_repository_exists_with_two_branches_and_stable_default(self):
        meta = json.loads(gh_api(f"repos/{ENGINE}"))
        self.assertEqual(meta["default_branch"], "main")
        branches = {b["name"] for b in all_pages(f"repos/{ENGINE}/branches?per_page=100")}
        self.assertTrue({"main", "develop"} <= branches, msg=f"missing branches: {branches}")

    def test_both_branches_have_root_workspace_and_no_overlay_assets(self):
        for branch in ("main", "develop"):
            tree = json.loads(gh_api(f"repos/{ENGINE}/git/trees/{branch}?recursive=1"))
            paths = {entry["path"] for entry in tree["tree"] if entry["type"] == "blob"}
            for marker in ("Cargo.toml", "Cargo.lock"):
                self.assertIn(marker, paths, msg=f"{branch}: workspace marker missing: {marker}")
            for forbidden in ("manifest.json", "OmarchyBitwarden.qml", "components/", "preview.png"):
                self.assertFalse(
                    any(path == forbidden or path.startswith(forbidden) for path in paths),
                    msg=f"{branch}: Overlay asset present in engine repo: {forbidden}",
                )

    def test_no_old_tags_and_workflows_landed_in_an_isolated_commit(self):
        # Historical engine tags were backfilled after bootstrap with rewritten
        # targets; plugin tags stay in the plugin repository. Workflows were
        # added in a dedicated commit so no path-filtered publish workflow
        # could fire on the bootstrap itself.
        tags = {t["name"] for t in all_pages(f"repos/{ENGINE}/tags?per_page=100")}
        # The 24 backfilled tags must all be present; later releases add to the
        # set, so this is a floor rather than an equality.
        backfilled = {t for t in BASELINE["tag_names"] if t.startswith("omawarden-")}
        self.assertEqual(len(backfilled), 24)
        self.assertTrue(backfilled <= tags, msg=f"backfilled tags missing: {sorted(backfilled - tags)}")
        self.assertTrue(all(t.startswith("omawarden-") for t in tags), msg=f"foreign tags: {tags}")
        self.assertFalse(any(t.startswith("omarchy-bitwarden-") for t in tags), msg="plugin tags leaked into engine repo")
        add_sha = gh_api(
            f"repos/{ENGINE}/commits?sha=develop&path=.github/workflows/ci.yml&per_page=100",
            "--jq", ".[-1].sha",
        )
        files = json.loads(gh_api(f"repos/{ENGINE}/commits/{add_sha}", "--jq", "[.files[].filename]"))
        self.assertTrue(files, msg="workflow add commit not found")
        outside = [f for f in files if not f.startswith(".github/workflows/")]
        self.assertEqual(outside, [], msg=f"workflow commit touched non-workflow files: {outside}")

    def test_history_is_carried_with_rewritten_hashes(self):
        # The extraction keeps every commit that touched the engine subtree.
        # Source develop has 217 commits touching omawarden/; the engine's two
        # branches carry at least that many rewritten commits in total, and
        # their heads differ from the pre-transfer SHA.
        for branch in ("main", "develop"):
            head = gh_api(f"repos/{ENGINE}/commits/{branch}", "--jq", ".sha")
            self.assertNotEqual(head, PRE_TRANSFER_DEVELOP_SHA, msg=f"{branch} HEAD was not rewritten")
            commits = all_pages(f"repos/{ENGINE}/commits?sha={branch}&per_page=100")
            self.assertGreater(len(commits), 20, msg=f"{branch} history looks truncated")
        dev_count = len(all_pages(f"repos/{ENGINE}/commits?sha=develop&per_page=100"))
        main_count = len(all_pages(f"repos/{ENGINE}/commits?sha=main&per_page=100"))
        self.assertGreaterEqual(
            dev_count + main_count, 217,
            msg=f"engine history too small: develop={dev_count}, main={main_count}",
        )

    def test_no_publish_runs_or_releases(self):
        # Ordinary CI and release-PR runs are expected after workflows land;
        # bootstrap must not fire any publishing workflow.
        fired = published_runs(ENGINE, before=MIGRATION_CUTOFF)
        self.assertEqual(fired, [], msg=f"publish workflows fired during bootstrap: {fired}")

    def test_plugin_repository_stayed_untouched_until_authorization(self):
        # The hard stop was released for #7, so develop legitimately advanced.
        # The transfer commit must still be the merge base of that advance.
        compare = json.loads(
            gh_api(f"repos/{DEST}/compare/{PRE_TRANSFER_DEVELOP_SHA}...develop")
        )
        self.assertIn(compare["status"], ("ahead", "identical"))
        self.assertEqual(compare["merge_base_commit"]["sha"], PRE_TRANSFER_DEVELOP_SHA)


if __name__ == "__main__":
    unittest.main()
