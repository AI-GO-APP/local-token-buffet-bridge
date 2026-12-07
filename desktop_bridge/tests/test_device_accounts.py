"""D-56: one device-level Codex account for every key, independent of the owner's own login."""
import base64
import json
import os
import time

import pytest

from desktop_bridge import device_accounts as accounts, key_profiles, providers, secret
from desktop_bridge.key_profiles import KeyProfile

NOW = time.time()


def key(tmp_path, n=1):
    return KeyProfile(tmp_path, f"{n:032x}")


def auth_file(expires=None, refreshed=None, marker="a"):
    payload = base64.urlsafe_b64encode(json.dumps({"exp": expires or NOW + 3600}).encode()).decode().rstrip("=")
    return json.dumps({"tokens": {"access_token": f"h.{payload}.s", "refresh_token": marker},
                       "last_refresh": refreshed or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW))}).encode()


@pytest.fixture
def no_token(monkeypatch):
    monkeypatch.setattr(accounts.secret, "load_named", lambda d, name: "")


@pytest.fixture
def copies(monkeypatch, no_token):
    accounts._given.clear()
    monkeypatch.setattr(accounts, "_links_permitted", lambda home: False)
    yield
    accounts._given.clear()


def links_work(tmp_path):
    try:
        os.symlink(tmp_path / "missing", tmp_path / "probe-link")
        (tmp_path / "probe-link").unlink()
        return True
    except OSError:
        return False


def test_reserved_account_is_never_a_key_and_survives_remove_and_prune(tmp_path):
    account = accounts.account_profile(tmp_path).ensure()
    (account.codex / "auth.json").write_bytes(b"{}")
    key_profiles.remove(tmp_path, accounts.CODEX_ACCOUNT_ID)
    key_profiles.prune(tmp_path, [])
    assert (account.codex / "auth.json").read_bytes() == b"{}"


def test_link_mode_every_key_sees_the_account_and_deleting_a_key_keeps_it(tmp_path, no_token):
    if not links_work(tmp_path): pytest.skip("symlinks not permitted on this machine")
    accounts._links.clear()
    account = accounts.account_profile(tmp_path).ensure()
    (account.codex / "auth.json").write_bytes(auth_file(marker="first"))
    one, two = key(tmp_path, 1), key(tmp_path, 2)
    assert accounts.attach_codex(one) == {} and accounts.attach_codex(two) == {}
    for profile in (one, two):
        assert (profile.codex / "auth.json").is_symlink() and (profile.codex / "auth.lock").is_symlink()
        assert (profile.codex / "auth.json").read_bytes() == auth_file(marker="first")
    # Codex refreshing inside one key writes through to the account; the other key sees it.
    (one.codex / "auth.json").write_bytes(auth_file(marker="rotated"))
    assert (two.codex / "auth.json").read_bytes() == auth_file(marker="rotated")
    # Switching the device account: same keys, next child sees the new login.
    (account.codex / "auth.json").write_bytes(auth_file(marker="other-account"))
    accounts.attach_codex(two)
    assert (two.codex / "auth.json").read_bytes() == auth_file(marker="other-account")
    key_profiles.remove(tmp_path, one.profile_id)
    assert not one.path.exists() and (account.codex / "auth.json").read_bytes() == auth_file(marker="other-account")
    assert accounts.mode(tmp_path) == "login"


def test_login_from_a_per_key_release_becomes_the_device_account(tmp_path, copies):
    legacy = key(tmp_path).ensure()
    (legacy.codex / "auth.json").write_bytes(auth_file(marker="legacy"))
    accounts.attach_codex(legacy)
    assert (accounts.account_profile(tmp_path).codex / "auth.json").read_bytes() == auth_file(marker="legacy")
    # A second legacy login never replaces an existing device account.
    other = key(tmp_path, 2).ensure()
    (other.codex / "auth.json").write_bytes(auth_file(marker="second"))
    accounts.attach_codex(other)
    assert (accounts.account_profile(tmp_path).codex / "auth.json").read_bytes() == auth_file(marker="legacy")
    assert (other.codex / "auth.json").read_bytes() == auth_file(marker="legacy")


