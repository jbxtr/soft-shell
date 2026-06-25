"""Command-line entry point for soft-shell."""

from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from . import __version__, backup, rules
from .rules import Match, Risk

USAGE = """\
softshell - a soft protective shell around dangerous commands

usage:
  softshell [options] <command> [args...]
  softshell [options] -- <command> [args...]

options:
  -y, --yes        run without asking for confirmation
  -n, --dry-run    show the risk check but never execute
      --no-backup  do not back up files before a destructive command
  -q, --quiet      only print output when a command is flagged
  -h, --help       show this help and exit
  -V, --version    show version and exit

examples:
  softshell rm -rf build/
  softshell git reset --hard
  softshell -n dd if=img of=/dev/sdb
"""

_RISK_LABEL = {
    Risk.LOW: "LOW",
    Risk.MEDIUM: "MEDIUM",
    Risk.HIGH: "HIGH",
    Risk.CRITICAL: "CRITICAL",
}

_RISK_COLOR = {
    Risk.LOW: "36",      # cyan
    Risk.MEDIUM: "33",   # yellow
    Risk.HIGH: "31",     # red
    Risk.CRITICAL: "1;41",  # bold, red background
}


@dataclass
class Options:
    assume_yes: bool = False
    dry_run: bool = False
    no_backup: bool = False
    quiet: bool = False


def _use_color() -> bool:
    return sys.stderr.isatty() and os.environ.get("NO_COLOR") is None


def _color(text: str, code: str) -> str:
    if not _use_color():
        return text
    return f"\033[{code}m{text}\033[0m"


def parse_args(argv: Sequence[str]) -> Tuple[Optional[Options], List[str], Optional[int]]:
    """Split soft-shell options from the wrapped command.

    Returns ``(options, command, exit_code)``. When ``exit_code`` is not
    ``None`` the caller should exit immediately (help/version/usage error).
    """
    opts = Options()
    args = list(argv)
    i = 0
    while i < len(args):
        tok = args[i]
        if tok == "--":
            i += 1
            break
        if not tok.startswith("-") or tok == "-":
            break
        if tok in ("-h", "--help"):
            sys.stdout.write(USAGE)
            return None, [], 0
        if tok in ("-V", "--version"):
            sys.stdout.write(f"soft-shell {__version__}\n")
            return None, [], 0
        if tok in ("-y", "--yes"):
            opts.assume_yes = True
        elif tok in ("-n", "--dry-run"):
            opts.dry_run = True
        elif tok == "--no-backup":
            opts.no_backup = True
        elif tok in ("-q", "--quiet"):
            opts.quiet = True
        else:
            sys.stderr.write(f"softshell: unknown option: {tok}\n")
            return None, [], 2
        i += 1

    command = args[i:]
    return opts, command, None


def _format_report(command: List[str], matches: List[Match]) -> str:
    top = max(matches, key=lambda m: m.risk.rank)
    badge = _color(f" {_RISK_LABEL[top.risk]} ", _RISK_COLOR[top.risk])
    lines = [
        f"{badge} soft-shell flagged this command:",
        f"    $ {' '.join(command)}",
        "",
    ]
    for m in matches:
        lines.append(f"  - [{_RISK_LABEL[m.risk].lower()}] {m.reason} ({m.rule})")
    return "\n".join(lines)


def _confirm(risk: Risk) -> bool:
    if not sys.stdin.isatty():
        sys.stderr.write(
            "softshell: refusing to run a flagged command without a tty; "
            "pass --yes to override.\n"
        )
        return False
    if risk is Risk.CRITICAL:
        sys.stderr.write("\nThis is a CRITICAL command. Type 'yes' to proceed: ")
        sys.stderr.flush()
        return input().strip().lower() == "yes"
    sys.stderr.write("\nProceed? [y/N] ")
    sys.stderr.flush()
    return input().strip().lower() in ("y", "yes")


def _run(command: List[str]) -> int:
    try:
        return subprocess.call(command)
    except FileNotFoundError:
        sys.stderr.write(f"softshell: command not found: {command[0]}\n")
        return 127
    except KeyboardInterrupt:  # pragma: no cover - interactive
        return 130


def main(argv: Optional[Sequence[str]] = None) -> int:
    raw = list(sys.argv[1:]) if argv is None else list(argv)
    opts, command, code = parse_args(raw)
    if code is not None:
        return code
    assert opts is not None

    if not command:
        sys.stderr.write(USAGE)
        return 2

    matches = rules.evaluate(command)

    if not matches:
        if opts.dry_run:
            if not opts.quiet:
                sys.stderr.write(f"softshell: no issues found; would run: {' '.join(command)}\n")
            return 0
        return _run(command)

    sys.stderr.write(_format_report(command, matches) + "\n")

    if opts.dry_run:
        sys.stderr.write("\nsoftshell: dry-run, not executing.\n")
        return 0

    top = max(matches, key=lambda m: m.risk.rank)
    if not opts.assume_yes and not _confirm(top.risk):
        sys.stderr.write("softshell: aborted.\n")
        return 1

    if not opts.no_backup:
        protect = sorted({p for m in matches for p in m.protect})
        if protect:
            dest = backup.back_up(protect)
            if dest is not None:
                sys.stderr.write(
                    f"softshell: backed up {len(protect)} path(s) to {dest}\n"
                )

    return _run(command)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
