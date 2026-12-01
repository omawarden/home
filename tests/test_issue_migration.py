import json
import unittest

from gh_support import DEST, ENGINE, all_pages, gh_api

PLUGIN = DEST
TRIAGE_LABELS = {"needs-triage", "needs-info", "ready-for-agent", "ready-for-human", "wontfix"}

ENGINE_ISSUE_TITLES = {
    "docs: Phase 6 and hidden-password redaction left stale README/ADR statements on develop",
    "enhancement(vault): allow metadata-only edits for \"Can edit, except passwords\" org ciphers",
    "question(security): should hidePasswords also withhold Card CVV and SSH private keys?",
    "Spec: Bitwarden-Compatible Vault Export and Import (#426)",
    "fix(keyring): Keychain items that survive a re-signed binary",
    "Invalidate queued offline clipboard copies on vault lock",
    "Report pending clipboard and preview cleanup after vault lock",
    "Feature request: optional PIN-based quick unlock",
    "Feature request: lightweight local icon cache (fetch once, read from disk)",
    "Spec: Engine-managed offline icon caching and mTLS delivery",
    "mTLS gateways: website icons never load",
    "Spec: VaultBroker subsystem and MCP agent for zero-plaintext secret execution",
}

PLUGIN_ISSUE_TITLES = {
    "feat: browser shortcut to open Overlay with website context",
    "feat: URL detection and matching",
}


def issues(repo):
    # The migration gate proves the moved set survived, not that it stayed
    # open. Closing a migrated issue after the transfer is normal maintenance,
    # so search every state.
    return [
        i
        for i in all_pages(f"repos/{repo}/issues?state=all&per_page=100")
        if "pull_request" not in i
    ]


class IssueMigrationGate(unittest.TestCase):
    def test_triage_labels_exist_in_both_project_repositories(self):
        for repo in (ENGINE, PLUGIN):
            names = {label["name"] for label in all_pages(f"repos/{repo}/labels?per_page=100")}
            with self.subTest(repo=repo):
                self.assertTrue(TRIAGE_LABELS <= names, msg=f"missing labels: {TRIAGE_LABELS - names}")

    # The gates assert that the migrated set survived, not that it is the whole
    # open set: the repositories are live, so new issues filed after the move
    # must not read as a migration failure.
    def test_engine_scoped_issues_moved_to_the_engine_repository(self):
        titles = {i["title"] for i in issues(ENGINE)}
        self.assertTrue(
            ENGINE_ISSUE_TITLES <= titles,
            msg=f"missing engine issues: {sorted(ENGINE_ISSUE_TITLES - titles)}",
        )

    def test_overlay_scoped_issues_stay_in_the_plugin_repository(self):
        titles = {i["title"] for i in issues(PLUGIN)}
        self.assertTrue(
            PLUGIN_ISSUE_TITLES <= titles,
            msg=f"missing plugin issues: {sorted(PLUGIN_ISSUE_TITLES - titles)}",
        )

    def test_transferred_issues_keep_labels_and_comments(self):
        by_title = {i["title"]: i for i in issues(ENGINE)}
        keyring = by_title["fix(keyring): Keychain items that survive a re-signed binary"]
        self.assertIn("bug", {l["name"] for l in keyring["labels"]})
        icons = by_title["Spec: Engine-managed offline icon caching and mTLS delivery"]
        self.assertGreaterEqual(icons["comments"], 7, msg="transferred comments were lost")
        self.assertIn("on-hold", {l["name"] for l in icons["labels"]})
        triaged = by_title["docs: Phase 6 and hidden-password redaction left stale README/ADR statements on develop"]
        self.assertIn("needs-triage", {l["name"] for l in triaged["labels"]})

    def test_motivating_request_and_rfc_stay_closed_in_the_plugin_repository(self):
        for number, needle in ((306, "REQUEST: separate the omarchy-shell project"), (393, "RFC / Announcement")):
            issue = json.loads(gh_api(f"repos/{PLUGIN}/issues/{number}"))
            with self.subTest(issue=number):
                self.assertEqual(issue["state"], "closed")
                self.assertIn(needle, issue["title"])

    def test_no_milestones_were_in_use(self):
        for repo in (ENGINE, PLUGIN):
            with self.subTest(repo=repo):
                self.assertEqual(all_pages(f"repos/{repo}/milestones?per_page=100"), [])


if __name__ == "__main__":
    unittest.main()