def test_copy_mode_adopts_a_key_refresh_only_when_the_account_is_unchanged(tmp_path, copies):
    account = accounts.account_profile(tmp_path).ensure().codex / "auth.json"
    account.write_bytes(auth_file(marker="v1"))
    one, two = key(tmp_path, 1), key(tmp_path, 2)
    accounts.attach_codex(one); accounts.attach_codex(two)
    assert (one.codex / "auth.json").read_bytes() == auth_file(marker="v1")
    (one.codex / "auth.json").write_bytes(auth_file(marker="v2"))   # Codex refreshed in key one.
    accounts.attach_codex(one)
    assert account.read_bytes() == auth_file(marker="v2")
    accounts.attach_codex(two)
    assert (two.codex / "auth.json").read_bytes() == auth_file(marker="v2")
    # The owner switched accounts meanwhile: a key's stale copy never overwrites the new login.
    (two.codex / "auth.json").write_bytes(auth_file(marker="stale"))
    account.write_bytes(auth_file(marker="new-account"))
    accounts.attach_codex(two)
    assert account.read_bytes() == auth_file(marker="new-account")
    assert (two.codex / "auth.json").read_bytes() == auth_file(marker="new-account")


def test_copy_mode_refreshes_the_account_before_handing_out_an_expiring_token(tmp_path, copies):
    account = accounts.account_profile(tmp_path).ensure().codex / "auth.json"
    account.write_bytes(auth_file(expires=time.time() + 60, marker="old"))
    calls = []
    def refresh():
        calls.append(1); account.write_bytes(auth_file(marker="fresh"))
    accounts.attach_codex(key(tmp_path), refresh=refresh)
    assert calls == [1] and (key(tmp_path).codex / "auth.json").read_bytes() == auth_file(marker="fresh")
    accounts.attach_codex(key(tmp_path), refresh=refresh)
    assert calls == [1]


def test_needs_refresh_uses_expiry_and_age():
    now = time.time()
    assert accounts.needs_refresh(auth_file(expires=now + 60), now)
    assert not accounts.needs_refresh(auth_file(expires=now + 7200, refreshed="2099-01-01T00:00:00Z"), now)
    assert accounts.needs_refresh(auth_file(expires=now + 7200, refreshed="2020-01-01T00:00:00Z"), now)
    assert not accounts.needs_refresh(b"not json", now)


def test_token_mode_passes_the_token_and_removes_any_file_login(tmp_path, monkeypatch):
    monkeypatch.setattr(accounts.secret, "load_named", lambda d, name: "at-" + "t" * 40 if name == secret.CODEX_TOKEN else "")
    account = accounts.account_profile(tmp_path).ensure()
    (account.codex / "auth.json").write_bytes(auth_file())
    profile = key(tmp_path).ensure()
    (profile.codex / "auth.json").write_bytes(auth_file(marker="leftover"))
    (account.codex / "auth.json").unlink()
    assert accounts.attach_codex(profile) == {"CODEX_ACCESS_TOKEN": "at-" + "t" * 40}
    assert not (profile.codex / "auth.json").exists()
    assert accounts.mode(tmp_path) == "token"


def test_unreadable_token_is_not_ready_and_never_falls_back(tmp_path, monkeypatch):
    def broken(d, name): raise OSError("dpapi")
    monkeypatch.setattr(accounts.secret, "load_named", broken)
    assert accounts.access_token(tmp_path) == "" and accounts.mode(tmp_path) is None


def test_children_get_the_device_account_not_the_owner_home(tmp_path, monkeypatch):
    monkeypatch.setattr(accounts.secret, "load_named", lambda d, name: "at-" + "t" * 40 if name == secret.CODEX_TOKEN else "")
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "owner-codex"))
    env = providers.environment(key(tmp_path), "codex")
    assert env["CODEX_ACCESS_TOKEN"] == "at-" + "t" * 40
    assert env["CODEX_HOME"] == str(key(tmp_path).codex)
    assert "CODEX_ACCESS_TOKEN" not in providers.environment(key(tmp_path), "claude")


