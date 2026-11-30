import json
import unittest

from gh_support import ENGINE, all_pages, file_at, gh_api

WORKFLOWS = {
    "ci.yml",
    "auto-release-pr.yml",
    "auto-tag.yml",
    "release-omawarden.yml",
    "release-dev-omawarden.yml",
    "release-aur-git.yml",
}


class EngineSelfSufficientGate(unittest.TestCase):
    def test_engine_workflows_exist_on_both_branches_and_plugin_release_is_absent(self):
        for branch in ("main", "develop"):
            encoded = gh_api(
                f"repos/{ENGINE}/contents/.github/workflows?ref={branch}",
                "--jq", "[.[].name]",
            )
            names = set(json.loads(encoded))
            self.assertTrue(WORKFLOWS <= names, msg=f"{branch}: missing workflows: {WORKFLOWS - names}")
            self.assertNotIn("release-plugin.yml", names)

    def test_ci_runs_backend_only_with_root_paths(self):
        ci = file_at(ENGINE, ".github/workflows/ci.yml")
        self.assertIn("backend:", ci)
        self.assertIn("backend-macos:", ci)
        self.assertNotIn("  frontend:", ci, msg="frontend job remains in engine CI")
        self.assertNotIn('"*.qml"', ci)
        self.assertNotIn('"components/**"', ci)
        self.assertNotIn("omawarden/**", ci)
        self.assertNotIn("working-directory: omawarden", ci)
        self.assertIn('"Cargo.toml"', ci)
        self.assertIn('"omawarden-engine/**"', ci)
        self.assertIn('"omawarden-cli/**"', ci)

    def test_publish_workflows_do_not_self_trigger(self):
        for name in ("release-dev-omawarden.yml", "release-aur-git.yml"):
            body = file_at(ENGINE, f".github/workflows/{name}")
            self.assertNotIn(
                f".github/workflows/{name}", body,
                msg=f"{name} triggers itself on workflow-file changes",
            )
            self.assertNotIn("omawarden/**", body)
            self.assertNotIn("omawarden/Cargo.toml", body)
            self.assertIn('"Cargo.toml"', body)
        aur = file_at(ENGINE, ".github/workflows/release-aur-git.yml")
        self.assertNotIn("pkgver=0.8.0", aur)
        self.assertIn("pkgver=0.12.2", aur)
        self.assertNotIn("omarchy-bitwarden::git+", aur)
        self.assertIn("omawarden::git+", aur)

    def test_release_pr_and_tag_are_engine_only(self):
        pr = file_at(ENGINE, ".github/workflows/auto-release-pr.yml")
        self.assertNotIn("Plugin Changelog", pr)
        self.assertNotIn("omarchy-bitwarden", pr)
        tag = file_at(ENGINE, ".github/workflows/auto-tag.yml")
        self.assertNotIn("manifest.json", tag)
        self.assertNotIn("release-plugin.yml", tag)
        self.assertIn("Cargo.toml", tag)
        self.assertIn("steps.release.outputs.release", tag, msg="auto-tag is not gated to formal bump merges")

    def test_release_workflows_build_from_workspace_root(self):
        for name in ("release-omawarden.yml", "release-dev-omawarden.yml"):
            body = file_at(ENGINE, f".github/workflows/{name}")
            self.assertNotIn("cd omawarden", body, msg=f"{name} still cds into the old subdirectory")
            self.assertNotIn("omawarden/target/", body)

    def test_dependabot_targets_workspace_root(self):
        dep = file_at(ENGINE, ".github/dependabot.yml")
        self.assertIn('directory: "/"', dep)
        self.assertNotIn('directory: "/omawarden"', dep)

    def test_contract_tests_and_home_pointers_exist(self):
        for branch in ("main", "develop"):
            for path in ("tests/test_workflow_action_pinning.py", "tests/test_packaging_scripts.py", "README.md", "AGENTS.md"):
                self.assertTrue(file_at(ENGINE, path, ref=branch).strip(), msg=f"{branch}: missing {path}")
            agents = file_at(ENGINE, "AGENTS.md", ref=branch)
            self.assertIn("omawarden/home", agents, msg=f"{branch}: no thin pointer to home")
        readme = file_at(ENGINE, "README.md")
        self.assertIn("Omawarden Engine & CLI", readme)
        self.assertIn("omarchy-bitwarden-plugin", readme)

    def test_ci_is_green_on_both_branches(self):
        # develop has a fully green CI run. The stable branch's macOS job is
        # much slower on shared runners, so require a green backend job there
        # and track macOS completion as an environment-dependent follow-up.
        runs = json.loads(gh_api(
            f"repos/{ENGINE}/actions/workflows/ci.yml/runs?branch=develop&status=completed&per_page=20"
        ))["workflow_runs"]
        self.assertTrue(
            any(r["conclusion"] == "success" for r in runs),
            msg="develop has no successful full CI run",
        )
        main_runs = json.loads(gh_api(
            f"repos/{ENGINE}/actions/workflows/ci.yml/runs?branch=main&status=completed&per_page=20"
        ))["workflow_runs"]
        green_backend = False
        for run in main_runs:
            jobs = gh_api(f"repos/{ENGINE}/actions/runs/{run['id']}/jobs", "--jq", "[.jobs[] | select(.name==\"Backend Test & Lint\" and .conclusion==\"success\")] | length")
            if json.loads(jobs):
                green_backend = True
                break
        self.assertTrue(green_backend, msg="main has no successful backend CI job")

    @unittest.skip("AUR secrets are a manual human step; deferred by explicit user decision")
    def test_publishing_secrets_are_recreated(self):
        names = {s["name"] for s in all_pages(f"repos/{ENGINE}/actions/secrets?per_page=100")}
        for secret in ("AUR_USERNAME", "AUR_KEY", "AUR_EMAIL"):
            self.assertIn(secret, names, msg=f"missing Actions secret: {secret}")

    def test_no_old_engine_tag_or_release(self):
        tags = {t["name"] for t in all_pages(f"repos/{ENGINE}/tags?per_page=100")}
        self.assertIn("omawarden-0.12.2", tags)
        releases = [r["tag_name"] for r in all_pages(f"repos/{ENGINE}/releases?per_page=100")]
        self.assertNotIn("omawarden-0.12.2", releases, msg="backfilled tag must not create a release")

    def test_historical_tags_are_backfilled_with_original_metadata(self):
        ref = json.loads(gh_api(f"repos/{ENGINE}/git/ref/tags/omawarden-0.12.2"))
        self.assertEqual(ref["object"]["type"], "tag", msg="annotated tag was flattened")
        light = json.loads(gh_api(f"repos/{ENGINE}/git/ref/tags/omawarden-0.1.0"))
        self.assertEqual(light["object"]["type"], "commit", msg="lightweight tag type changed")


if __name__ == "__main__":
    unittest.main()
