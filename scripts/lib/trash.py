"""Moving files to the macOS Trash: nothing of the teacher's is deleted by a script."""
import shutil
import sys
from pathlib import Path

TRASH = Path.home() / ".Trash"


def to_trash(path, label, trash=None):
    """Move a file or folder to the Trash under a unique name."""
    trash = trash or TRASH
    if not trash.is_dir():
        sys.exit(f"Trash folder {trash} not found: nothing moved")
    dest = trash / label
    n = 1
    while dest.exists():
        n += 1
        dest = trash / f"{label}_{n}"
    shutil.move(str(path), str(dest))
    return dest
