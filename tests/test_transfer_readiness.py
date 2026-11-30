import json
import subprocess
import unittest

SOURCE = "icyleaf/omarchy-bitwarden"
EXPECTED_HEAD = "a1af37cbbaacc3f03def673fe9071c51f6bbf282"


def gh(*args):
    return subprocess.check_output(["gh", *args], text=True).strip()


class TransferReadinessGate(unittest.TestCase):
    def test_no_open_engine_dependency_pull_requests(self):
        pulls = json.loads(
            gh("api", f"repos/{SOURCE}/pulls?state=open&per_page=100")
        )
        stale = [
            pull["number"]
            for pull in pulls
            if pull["head"]["ref"].startswith("dependabot/cargo/omawarden/")
        ]
        self.assertEqual(stale, [], msg=f"open engine dependency PRs: {stale}")

    def test_resolved_requests_are_closed(self):
        for number in (306, 393):
            state = gh("api", f"repos/{SOURCE}/issues/{number}", "--jq", ".state")
            self.assertEqual(state.lower(), "closed", msg=f"issue #{number} is still {state}")

    def test_empty_org_placeholders_are_deleted(self):
        for repo in ("omawarden/omawarden", "omawarden/omarchy-bitwarden-plugin"):
            result = subprocess.run(
                ["gh", "repo", "view", repo, "--json", "name"],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0, msg=f"{repo} still exists")

    def test_source_repository_content_is_still_untouched(self):
        head = gh("api", f"repos/{SOURCE}/commits/develop", "--jq", ".sha")
        self.assertEqual(head, EXPECTED_HEAD)
        tags = json.loads(gh("api", f"repos/{SOURCE}/tags?per_page=100"))
        names = {tag["name"] for tag in tags}
        self.assertIn("omawarden-0.12.2", names)
        self.assertIn("omarchy-bitwarden-0.15.0", names)


if __name__ == "__main__":
    unittest.main()
