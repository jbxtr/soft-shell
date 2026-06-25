import json

from softshell import backup


def test_back_up_copies_files_and_writes_manifest(tmp_path, monkeypatch):
    trash = tmp_path / "trash"
    monkeypatch.setenv("SOFTSHELL_TRASH", str(trash))

    f = tmp_path / "data.txt"
    f.write_text("hello")
    d = tmp_path / "dir"
    d.mkdir()
    (d / "nested.txt").write_text("world")

    dest = backup.back_up([str(f), str(d)])

    assert dest is not None
    assert dest.parent == trash
    manifest = json.loads((dest / "manifest.json").read_text())
    assert len(manifest) == 2
    # File and directory contents survived the copy.
    backups = {entry["backup"] for entry in manifest}
    assert any((dest / p).exists() for p in [b.split("/")[-1] for b in backups])
    copied_nested = list(dest.glob("*/nested.txt"))
    assert copied_nested and copied_nested[0].read_text() == "world"


def test_back_up_nothing_returns_none(tmp_path, monkeypatch):
    monkeypatch.setenv("SOFTSHELL_TRASH", str(tmp_path / "trash"))
    assert backup.back_up([str(tmp_path / "missing")]) is None
    assert backup.back_up([]) is None


def test_trash_root_honors_override(tmp_path, monkeypatch):
    monkeypatch.setenv("SOFTSHELL_TRASH", str(tmp_path / "custom"))
    assert backup.trash_root() == tmp_path / "custom"