def test_auth_generation_follows_the_device_account(tmp_path):
    paths = accounts.generation_paths(tmp_path)
    assert paths[0] == accounts.account_profile(tmp_path).codex / "auth.json"
    assert paths[1] == secret.named_path(tmp_path, secret.CODEX_TOKEN)


def test_logout_removes_the_device_login_and_copies(tmp_path, copies, monkeypatch):
    account = accounts.account_profile(tmp_path).ensure().codex
    (account / "auth.json").write_bytes(auth_file())
    profile = key(tmp_path)
    accounts.attach_codex(profile)
    ran = []
    monkeypatch.setattr(providers, "executable", lambda *_: "codex-cli")
    monkeypatch.setattr(providers.subprocess, "run", lambda command, **kw: ran.append((command, kw["env"]["CODEX_HOME"])))
    providers.codex_logout({}, tmp_path)
    assert ran == [(["codex-cli", "logout"], str(account))]
    assert not (account / "auth.json").exists() and not (profile.codex / "auth.json").exists()
    assert accounts.mode(tmp_path) is None


@pytest.mark.skipif(os.name != "nt", reason="DPAPI round trip; Keychain is covered on macOS")
def test_token_lengths_match_between_api_and_storage(tmp_path):
    long_token = "at-" + "k" * 5000
    secret.save_named(tmp_path, secret.CODEX_TOKEN, long_token)
    assert secret.load_named(tmp_path, secret.CODEX_TOKEN) == long_token
    assert accounts.access_token(tmp_path) == long_token
    with pytest.raises(ValueError): secret.save_named(tmp_path, secret.CLAUDE_TOKEN, "s" * 1025)
    with pytest.raises(ValueError): secret.save_named(tmp_path, secret.CODEX_TOKEN, "at-" + "k" * 8190)


def test_console_sets_device_accounts_from_settings_and_wizard():
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    html = (root / "desktop_bridge/web/index.html").read_text(encoding="utf-8")
    script = (root / "desktop_bridge/web/app.js").read_text(encoding="utf-8")
    for provider in ("claude", "codex"):
        assert f'id="settings-{provider}-account"' in html and f'id="settings-{provider}-status"' in html
        assert f'$("settings-{provider}-account").addEventListener' in script
    assert "工作空間" not in html  # workspaces are not a feature yet; no decorative switcher or label
    for wizard in ("packaging/windows/onboarding.js", "desktop_bridge/web/macos-onboarding.js"):
        text = (root / wizard).read_text(encoding="utf-8")
        assert "登入 Codex 裝置帳號" in text and "為這把 Key 登入 Codex" not in text
        assert "（選用）" not in text and "codex login" not in text  # Codex and Claude are equal sources


def test_cloudflare_authorization_and_worker_deploy_share_one_place():
    """D-60: one wizard step and the Settings card authorize Cloudflare and deploy the Worker."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    html = (root / "desktop_bridge/web/index.html").read_text(encoding="utf-8")
    assert '<h2>Cloudflare Worker</h2>' in html and 'id="cloudflare-worker-setup"' in html
    assert 'id="manual-connection" open' in html and 'id="pair-relay"' in html  # Manual setup still reachable.
    for wizard in ("packaging/windows/onboarding.js", "desktop_bridge/web/macos-onboarding.js"):
        text = (root / wizard).read_text(encoding="utf-8")
        assert "['插電與休眠','訂閱授權','Cloudflare Worker','Key 與交付']" in text
        assert text.count('data-ob-panel="') == 4 and "${cloudflareFields('ob')}" in text
        assert "授權 Cloudflare 並部署 Worker" in text and "Worker 入口" not in text
        for prefix in ("ob", "st"):
            assert "paintCloudflare('" + prefix + "', ob, busy)" in text
        assert "bindAny('st-login-cloudflare'" in text and "bindAny('st-deploy'" in text
        assert "Math.min(3, next)" in text and "step === 3" in text
