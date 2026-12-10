import sys
from pathlib import Path

from backend.candidate.markitdown_adapter import _command


def test_command_resolves_to_a_runnable_markitdown():
    command = _command()
    first = Path(command[0])

    if command[0] == sys.executable:
        # Falls back to running the installed package with this interpreter.
        assert command[1:] == ["-m", "markitdown"]
    elif first.is_absolute():
        assert first.is_file()
    else:
        assert command == ["markitdown"]  # last resort: rely on PATH


def test_env_override_wins(monkeypatch):
    monkeypatch.setenv("MARKITDOWN_COMMAND", "mytool --flag")
    assert _command() == ["mytool", "--flag"]
