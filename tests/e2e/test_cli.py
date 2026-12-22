"""End-to-end tests of the command line: arguments in, text and exit code out."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from tennis_game.cli import main
from tennis_game.service import GameService


def run(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, str, str]:
    code = main(list(args))
    out, err = capsys.readouterr()
    return code, out, err


def test_a_game_in_the_cli(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, "new", "-p", "nik", "--seed", "4")
    assert code == 0
    assert "Match #1: nik vs the computer" in out
    assert "Your options: attack, steady, save, resign" in out

    # Every call is a separate run that opens the database again.
    code, out, _ = run(capsys, "act", "steady", "-p", "nik")
    assert code == 0
    assert out.startswith("#1 You play steady")

    code, out, _ = run(capsys, "status", "-p", "nik")
    assert "Stamina: you 98" in out

    code, out, _ = run(capsys, "history", "-p", "nik")
    assert "1 turns" in out
    assert "#1 You play steady" in out

    code, out, _ = run(capsys, "history", "-p", "nik", "--match", "1", "--last", "1")
    assert code == 0
    assert "#1 You play steady" in out

    code, out, _ = run(capsys, "matches", "-p", "nik")
    assert "#1" in out
    assert "in progress" in out

    code, out, _ = run(capsys, "players")
    assert out.strip() == "nik"


def test_db_option_overrides_the_environment(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    other = tmp_path / "other.db"
    run(capsys, "--db", str(other), "new", "-p", "nik")
    assert other.exists()
    code, _, err = run(capsys, "status", "-p", "nik")  # the default database has no nik
    assert code == 1
    assert "Unknown player" in err


def test_game_errors_go_to_stderr_with_exit_code_1(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, err = run(capsys, "status", "-p", "ghost")
    assert code == 1
    assert out == ""
    assert err == "error: Unknown player 'ghost'. Start a match to create the player.\n"


def test_an_unusable_database_is_reported(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    notes = tmp_path / "notes.txt"
    notes.write_text("this is not a database")
    for path in (tmp_path, notes):  # a folder and a file of another kind
        code, out, err = run(capsys, "--db", str(path), "players")
        assert code == 1
        assert out == ""
        assert err.startswith(f"error: Can't use the database '{path}'")


def test_an_unexpected_error_is_short_on_screen_and_complete_in_the_log(
    capsys: pytest.CaptureFixture[str], log_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(self: GameService) -> None:
        raise RuntimeError("a bug in the code")

    monkeypatch.setattr(GameService, "players", broken)
    code, _, err = run(capsys, "players")
    assert code == 1
    assert err == f"error: unexpected failure, details are in {log_file}\n"
    assert "RuntimeError: a bug in the code" in log_file.read_text()


def test_a_forbidden_move_is_explained(capsys: pytest.CaptureFixture[str]) -> None:
    run(capsys, "new", "-p", "nik")
    code, _, err = run(capsys, "act", "rest", "-p", "nik")
    assert code == 1
    assert "you can only rest at a changeover" in err


@pytest.mark.parametrize(
    "args",
    [
        ["act", "jump", "-p", "nik"],
        ["new", "-p", "nik", "--seed", "-1"],
        ["new", "-p", "nik", "--seed", "abc"],
        ["history", "-p", "nik", "--last", "0"],
        ["status"],
        [],
    ],
)
def test_invalid_arguments_exit_with_code_2(
    capsys: pytest.CaptureFixture[str], args: list[str]
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(args)
    assert exit_info.value.code == 2
    assert "error:" in capsys.readouterr().err


def test_help(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--help"])
    assert exit_info.value.code == 0
    assert "usage: tennis" in capsys.readouterr().out


def test_bad_log_level_is_reported(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TENNIS_LOG_LEVEL", "LOUD")
    code, _, err = run(capsys, "players")
    assert code == 2
    assert "Unknown log level 'LOUD'" in err


def test_logs_are_kept_out_of_the_output(
    capsys: pytest.CaptureFixture[str], log_file: Path
) -> None:
    _, out, _ = run(capsys, "new", "-p", "nik", "--seed", "4")
    assert "INFO" not in out
    assert "Match 1 started for nik with seed 4" in log_file.read_text()


def test_init_with_demo_data(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, "init", "--demo")
    assert code == 0
    assert "Demo player alice" in out
    assert "finished" in out
    assert "Demo player bob" in out
    assert "in progress" in out

    _, out, _ = run(capsys, "init", "--demo")
    assert "Demo player alice already exists, skipped." in out


def test_the_package_runs_as_a_module() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "tennis_game", "--help"],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0
    assert "usage: tennis" in result.stdout
