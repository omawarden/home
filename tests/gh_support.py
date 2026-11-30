import json
import subprocess

SOURCE = "icyleaf/omarchy-bitwarden"
DEST = "omawarden/omarchy-bitwarden-plugin"
ENGINE = "omawarden/omawarden"
PRE_TRANSFER_DEVELOP_SHA = "a1af37cbbaacc3f03def673fe9071c51f6bbf282"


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
