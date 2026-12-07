"""D-57: `claude setup-token` runs in a Bridge console wrapper that keeps the printed token."""
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from desktop_bridge import claude_setup, secret

TOKEN = "sk-ant-oat01-" + "Ab3_-" * 19 + "xyzAA"


def rows(text, width):
    """What a console of ``width`` columns holds after printing ``text`` (soft-wrapped lines)."""
    result = []
    for line in text.split("\n"):
        line = line or ""
        while len(line) > width:
            result.append(line[:width]); line = line[width:]
        result.append(line.ljust(width))
    return result


def test_finds_a_wrapped_token_and_stops_at_its_end():
    printed = f"Long-lived authentication token created.\nYour OAuth token (valid for 1 year):\n\n{TOKEN}\n\nStore this token securely."
    for width in (40, 80, len(TOKEN), len(TOKEN) + 1, 200):
        assert claude_setup.find_token(rows(printed, width), width) == TOKEN


def test_token_followed_by_text_on_the_next_full_row_is_not_glued():
    width = len(TOKEN) + 5
    # Not filled to the last column: the next row is never part of the token.
    assert claude_setup.find_token([TOKEN.ljust(width), "Store".ljust(width)], width) == TOKEN


def test_rejects_short_or_missing_tokens_and_keeps_the_last():
    width = 80
    assert claude_setup.find_token(rows("sk-ant-oat01-short", width), width) is None
    assert claude_setup.find_token(rows("no token here", width), width) is None
    other = "sk-ant-oat01-" + "z" * 60
    assert claude_setup.find_token(rows(f"{other}\n{TOKEN}", width), width) == TOKEN


def test_windows_runs_the_wrapper_and_macos_the_official_command(tmp_path, monkeypatch):
    store = SimpleNamespace(directory=tmp_path, get=lambda key: None)
    monkeypatch.setattr(claude_setup.sys, "platform", "win32")
    monkeypatch.setattr("desktop_bridge.providers.executable", lambda provider, settings: "claude-cli")
    command, env = claude_setup.console_command(store)
    assert command[-4:] == ["--data-dir", str(tmp_path), "--claude", "claude-cli"]
    assert "desktop_bridge.claude_setup" in command or "claude-setup-token" in command
    assert "setup-token" not in command  # the wrapper runs it, so it can read the token
    monkeypatch.setattr(claude_setup.sys, "platform", "darwin")
    command, env = claude_setup.console_command(store)
    assert command == ["claude-cli", "setup-token"]


@pytest.mark.skipif(os.name != "nt", reason="Windows console screen buffer")
def test_wrapper_saves_the_token_from_a_real_console(tmp_path):
    fake = tmp_path / "fake-claude.cmd"
    fake.write_text(f"@echo off\r\necho Your OAuth token (valid for 1 year):\r\necho.\r\necho {TOKEN}\r\necho.\r\necho Store this token securely.\r\n", encoding="ascii")
    data = tmp_path / "data"; data.mkdir()
    root = Path(claude_setup.__file__).resolve().parent.parent
    info = subprocess.STARTUPINFO(); info.dwFlags |= subprocess.STARTF_USESHOWWINDOW; info.wShowWindow = 0
    result = subprocess.run([sys.executable, "-m", "desktop_bridge.claude_setup", "--data-dir", str(data), "--claude", str(fake), "--no-pause"],
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, startupinfo=info, creationflags=subprocess.CREATE_NEW_CONSOLE,
                            env=dict(os.environ, PYTHONPATH=str(root)), timeout=60)
    assert result.returncode == 0
    assert secret.load_named(data, secret.CLAUDE_TOKEN) == TOKEN
