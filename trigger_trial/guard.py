"""Locks the process that talks to the model out of sealed/. Once installed it cannot be removed.

shortcut: same Windows user, so this stops our own code, not a hostile native library. Move the oracle to
another account or host if untrusted code ever runs in this process.
"""
import os
import sys
from pathlib import Path

SEALED = os.path.realpath(Path(__file__).parents[1] / "sealed")
_PATH_EVENTS = {"open", "os.listdir", "os.scandir", "os.rename", "os.link", "os.symlink", "os.chdir",
                "shutil.copyfile", "shutil.copytree", "shutil.move"}
_PROCESS_EVENTS = {"os.system", "os.exec", "os.spawn", "os.posix_spawn", "os.startfile"}
_active = False


def _identity(path):
    try:
        s = os.stat(path)
    except (OSError, ValueError):
        return None
    return s.st_dev, s.st_ino


def _is_sealed(path):
    if not isinstance(path, (str, bytes, os.PathLike)):
        return False
    real, root = Path(os.path.realpath(os.fsdecode(path))), _identity(SEALED)
    # The folder itself is compared, not its spelling: Windows accepts several for one place, such as \\?\C:\...
    return root is not None and root in map(_identity, (real, *real.parents))


def _hook(event, args):
    if event in _PATH_EVENTS and any(_is_sealed(a) for a in args[:2]):
        raise PermissionError("sealed reference is not readable from this process")
    if event in _PROCESS_EVENTS or event == "subprocess.Popen" and not (
            args[0] in (None, sys.executable) and _is_oracle_command(args[1])):
        raise PermissionError("this process may only start the sealed oracle")


def _is_oracle_command(command):
    from subprocess import list2cmdline
    from .pipeline import oracle_command
    text = command if isinstance(command, str) else list2cmdline(command)
    return text.startswith(list2cmdline(oracle_command()) + " ")


def install():
    global _active
    if not _active:
        from . import pipeline  # noqa: F401  (loaded before the lock, since the hook uses it)
        sys.addaudithook(_hook)
        _active = True


def require():
    if not _active:
        raise RuntimeError("guard.install() must run before any agent is called")
