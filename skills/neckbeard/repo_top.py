"""The one place that walks up looking for a repository's top (badge-root-needs-real-git): inventory_core, tools/badge and tools/vet
call it. A folder is a top when its .git is a folder holding a file named HEAD, or a file that starts with "gitdir:"; the path after
that is not followed, and no git process is started. Anything else named .git is passed over."""
import os


def _is_top(folder):
    marker = os.path.join(folder, ".git")
    if os.path.isfile(os.path.join(marker, "HEAD")):
        return True
    if not os.path.isfile(marker):   # a pipe or a device is never opened
        return False
    try:
        with open(marker, "rb") as f:
            return f.read(7) == b"gitdir:"
    except OSError:
        return False


def repo_top(start):
    """The nearest top at or above START, else None."""
    d = os.path.abspath(start)
    while not _is_top(d):
        if os.path.dirname(d) == d:
            return None
        d = os.path.dirname(d)
    return d
