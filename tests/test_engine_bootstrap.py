import json
import unittest

from gh_support import (
    DEST,
    ENGINE,
    PRE_TRANSFER_DEVELOP_SHA,
    all_pages,
    gh_api,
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

    def test_no_workflows_and_no_tags(self):
        # Bootstrap invariant: no publish automation or old release tags were
        # carried into the fresh engine repository. Later phases add workflows
        # deliberately in a workflow-only commit.
        for branch in ("main", "develop"):
            tree = json.loads(gh_api(f"repos/{ENGINE}/git/trees/{branch}?recursive=1"))
            paths = {entry["path"] for entry in tree["tree"] if entry["type"] == "blob"}
            workflows = [p for p in paths if p.startswith(".github/workflows/")]
            self.assertEqual(workflows, [], msg=f"{branch}: workflows present: {workflows}")
        tags = all_pages(f"repos/{ENGINE}/tags?per_page=100")
        self.assertEqual(tags, [], msg=f"tags present: {[t['name'] for t in tags]}")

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
        runs = json.loads(gh_api(f"repos/{ENGINE}/actions/runs?per_page=100"))
        self.assertEqual(runs.get("total_count", 0), 0, msg="unexpected Actions runs on engine repo")
        releases = all_pages(f"repos/{ENGINE}/releases?per_page=100")
        self.assertEqual(releases, [], msg="unexpected releases on engine repo")

    def test_plugin_repository_still_untouched(self):
        plugin_head = gh_api(f"repos/{DEST}/commits/develop", "--jq", ".sha")
        self.assertEqual(plugin_head, PRE_TRANSFER_DEVELOP_SHA, msg="plugin repository was modified")


if __name__ == "__main__":
    unittest.main()
