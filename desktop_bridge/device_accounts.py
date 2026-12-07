"""Device-level CLI accounts (D-56): one Codex account per Bridge device, shared by every key.

Keys stay isolated (D-54): each keeps its own HOME, CODEX_HOME, memory, sessions and work
directory. Only the Codex login is device-level, and it is never the owner's own ~/.codex:

- token mode: the owner pastes a ChatGPT personal access token (``at-``); children get it as
  ``CODEX_ACCESS_TOKEN`` (no file, no refresh), like Claude's ``CLAUDE_CODE_OAUTH_TOKEN``.
- login mode: the owner signs in once inside the reserved account profile. Each key's
  ``auth.json`` and ``auth.lock`` are symlinks to that profile's files, so Codex's own
  cross-process lock and reload-before-refresh coordinate the rotating refresh token.
- copy mode (login mode where symlinks are not permitted): the key gets a copy of the account's
  ``auth.json``. Bridge refreshes the account first when the token is near expiry, and adopts a
  key's copy only when Codex refreshed it there and the account file has not changed since.

Switching the device account (new login or token) changes nothing about keys, URL or device
identity; the next child sees the new account. Running children keep the credential they started
with: Codex only reloads auth for the same account id.
"""
from __future__ import annotations

import base64
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import threading
import time

from . import secret
from .key_profiles import ACCOUNT_IDS, KeyProfile

# Reserved profile holding the device Codex login; never a key, never pruned.
CODEX_ACCOUNT_ID = "c0de" + "0" * 28
assert CODEX_ACCOUNT_ID in ACCOUNT_IDS
LINKED = ("auth.json", "auth.lock")
TOKEN_PREFIX = "at-"
REFRESH_INTERVAL_DAYS = 7      # Codex itself refreshes after 8 days.
REFRESH_MARGIN_S = 600         # Codex refreshes 5 minutes before expiry; keep more than that.

_lock = threading.RLock()
_links = {}                    # account home -> bool (symlinks permitted)
_given = {}                    # key auth.json path -> (hash given to key, account hash then)


def account_profile(directory):
    return KeyProfile(directory, CODEX_ACCOUNT_ID)


def access_token(directory):
    try: return secret.load_named(directory, secret.CODEX_TOKEN) or ""
    except (OSError, ValueError): return ""  # Unreadable token: not ready, never a fallback.


def mode(directory):
    if access_token(directory): return "token"
    if (account_profile(directory).codex/"auth.json").is_file(): return "login"
    return None


def generation_paths(directory):
    """What decides which account a key's Codex uses; stat only, never read here."""
    return [account_profile(directory).codex/"auth.json", secret.named_path(directory, secret.CODEX_TOKEN)]


def _digest(path):
    try: return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError: return None


def _remove(path):
    if path.is_symlink() or path.exists():
        try: path.unlink()
        except IsADirectoryError: pass


def _links_permitted(home):
    with _lock:
        if home not in _links:
            probe = home/".link-probe"
            _remove(probe)
            try:
                os.symlink(home/"auth.lock", probe)
                _links[home] = True
            except (OSError, NotImplementedError):
                _links[home] = False  # Windows without Developer Mode or admin.
            finally:
                _remove(probe)
        return _links[home]


def _write(path, data):
    pending = path.with_name(path.name+".bridge-tmp")
    pending.write_bytes(data)
    os.replace(pending, path)


def _expiry(data):
    """Access-token expiry and last refresh, from the file Codex wrote. Values only, no logging."""
    try: value = json.loads(data)
    except ValueError: return None, None
    expires = refreshed = None
    try:
        payload = value["tokens"]["access_token"].split(".")[1]
        expires = float(json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))["exp"])
    except (ValueError, KeyError, TypeError, IndexError, AttributeError):
        pass
    try:
        refreshed = datetime.fromisoformat(str(value["last_refresh"]).replace("Z", "+00:00")).timestamp()
    except (ValueError, KeyError, TypeError, AttributeError):
        pass
    return expires, refreshed


def needs_refresh(data, now=None, margin=REFRESH_MARGIN_S):
    now = time.time() if now is None else now
    expires, refreshed = _expiry(data)
    if expires is not None and expires <= now + margin: return True
    return refreshed is not None and refreshed < now - REFRESH_INTERVAL_DAYS*86400


def _migrate(target, account):
    """A key login from 0.9.21 (per-key Codex login) becomes the device account if none exists."""
    source = target/"auth.json"
    if not (account/"auth.json").exists() and source.is_file() and not source.is_symlink():
        os.replace(source, account/"auth.json")


def attach_codex(profile, *, refresh=None, margin=REFRESH_MARGIN_S):
    """Make one key's CODEX_HOME see the device account. Returns extra child environment.

    Called before every Codex child of that key. ``refresh`` runs Codex in the account profile to
    refresh its token (copy mode only); without it the copy is given as is.
    """
    if profile.profile_id == CODEX_ACCOUNT_ID:
        return {}
    account = account_profile(profile.directory).ensure().codex
    target = profile.ensure().codex
    token = access_token(profile.directory)
    with _lock:
        _migrate(target, account)
        if token:
            # A file login must not shadow or outlive the token: keys see only the token.
            for name in LINKED: _remove(target/name)
            _given.pop(str(target/"auth.json"), None)
            return {"CODEX_ACCESS_TOKEN": token}
        (account/"auth.lock").touch(exist_ok=True)
        if _links_permitted(account):
            for name in LINKED:
                link, source = target/name, account/name
                if link.is_symlink() and Path(os.readlink(link)) == source: continue
                _remove(link)
                os.symlink(source, link)
            return {}
        _copy(target, account, refresh, margin)
        return {}


def _copy(target, account, refresh, margin):
    key_file, account_file = target/"auth.json", account/"auth.json"
    if (target/"auth.lock").is_symlink(): _remove(target/"auth.lock")
    if key_file.is_symlink(): _remove(key_file)
    given = _given.get(str(key_file))
    current = _digest(key_file)
    if given and current and current != given[0] and _digest(account_file) == given[1]:
        # Codex refreshed inside this key; the rotated refresh token now lives only here.
        _write(account_file, key_file.read_bytes())
    if not account_file.is_file():
        _remove(key_file); _given.pop(str(key_file), None)
        return
    if refresh is not None and needs_refresh(account_file.read_bytes(), margin=margin):
        refresh()
    if not account_file.is_file():
        _remove(key_file); _given.pop(str(key_file), None)
        return
    data = account_file.read_bytes()
    _write(key_file, data)
    digest = hashlib.sha256(data).hexdigest()
    _given[str(key_file)] = (digest, digest)


def detach_all(directory):
    """After a device logout or account switch, forget copies handed to keys."""
    with _lock:
        prefix = str(Path(directory).resolve())
        for path in [p for p in _given if p.startswith(prefix)]:
            _given.pop(path, None)
            _remove(Path(path))
