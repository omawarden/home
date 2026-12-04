import base64
import json
import subprocess

SOURCE = "icyleaf/omarchy-bitwarden"
DEST = "omawarden/omarchy-bitwarden-plugin"
ENGINE = "omawarden/omawarden"
APP = "omawarden/omawarden-app"
PRE_TRANSFER_DEVELOP_SHA = "a1af37cbbaacc3f03def673fe9071c51f6bbf282"
PUBLISH_WORKFLOW_NAMES = (
    "Release Omawarden CLI (Dev)",
    "Release Omawarden CLI (AUR Git)",
    "Release Omawarden CLI",
)
# End of the migration window. The tag/release backfill finished on 2026-11-30
# and the first legitimate release automation in the engine repository ran on
# 2026-12-01T01:55Z, so this instant separates the two. Gates that assert "no
# publish fired during the migration" are scoped to it, which keeps the first
# real release from reading as a migration failure.
MIGRATION_CUTOFF = "2026-12-01T00:00:00Z"
# Releases whose tag carries no version are rolling development snapshots: the
# dev workflow force-updates them on every engine change, so their notes and
# assets are expected to change after the migration.
ROLLING_RELEASE_TAGS = {"omawarden-dev"}
# Auto Tag on Release legitimately runs on every stable-branch push after the
# workflows land; the guard prevents a tag, and the tag-count gates verify that.


def gh(*args):
    return subprocess.check_output(["gh", *args], text=True).strip()


def gh_api(*args):
    return gh("api", *args)


def all_pages(path):
    """Return a flat list across all pages, tolerant of gh's --slurp shape."""
    pages = json.loads(gh_api("--paginate", "--slurp", path))
    if pages and isinstance(pages[0], list):
        return [item for page in pages for item in page]
    return pages


def file_at(repo, path, ref="develop"):
    """Decode a UTF-8 file from a repository ref via the GitHub contents API."""
    encoded = gh_api(f"repos/{repo}/contents/{path}?ref={ref}", "--jq", ".content")
    return base64.b64decode(encoded).decode("utf-8")


def workflow_runs(repo):
    """Return the workflow runs for a repository."""
    return json.loads(gh_api(f"repos/{repo}/actions/runs?per_page=100")).get("workflow_runs", [])


def published_runs(repo, before=None):
    """Return only the publishing workflow runs, which bootstrap must avoid.

    `before` restricts the result to runs created before an ISO timestamp, so a
    gate can assert "no publish fired during the migration" without failing on
    the first legitimate release afterwards.
    """
    return [
        r["name"]
        for r in workflow_runs(repo)
        if r["name"] in PUBLISH_WORKFLOW_NAMES
        and (before is None or r["created_at"] < before)
    ]
