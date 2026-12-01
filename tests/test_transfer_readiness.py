import json
import unittest

from gh_support import SOURCE, PRE_TRANSFER_DEVELOP_SHA, gh, gh_api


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
        # Both placeholder paths are now legitimately occupied by the
        # transferred plugin and the bootstrapped engine; assert both are
        # non-empty rather than absent.
        for repo in ("omawarden/omawarden", "omawarden/omarchy-bitwarden-plugin"):
            is_empty = json.loads(gh("repo", "view", repo, "--json", "isEmpty"))["isEmpty"]
            self.assertFalse(is_empty, msg=f"{repo} is unexpectedly empty")

    def test_source_repository_history_and_tags_are_preserved(self):
        # The hard stop has been released, so develop advanced past the
        # transfer commit; the transferred history and tags must survive.
        compare = json.loads(
            gh_api(f"repos/{SOURCE}/compare/{PRE_TRANSFER_DEVELOP_SHA}...develop")
        )
        self.assertIn(compare["status"], ("ahead", "identical"))
        self.assertEqual(compare["merge_base_commit"]["sha"], PRE_TRANSFER_DEVELOP_SHA)
        tags = json.loads(gh_api(f"repos/{SOURCE}/tags?per_page=100"))
        names = {tag["name"] for tag in tags}
        self.assertIn("omawarden-0.12.2", names)
        self.assertIn("omarchy-bitwarden-0.15.0", names)


if __name__ == "__main__":
    unittest.main()
