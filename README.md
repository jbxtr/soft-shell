# soft-shell 🦀

A soft, protective shell around the hard edges of the command line.

`softshell` wraps any command, checks it against a set of rules for genuinely
destructive operations, shows you what's about to happen, asks for
confirmation, and — where it can — makes a recoverable backup *before* the
command runs. Everyday commands pass straight through untouched.

```console
$ softshell rm -rf build/
 HIGH  soft-shell flagged this command:
    $ rm -rf build/

  - [high] Recursive, forced delete (rm-destructive)

Proceed? [y/N] y
softshell: backed up 1 path(s) to ~/.local/share/softshell/trash/20260625-120000
```

## Why

Everyone has fat-fingered an `rm -rf`, a `git reset --hard`, or a redirect that
ate a file. soft-shell adds a thin safety layer so the destructive ones give
you a beat to look before you leap — and a way back if you didn't.

## Install

```sh
pip install -e .          # from a clone
pip install -e ".[dev]"   # with the test dependencies
```

This installs a `softshell` command.

## Usage

```sh
softshell <command> [args...]
softshell [options] -- <command> [args...]
```

Options:

| flag | effect |
| --- | --- |
| `-y`, `--yes` | run without asking for confirmation |
| `-n`, `--dry-run` | show the risk check but never execute |
| `--no-backup` | do not back up files before a destructive command |
| `-q`, `--quiet` | only print output when a command is flagged |
| `-h`, `--help` | show help |
| `-V`, `--version` | show version |

A handy habit is to alias risky commands through it:

```sh
alias rm='softshell rm'
alias greset='softshell git reset'
```

## What it flags

| rule | risk | example |
| --- | --- | --- |
| `rm-destructive` | high | `rm -rf build/` |
| `rm-root` | critical | `rm -rf /` |
| `git-reset-hard` | high | `git reset --hard` |
| `git-clean` | high | `git clean -fd` |
| `git-checkout-dot` | medium | `git checkout .` |
| `dd-write` | critical | `dd if=img of=/dev/sdb` |
| `mkfs` | critical | `mkfs.ext4 /dev/sdb1` |
| `chmod/chown-recursive` | medium–critical | `chmod -R 777 /` |
| `mv-overwrite` | medium | `mv a b` (b exists) |

`CRITICAL` commands require typing `yes` in full; the rest take a `y/N` prompt.
For safety, a flagged command will not run from a non-interactive shell unless
you pass `--yes`.

## Recovering a backup

Recursive deletes are copied into `$XDG_DATA_HOME/softshell/trash/<timestamp>/`
(override with `$SOFTSHELL_TRASH`) alongside a `manifest.json` mapping each
backup to its original path. To restore, copy the file back:

```sh
cp -a ~/.local/share/softshell/trash/20260625-120000/0_build build/
```

## Development

```sh
pytest
```

The whole thing is pure-Python standard library — no runtime dependencies.

## Roadmap

- User-defined rules via a config file
- An `undo` subcommand that restores the most recent backup
- An audit log of flagged commands
- A standalone Go build for a single static binary

## License

MIT — see [LICENSE](LICENSE).
