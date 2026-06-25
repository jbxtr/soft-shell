import os

import pytest

from softshell import rules
from softshell.rules import Risk


def names(matches):
    return {m.rule for m in matches}


def top_risk(matches):
    return max((m.risk for m in matches), key=lambda r: r.rank)


@pytest.mark.parametrize("argv", [
    ["ls", "-la"],
    ["git", "status"],
    ["rm", "file.txt"],            # not recursive or forced
    ["echo", "rm -rf /"],         # the dangerous text is just an argument
    ["mv", "a", "b"],             # destination does not exist
    [],
])
def test_safe_commands_are_not_flagged(argv):
    assert rules.evaluate(argv) == []


def test_rm_recursive_force_is_high():
    matches = rules.evaluate(["rm", "-rf", "build"])
    assert "rm-destructive" in names(matches)
    assert top_risk(matches) is Risk.HIGH


def test_rm_combined_and_separate_flags_match():
    assert names(rules.evaluate(["rm", "-r", "-f", "x"])) == {"rm-destructive"}
    assert names(rules.evaluate(["rm", "--recursive", "x"])) == {"rm-destructive"}


def test_rm_root_is_critical():
    matches = rules.evaluate(["rm", "-rf", "/"])
    assert "rm-root" in names(matches)
    assert top_risk(matches) is Risk.CRITICAL


def test_rm_with_path_after_double_dash():
    matches = rules.evaluate(["rm", "-rf", "--", "/etc"])
    assert top_risk(matches) is Risk.CRITICAL


def test_rm_protects_existing_paths(tmp_path):
    f = tmp_path / "keep.txt"
    f.write_text("data")
    missing = tmp_path / "gone.txt"
    matches = rules.evaluate(["rm", "-rf", str(f), str(missing)])
    protect = matches[0].protect
    assert str(f) in protect
    assert str(missing) not in protect


def test_git_reset_hard():
    matches = rules.evaluate(["git", "reset", "--hard"])
    assert names(matches) == {"git-reset-hard"}
    assert top_risk(matches) is Risk.HIGH


def test_git_reset_soft_is_safe():
    assert rules.evaluate(["git", "reset", "--soft", "HEAD~1"]) == []


def test_git_clean_force():
    assert names(rules.evaluate(["git", "clean", "-fd"])) == {"git-clean"}


def test_git_clean_dry_run_is_safe():
    assert rules.evaluate(["git", "clean", "-nd"]) == []


def test_git_checkout_dot_is_medium():
    matches = rules.evaluate(["git", "checkout", "."])
    assert top_risk(matches) is Risk.MEDIUM


def test_dd_with_of_is_critical():
    matches = rules.evaluate(["dd", "if=/dev/zero", "of=/dev/sdb"])
    assert top_risk(matches) is Risk.CRITICAL


def test_mkfs_is_critical():
    assert top_risk(rules.evaluate(["mkfs.ext4", "/dev/sdb1"])) is Risk.CRITICAL


def test_recursive_chmod_on_root_is_critical():
    assert top_risk(rules.evaluate(["chmod", "-R", "777", "/"])) is Risk.CRITICAL


def test_recursive_chmod_local_is_medium():
    assert top_risk(rules.evaluate(["chown", "-R", "me", "project"])) is Risk.MEDIUM


def test_mv_overwrite_existing(tmp_path):
    src = tmp_path / "a"
    dst = tmp_path / "b"
    src.write_text("1")
    dst.write_text("2")
    matches = rules.evaluate(["mv", str(src), str(dst)])
    assert names(matches) == {"mv-overwrite"}
    assert matches[0].protect == [str(dst)]


def test_command_with_path_prefix_still_matches():
    assert names(rules.evaluate(["/bin/rm", "-rf", "x"])) == {"rm-destructive"}
