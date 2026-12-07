"""D-57: open the official `claude setup-token` for the owner and keep its long-lived token.

On Windows the command runs inside a small Bridge-owned console wrapper. When Claude Code exits,
the wrapper reads the token from its own console screen buffer, saves it through the local
management API (DPAPI), and clears the screen, so the owner never copies or pastes it. If nothing
can be captured, the window stays open for the owner to copy the token by hand. On macOS the command
opens in Terminal, which keeps the output visible. Never drives an existing window and never changes
the owner's own Claude Code login: setup-token only prints a new token.
"""
import argparse
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

from . import secret

TOKEN = re.compile(r"sk-ant-oat\d{2}-[A-Za-z0-9_-]+")
_PREFIX = "sk-ant-oat"
_TOKEN_CHARS = re.compile(r"[A-Za-z0-9_-]*")


def find_token(rows, width):
    """The last setup-token in a console screen buffer given as fixed-width ``rows``.

    A token longer than the window soft-wraps (or is hard-wrapped at exactly ``width``), so it
    continues into the next row only while the current row is filled to its last column."""
    found = None
    for index, row in enumerate(rows):
        start = row.find(_PREFIX)
        while start != -1:
            value = _TOKEN_CHARS.match(row, start + len(_PREFIX)).group(0)
            value = _PREFIX + value
            end = start + len(value)
            following = index
            while end >= width and following + 1 < len(rows):
                following += 1
                more = _TOKEN_CHARS.match(rows[following]).group(0)
                value += more
                end = len(more)
            low, high = secret.LENGTHS[secret.CLAUDE_TOKEN]
            if TOKEN.fullmatch(value) and low <= len(value) <= high:
                found = value
            start = row.find(_PREFIX, start + 1)
    return found


def _console():
    import ctypes
    from ctypes import wintypes

    class COORD(ctypes.Structure):
        _fields_ = [("X", wintypes.SHORT), ("Y", wintypes.SHORT)]

    class RECT(ctypes.Structure):
        _fields_ = [("Left", wintypes.SHORT), ("Top", wintypes.SHORT), ("Right", wintypes.SHORT), ("Bottom", wintypes.SHORT)]

    class INFO(ctypes.Structure):
        _fields_ = [("dwSize", COORD), ("dwCursorPosition", COORD), ("wAttributes", wintypes.WORD),
                    ("srWindow", RECT), ("dwMaximumWindowSize", COORD)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                   wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.GetConsoleScreenBufferInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(INFO)]
    kernel.ReadConsoleOutputCharacterW.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, COORD,
                                                   ctypes.POINTER(wintypes.DWORD)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    return ctypes, wintypes, kernel, COORD, INFO


def screen_rows():
    """This process's own console screen buffer, from the top to the cursor row."""
    ctypes, wintypes, kernel, COORD, INFO = _console()
    handle = kernel.CreateFileW("CONOUT$", 0xC0000000, 3, None, 3, 0, None)
    if handle in (None, wintypes.HANDLE(-1).value):
        raise OSError("Console unavailable.")
    try:
        info = INFO()
        if not kernel.GetConsoleScreenBufferInfo(handle, ctypes.byref(info)):
            raise OSError("Console unavailable.")
        width, last = info.dwSize.X, info.dwCursorPosition.Y
        rows = []
        for y in range(last + 1):
            buffer = ctypes.create_unicode_buffer(width + 1)
            read = wintypes.DWORD(0)
            if not kernel.ReadConsoleOutputCharacterW(handle, buffer, width, COORD(0, y), ctypes.byref(read)):
                raise OSError("Console unavailable.")
            rows.append(buffer.value[:read.value].ljust(width))
        return rows, width
    finally:
        kernel.CloseHandle(handle)


def save(directory, token):
    """Through the running Bridge (so it rechecks readiness at once); directly with DPAPI otherwise."""
    try:
        from .windows_console import owner, request_owner
        from .windows_release import config
        request_owner(owner(directory, config()), "/manage/claude-token", {"token": token})
        return
    except (OSError, ValueError, KeyError):
        pass
    secret.save_named(directory, secret.CLAUDE_TOKEN, token)


