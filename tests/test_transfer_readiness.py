import json
import subprocess
import unittest

from gh_support import SOURCE, gh, gh_api

EXPECTED_HEAD = "a1af37cbbaacc3f03def673fe9071c51f6bbf282"


class TransferReadinessGate(unittest.TestCase):
    def test_no_open_engine_dependency_pull_requests(self):
        pulls = json.loads(gh_api(f"repos/{SOURCE}/pulls?state=open&per_page=100"))
        stale = [
            pull["number"]
            for pull in pulls
            if pull["head"]["ref"].startswith("dependabot/cargo/omawarden/")
        ]
        self.assertEqual(stale, [], msg=f"open engine dependency PRs: {stale}")

    def test_resolved_requests_are_closed(self):
        for number in (306, 393):
            state = gh_api(f"repos/{SOURCE}/issues/{number}", "--jq", ".state")
            self.assertEqual(state.lower(), "closed", msg=f"issue #{number} is still {state}")

    def test_transfer_targets_are_in_the_expected_state(self):
        # The engine placeholder must stay deleted until the extraction phase.
        # The plugin placeholder path is now legitimately occupied by the
        # transferred monorepo, so assert it is non-empty rather than absent.
        engine = subprocess.run(
            ["gh", "repo", "view", "omawarden/omawarden", "--json", "name"],
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(engine.returncode, 0, msg="omawarden/omawarden placeholder still exists")
        plugin_is_empty = json.loads(
            gh("repo", "view", "omawarden/omarchy-bitwarden-plugin", "--json", "isEmpty")
        )["isEmpty"]
        self.assertFalse(plugin_is_empty, msg="transferred plugin repo is unexpectedly empty")

    def test_source_repository_content_is_still_untouched(self):
        head = gh_api(f"repos/{SOURCE}/commits/develop", "--jq", ".sha")
        self.assertEqual(head, EXPECTED_HEAD)
        tags = json.loads(gh_api(f"repos/{SOURCE}/tags?per_page=100"))
        names = {tag["name"] for tag in tags}
        self.assertIn("omawarden-0.12.2", names)
        self.assertIn("omarchy-bitwarden-0.15.0", names)


if __name__ == "__main__":
    unittest.main()
