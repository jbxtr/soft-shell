"""Recoverable backups.

Before a destructive command runs, copy the paths it would destroy into a
timestamped trash directory along with a manifest so they can be restored.
"""

from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path
from typing import List, Optional


def trash_root() -> Path:
    override = os.environ.get("SOFTSHELL_TRASH")
    if override:
        return Path(override)
    data_home = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return Path(data_home) / "softshell" / "trash"


def back_up(paths: List[str]) -> Optional[Path]:
    """Copy each existing path into a fresh trash directory.

    Returns the directory the backups landed in, or ``None`` if there was
    nothing to back up.
    """
    targets = [Path(p) for p in paths if os.path.lexists(p)]
    if not targets:
        return None

    stamp = time.strftime("%Y%m%d-%H%M%S")
    dest = trash_root() / stamp
    # Avoid clobbering a backup made in the same second.
    suffix = 1
    base = dest
    while dest.exists():
        suffix += 1
        dest = Path(f"{base}-{suffix}")
    dest.mkdir(parents=True, exist_ok=True)

    manifest = []
    for index, src in enumerate(targets):
        slot = dest / f"{index}_{src.name}"
        entry = {"original": str(src.resolve()), "backup": str(slot)}
        try:
            if src.is_dir() and not src.is_symlink():
                shutil.copytree(src, slot, symlinks=True)
            else:
                shutil.copy2(src, slot, follow_symlinks=False)
        except OSError as err:  # pragma: no cover - best effort
            entry = {"original": str(src), "error": str(err)}
        manifest.append(entry)

    (dest / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return dest