def run(directory, claude, pause=True):
    from .providers import environment
    # Always the console itself (not inherited/redirected handles): Claude Code must see a real
    # terminal, and the token has to land in the screen buffer this wrapper reads back.
    out = open("CONOUT$", "w")
    def say(text):
        out.write(text); out.flush()
    say("Local Token Buffet Bridge：Claude 長效 token\n"
        "接下來會執行官方的 claude setup-token。請在瀏覽器用 Claude 訂閱帳號完成授權；\n"
        "完成後 Bridge 會自動保存 token（加密），不需要複製貼上，也不會改動你本機 Claude Code 的登入。\n\n")
    try:
        with open("CONIN$", "r") as stdin:
            code = subprocess.run([claude, "setup-token"], env=environment(), stdin=stdin, stdout=out, stderr=out).returncode
    except OSError:
        code = None
    token = None
    try:
        rows, width = screen_rows()
        token = find_token(rows, width)
    except OSError:
        pass
    if token:
        try:
            save(directory, token)
        except (OSError, ValueError):
            token = None
        else:
            os.system("cls")
            say("Claude 長效 token 已自動保存到 Bridge（加密保存於本機），所有 KEY 共用。\n"
                "回到 Bridge 管理台即可看到 Claude 已就緒。這個視窗可以關閉。\n")
    if not token:
        say("\n沒有自動擷取到 token" + ("" if code == 0 else "（claude setup-token 未完成或找不到 Claude Code）") + "。\n"
            "若上方有 sk-ant-oat 開頭的 token，請複製後貼到 Bridge 管理台「Claude Code → 設定」。\n")
    if pause:
        say("\n按 Enter 關閉視窗…")
        try:
            import msvcrt
            # Keys pressed during the sign-in (an Enter for Claude Code's prompt) are still queued;
            # drop them so the result stays on screen until the owner presses a key now.
            while msvcrt.kbhit(): msvcrt.getwch()
            while msvcrt.getwch() not in "\r\n": pass
        except (ImportError, OSError):
            pass
    out.close()
    return 0 if token else 1


def console_command(store):
    """(command, env) for a new console. Windows: the Bridge wrapper that saves the token.
    macOS: the official command itself in Terminal, which keeps the output visible."""
    from .providers import environment, executable
    claude = executable("claude", store)
    env = environment()
    if sys.platform == "darwin":
        return [claude, "setup-token"], env
    if getattr(sys, "frozen", False):
        from .windows_release import stable_entry
        wrapper = [str(stable_entry("aigo-bridge.exe")), "claude-setup-token"]
    else:
        wrapper = [sys.executable, "-m", "desktop_bridge.claude_setup"]
        env = dict(env, PYTHONPATH=str(Path(__file__).resolve().parent.parent))
    return wrapper + ["--data-dir", str(store.directory), "--claude", str(claude)], env


def open_setup(store):
    """Open the official setup-token for the owner (management console button)."""
    command, env = console_command(store)
    if sys.platform == "darwin":
        script = 'on run argv\n tell application "Terminal"\n activate\n do script (item 1 of argv)\n end tell\nend run'
        result = subprocess.run(["/usr/bin/osascript", "-e", script, shlex.join(command)], capture_output=True, timeout=30)
        if result.returncode: raise ValueError("Open claude setup-token in your terminal.")
        return None
    return subprocess.Popen(command, cwd=str(store.directory), env=env,
                            creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run claude setup-token and keep its token in Bridge.")
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--claude", required=True)
    parser.add_argument("--no-pause", action="store_true", help=argparse.SUPPRESS)  # tests only
    args = parser.parse_args(argv)
    return run(Path(args.data_dir), args.claude, pause=not args.no_pause)


if __name__ == "__main__":
    raise SystemExit(main())
