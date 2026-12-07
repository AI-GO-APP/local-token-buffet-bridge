"""Per-key CLI profiles: each client key gets its own home, CLI state and workspace.

A key profile is the only filesystem a CLI child sees as "personal":
HOME/USERPROFILE, CLAUDE_CONFIG_DIR and CODEX_HOME all point inside it, and
every request runs in a fresh empty directory under its workspace. Two keys
never share a directory, so no instruction file, memory, history, cache or
login state crosses keys. The owner's own ~/.claude and ~/.codex are never
read or written by inference.

Rotation keeps the profile (the new key inherits profile_id); revocation deletes
it. The Codex login is device-level (D-56): a key's auth.json only links to, or
copies, the reserved account profile, so deleting a key never deletes the login. Not to be confused with
``inference_profile`` (the Codex Chat flag profile).
"""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import re
import shutil

_ID = re.compile(r"[a-f0-9]{32}")
PARTS = ("home", "claude", "codex", "work")
# Scratch profile for device-level checks of the shared Claude token; never a key.
PROBE_ID = "0" * 32
# Device Codex account (D-56, desktop_bridge.device_accounts); never a key, never pruned.
ACCOUNT_IDS = {"c0de" + "0" * 28}
RESERVED = {PROBE_ID} | ACCOUNT_IDS


def root(directory):
    return Path(directory).resolve()/"profiles"


@dataclass(frozen=True)
class KeyProfile:
    directory: Path      # bridge data directory (owner of the shared Claude token)
    profile_id: str

    def __post_init__(self):
        if not isinstance(self.profile_id, str) or not _ID.fullmatch(self.profile_id):
            raise ValueError("Invalid profile id")
        object.__setattr__(self, "directory", Path(self.directory).resolve())

    @property
    def path(self): return root(self.directory)/self.profile_id
    @property
    def home(self): return self.path/"home"
    @property
    def claude(self): return self.path/"claude"
    @property
    def codex(self): return self.path/"codex"
    @property
    def work(self): return self.path/"work"

    def ensure(self):
        for name in PARTS:
            (self.path/name).mkdir(parents=True, exist_ok=True, mode=0o700)
        return self

    def apply(self, env):
        """Point every per-user location of both CLIs into this profile."""
        for name in [n for n in env if n.upper().startswith("XDG_")]:
            env.pop(name)
        home = str(self.home)
        env.update(HOME=home, USERPROFILE=home, CLAUDE_CONFIG_DIR=str(self.claude), CODEX_HOME=str(self.codex))
        if os.name == "nt":
            drive, rest = os.path.splitdrive(home)
            env.update(HOMEDRIVE=drive, HOMEPATH=rest or "\\")
        return env


def remove(directory, profile_id):
    """Delete a key's profile. Its auth.json links are removed, never the device login they point
    to (D-56). Best effort; startup prune retries."""
    if isinstance(profile_id, str) and _ID.fullmatch(profile_id) and profile_id not in RESERVED:
        shutil.rmtree(root(directory)/profile_id, ignore_errors=True)


def prune(directory, active_ids):
    """Remove profiles no active key references (revoked, or a failed delete)."""
    base = root(directory)
    if not base.is_dir():
        return
    keep = set(active_ids) | RESERVED
    for entry in base.iterdir():
        if entry.is_dir() and not entry.is_symlink() and _ID.fullmatch(entry.name) and entry.name not in keep:
            shutil.rmtree(entry, ignore_errors=True)
