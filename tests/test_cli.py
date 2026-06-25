from softshell import cli


def test_parse_separates_options_from_command():
    opts, command, code = cli.parse_args(["-y", "rm", "-rf", "x"])
    assert code is None
    assert opts.assume_yes is True
    assert command == ["rm", "-rf", "x"]


def test_parse_double_dash_stops_option_parsing():
    opts, command, code = cli.parse_args(["-n", "--", "-y", "file"])
    assert opts.dry_run is True
    assert command == ["-y", "file"]


def test_parse_unknown_option_is_error():
    opts, command, code = cli.parse_args(["--bogus", "ls"])
    assert code == 2


def test_help_short_circuits(capsys):
    opts, command, code = cli.parse_args(["--help"])
    assert code == 0
    assert "usage:" in capsys.readouterr().out


def test_safe_command_runs(capfd):
    assert cli.main(["python3", "-c", "print('ok')"]) == 0
    assert capfd.readouterr().out.strip() == "ok"


def test_dry_run_does_not_execute(tmp_path, capsys):
    victim = tmp_path / "keep"
    victim.mkdir()
    rc = cli.main(["--dry-run", "rm", "-rf", str(victim)])
    assert rc == 0
    assert victim.exists()  # nothing happened
    err = capsys.readouterr().err
    assert "dry-run" in err
    assert "rm-destructive" in err


def test_flagged_command_aborts_without_tty(tmp_path, capsys):
    victim = tmp_path / "keep"
    victim.mkdir()
    rc = cli.main(["rm", "-rf", str(victim)])
    assert rc == 1
    assert victim.exists()
    assert "refusing" in capsys.readouterr().err


def test_yes_runs_and_backs_up_first(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SOFTSHELL_TRASH", str(tmp_path / "trash"))
    victim = tmp_path / "data"
    victim.mkdir()
    (victim / "file.txt").write_text("precious")

    rc = cli.main(["--yes", "rm", "-rf", str(victim)])

    assert rc == 0
    assert not victim.exists()  # the real rm ran
    # A recoverable copy was made before deletion.
    restored = list((tmp_path / "trash").glob("*/*/file.txt"))
    assert restored and restored[0].read_text() == "precious"
    assert "backed up" in capsys.readouterr().err


def test_no_backup_skips_backup(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SOFTSHELL_TRASH", str(tmp_path / "trash"))
    victim = tmp_path / "data"
    victim.mkdir()
    rc = cli.main(["--yes", "--no-backup", "rm", "-rf", str(victim)])
    assert rc == 0
    assert not (tmp_path / "trash").exists()
