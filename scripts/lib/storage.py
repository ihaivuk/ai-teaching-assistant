"""Where the files are: settings of data/config/storage.md, the iCloud root folder, files that are only in iCloud."""
import glob
import os
import sys
from pathlib import Path

import lessons as L
from lib import markdown as MD

STORAGE = L.DATA / "config/storage.md"


def storage():
    """Storage front matter and artifacts: name -> title, file, place, print rule ('' - not printed)."""
    text = STORAGE.read_text(encoding="utf-8")
    _, rows = MD.table(text)
    return L.frontmatter(text), {r[0]: {"title": r[1], "file": r[2], "place": r[3], "print": r[4] if len(r) > 4 else ""} for r in rows}

REPO_PREFIX = "@repo/"   # root candidate inside the code repository (examples), not under the home folder


def candidate_path(pattern):
    """A root candidate as a path: relative to the repository with REPO_PREFIX, else to the home folder."""
    if pattern.startswith(REPO_PREFIX):
        return L.REPO / pattern[len(REPO_PREFIX):]
    return Path.home() / pattern


def find_root(fm=None):
    """Root folder holding the materials, or None."""
    fm = fm or storage()[0]
    if os.environ.get("ATA_LIB"):
        return Path(os.environ["ATA_LIB"])
    for pattern in fm["root_candidates"]:
        for hit in sorted(glob.glob(str(candidate_path(pattern)))):
            if (Path(hit) / fm["root_marker"]).is_dir():
                return Path(hit)
    return None


def root_or_exit(fm=None):
    """Root folder holding the materials; the script stops when there is none."""
    root = find_root(fm)
    if root is None:
        sys.exit("Root folder not found: see root_candidates in data/config/storage.md (python3 scripts/check_env.py)")
    return root


DATALESS = 0x40000000   # SF_DATALESS (macOS): the file's data is only in iCloud, reading it downloads it


def is_placeholder(p):
    """Only in iCloud, not on this Mac: an old-style '.<name>.icloud' stub or a dataless file (macOS 14+)."""
    return bool(placeholder(p.name)) or is_dataless(p)


def is_dataless(p):
    try:
        return bool(getattr(os.stat(p, follow_symlinks=False), "st_flags", 0) & DATALESS)
    except OSError:
        return False


def placeholder(name):
    """Real name of an iCloud placeholder '.<name>.icloud', else None."""
    return name[1:-len(".icloud")] if name.startswith(".") and name.endswith(".icloud") else None
