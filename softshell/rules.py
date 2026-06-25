"""The rules engine.

Each rule inspects a parsed command (argv) and either returns a ``Match``
describing why the command is dangerous, or ``None``. Rules are intentionally
conservative: they should only fire on genuinely destructive operations so the
tool stays out of the way for everyday commands.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, List, Optional, Set, Tuple


class Risk(Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

    @property
    def rank(self) -> int:
        return {"low": 0, "medium": 1, "high": 2, "critical": 3}[self.value]


@dataclass
class Match:
    """A reason a command was flagged."""

    rule: str
    risk: Risk
    reason: str
    # Existing paths this command would destroy that we can safely back up first.
    protect: List[str] = field(default_factory=list)


# Shallow paths that should never be the target of a recursive/forced operation.
DANGEROUS_ROOTS = {
    "/", "/*", "*", "~", "~/", ".", "..",
    "/home", "/root", "/usr", "/etc", "/var", "/bin", "/sbin",
    "/lib", "/lib64", "/boot", "/opt", "/srv", "/sys", "/proc", "/dev",
}


def _basename(cmd: str) -> str:
    return os.path.basename(cmd)


def _split_args(args: List[str]) -> Tuple[Set[str], Set[str], List[str]]:
    """Split argv tail into (short flags, long flags, operands).

    Combined short flags like ``-rf`` are expanded to ``{"r", "f"}``. A bare
    ``--`` ends option parsing; everything after it is an operand.
    """
    short: Set[str] = set()
    longs: Set[str] = set()
    operands: List[str] = []
    end_of_opts = False
    for tok in args:
        if end_of_opts:
            operands.append(tok)
        elif tok == "--":
            end_of_opts = True
        elif tok.startswith("--"):
            longs.add(tok[2:].split("=", 1)[0])
        elif tok.startswith("-") and len(tok) > 1:
            short.update(tok[1:])
        else:
            operands.append(tok)
    return short, longs, operands


def _hits_root(targets: List[str]) -> bool:
    for t in targets:
        normalized = t.rstrip("/") or "/"
        if t in DANGEROUS_ROOTS or normalized in DANGEROUS_ROOTS:
            return True
        # Absolute path no deeper than one level, e.g. "/etc", "/usr/".
        if t.startswith("/") and normalized.count("/") <= 1:
            return True
    return False


def _existing(paths: List[str]) -> List[str]:
    return [p for p in paths if os.path.lexists(p)]


# --- individual rules --------------------------------------------------------


def _rm(argv: List[str]) -> Optional[Match]:
    if _basename(argv[0]) != "rm":
        return None
    short, longs, operands = _split_args(argv[1:])
    recursive = bool({"r", "R"} & short) or "recursive" in longs
    force = "f" in short or "force" in longs
    if not (recursive or force):
        return None
    if _hits_root(operands):
        return Match("rm-root", Risk.CRITICAL,
                     "Recursive delete targeting a root or system path", [])
    reason = "Recursive, forced delete" if (recursive and force) else (
        "Recursive delete" if recursive else "Forced delete")
    # Only back up when recursive; a plain `rm -f file` is cheap to redo.
    protect = _existing(operands) if recursive else []
    return Match("rm-destructive", Risk.HIGH, reason, protect)


def _is_git(argv: List[str], sub: str) -> bool:
    return _basename(argv[0]) == "git" and argv[1:2] == [sub]


def _git_reset_hard(argv: List[str]) -> Optional[Match]:
    if _is_git(argv, "reset") and "--hard" in argv[2:]:
        return Match("git-reset-hard", Risk.HIGH,
                     "Discards all uncommitted changes irreversibly", [])
    return None


def _git_clean(argv: List[str]) -> Optional[Match]:
    if not _is_git(argv, "clean"):
        return None
    short, longs, _ = _split_args(argv[2:])
    if "f" in short or "force" in longs:
        return Match("git-clean", Risk.HIGH,
                     "Permanently deletes untracked files", [])
    return None


def _git_checkout_discard(argv: List[str]) -> Optional[Match]:
    if not _is_git(argv, "checkout"):
        return None
    _, _, operands = _split_args(argv[2:])
    if "." in operands:
        return Match("git-checkout-dot", Risk.MEDIUM,
                     "Discards local changes to tracked files", [])
    return None


def _dd(argv: List[str]) -> Optional[Match]:
    if _basename(argv[0]) == "dd" and any(a.startswith("of=") for a in argv[1:]):
        return Match("dd-write", Risk.CRITICAL,
                     "Writes raw data to a device/file; can destroy a disk", [])
    return None


def _mkfs(argv: List[str]) -> Optional[Match]:
    if _basename(argv[0]).startswith("mkfs"):
        return Match("mkfs", Risk.CRITICAL,
                     "Formats a filesystem, erasing the target device", [])
    return None


def _recursive_perm(argv: List[str]) -> Optional[Match]:
    name = _basename(argv[0])
    if name not in {"chmod", "chown", "chgrp"}:
        return None
    short, longs, operands = _split_args(argv[1:])
    if "R" not in short and "recursive" not in longs:
        return None
    risk = Risk.CRITICAL if _hits_root(operands) else Risk.MEDIUM
    return Match(f"{name}-recursive", risk,
                 "Recursively changes ownership/permissions", [])


def _mv_overwrite(argv: List[str]) -> Optional[Match]:
    if _basename(argv[0]) != "mv":
        return None
    _, _, operands = _split_args(argv[1:])
    if len(operands) < 2:
        return None
    dest = operands[-1]
    if os.path.isdir(dest):
        return None
    if os.path.lexists(dest):
        return Match("mv-overwrite", Risk.MEDIUM,
                     "Overwrites an existing file", [dest])
    return None


RULES: List[Callable[[List[str]], Optional[Match]]] = [
    _rm,
    _git_reset_hard,
    _git_clean,
    _git_checkout_discard,
    _dd,
    _mkfs,
    _recursive_perm,
    _mv_overwrite,
]


def evaluate(argv: List[str]) -> List[Match]:
    """Return every rule match for ``argv`` (empty argv yields no matches)."""
    if not argv:
        return []
    return [m for m in (rule(argv) for rule in RULES) if m is not None]
