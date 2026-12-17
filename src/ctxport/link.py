"""Add or remove ctxport's managed import blocks in a CLAUDE.md file.

A block is two marker comments around one `@import` line. Everything outside
the markers is left exactly as it was.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

BEGIN = "<!-- ctxport:begin {key} (managed by ctxport; edits inside are overwritten) -->"
END = "<!-- ctxport:end {key} -->"


class LinkRefused(Exception):
    """Writing the block would be unsafe without an explicit --force."""


@dataclass(frozen=True)
class LinkResult:
    target: Path
    changed: bool
    warnings: list[str]


def import_line(path: Path) -> str:
    """An `@` import Claude Code understands: `~` for home, spaces escaped."""
    resolved = path.expanduser().resolve()
    try:
        text = "~/" + resolved.relative_to(Path.home().resolve()).as_posix()
    except ValueError:
        text = resolved.as_posix()
    return "@" + text.replace(" ", "\\ ")


def _block_pattern(key: str) -> re.Pattern[str]:
    begin = re.escape(BEGIN.format(key=key))
    end = re.escape(END.format(key=key))
    return re.compile(rf"{begin}\n.*?{end}\n?", re.S)


def _git(folder: Path, *args: str) -> int | None:
    """Exit code of a read-only git query, or None when git is unavailable."""
    git = shutil.which("git")
    if git is None:
        return None
    # A repository's own .git/config can make git run commands (core.fsmonitor),
    # so a repo unpacked from an untrusted archive could run code here. Turn it off.
    hardened = ["-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null"]
    result = subprocess.run(  # noqa: S603 - fixed argv, no shell, read-only queries
        [git, *hardened, "-C", str(folder), *args], capture_output=True, check=False
    )
    return result.returncode


def in_repo(path: Path) -> bool:
    return _git(path.parent, "rev-parse", "--is-inside-work-tree") == 0


def is_tracked(path: Path) -> bool:
    return _git(path.parent, "ls-files", "--error-unmatch", path.name) == 0


def is_ignored(path: Path) -> bool:
    return _git(path.parent, "check-ignore", "-q", path.name) == 0


def add_block(target: Path, key: str, context_file: Path, *, force: bool = False) -> LinkResult:
    warnings: list[str] = []
    if target.exists() and is_tracked(target) and not force:
        raise LinkRefused(
            f"{target} is tracked by git. The import points at a file on your machine only, "
            "so it would break for anyone else and reveal a local path. Use CLAUDE.local.md, "
            "or pass --force."
        )
    if target.name == "CLAUDE.local.md" and in_repo(target) and not is_ignored(target):
        warnings.append(f"{target.name} is not in .gitignore. Add it so it stays personal.")

    block = f"{BEGIN.format(key=key)}\n{import_line(context_file)}\n{END.format(key=key)}\n"
    old = target.read_text(encoding="utf-8") if target.exists() else ""
    pattern = _block_pattern(key)
    if pattern.search(old):
        new = pattern.sub(lambda _: block, old, count=1)
    else:
        separator = (
            "" if not old or old.endswith("\n\n") else ("\n" if old.endswith("\n") else "\n\n")
        )
        new = old + separator + block
    if new == old:
        return LinkResult(target, False, warnings)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(new, encoding="utf-8")
    return LinkResult(target, True, warnings)


def remove_block(target: Path, key: str) -> bool:
    if not target.exists():
        return False
    old = target.read_text(encoding="utf-8")
    new = _block_pattern(key).sub("", old, count=1)
    if new == old:
        return False
    new = re.sub(r"\n{3,}", "\n\n", new).strip("\n")
    target.write_text(new + "\n" if new else "", encoding="utf-8")
    return True


def linked_keys(target: Path) -> list[str]:
    if not target.exists():
        return []
    return re.findall(r"<!-- ctxport:begin (\S+) ", target.read_text(encoding="utf-8"))
