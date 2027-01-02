"""The one place that walks up looking for a repository's top (badge-root-needs-real-git): inventory_core, tools/badge and tools/vet
call it. A folder is a top when its .git is a folder holding a file named HEAD, or a file that starts with "gitdir:"; the path after
that is not followed, and no git process is started. Anything else named .git is passed over."""
import os
import stat

# as inventory_core's open_regular (which imports this file): the open never blocks and never takes a terminal over
_FLAGS = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOCTTY", 0)


def _is_top(folder):
    marker = os.path.join(folder, ".git")
    if os.path.isfile(os.path.join(marker, "HEAD")):
        return True
    if not os.path.isfile(marker):   # a pipe or a device is never opened
        return False
    try:
        fd = os.open(marker, _FLAGS)
        try:   # checked again once open, for a path swapped between the check and the open
            return stat.S_ISREG(os.fstat(fd).st_mode) and os.read(fd, 7) == b"gitdir:"
        finally:
            os.close(fd)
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
