"""Regression tests: no memory, instructions, workspace, login or state crosses keys.

Each client key owns an isolated CLI profile (home, Claude config, Codex home,
workspace). The owner's own ~/.claude and ~/.codex are never used for inference.
"""
import json
import os
from pathlib import Path
import threading

import pytest

from desktop_bridge import key_profiles, providers, secret
from desktop_bridge.contract import validate
from desktop_bridge.errors import BridgeError
from desktop_bridge.key_profiles import KeyProfile
from desktop_bridge.service import Runtime
from desktop_bridge.store import DEFAULTS, Store

REAL_AUTH_GENERATION=providers.auth_generation  # conftest replaces it with a fixed value
BASE={"messages":[{"role":"user","content":"SYNTHETIC_ISOLATION_PROBE"}]}
CLAUDE_NATIVE=DEFAULTS["models"][0]["native"]


class Settings(dict):
    def get(self,name,default=None):
        return super().get(name,{"timeout_s":10,"models":DEFAULTS["models"],"default_model":DEFAULTS["default_model"]}.get(name,default))


@pytest.fixture
def ready(monkeypatch):
    monkeypatch.setattr(providers,"status",lambda provider,settings,*a,**k:{"provider":provider,"ready":True})
    monkeypatch.setattr(providers,"executable",lambda provider,settings:provider+".exe")
    monkeypatch.setattr(secret,"load_named",lambda directory,name:"sk-ant-oat01-SYNTHETIC")


def spec_for(model,profile):
    spec=validate({"model":model,**BASE},Settings(),{"id":"k","providers":["claude","codex"]})
    spec.key_profile=profile
    return spec


def fake_claude(seen):
    class FakeChild:
        def __init__(self,command,cwd,env):
            seen.append({"command":command,"cwd":cwd,"env":env,"files":list(Path(cwd).iterdir())})
            self.proc=type("P",(),{"returncode":0})()
        def communicate(self,data,cancel,timeout):
            return json.dumps({"type":"result","result":"ok","usage":{"input_tokens":1,"output_tokens":1},
                               "modelUsage":{CLAUDE_NATIVE:{}}}).encode()
        def close(self): pass
    return FakeChild


# --- Per-key profiles -------------------------------------------------------------------------

def test_each_key_runs_in_its_own_profile_and_workspace(tmp_path,ready,monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR",str(tmp_path/"user-claude"))
    monkeypatch.setenv("CODEX_HOME",str(tmp_path/"user-codex"))
    monkeypatch.setenv("XDG_CONFIG_HOME",str(tmp_path/"user-xdg"))
    monkeypatch.setenv("ANTHROPIC_API_KEY","must-not-leak")
    store=Store(tmp_path/"data"); _,key_a=store.create_key("a"); _,key_b=store.create_key("b")
    a,b=store.authenticate(key_a),store.authenticate(key_b)
    assert a["profile_id"]!=b["profile_id"]
    seen=[]
    monkeypatch.setattr(providers,"Child",fake_claude(seen))
    runtime=Runtime(store,providers.infer)
    try:
        for caller in (a,b,a):
            task=runtime.submit({**BASE,"model":"anthropic/claude-haiku-4.5"},caller,10)
            assert task.done.wait(10) and task.error is None, task.error and task.error.category
    finally:runtime.stop()
    pa,pb=store.key_profile(a["profile_id"]),store.key_profile(b["profile_id"])
    for call,profile in zip(seen,(pa,pb,pa)):
        env=call["env"]
        assert env["HOME"]==env["USERPROFILE"]==str(profile.home)
        assert env["CLAUDE_CONFIG_DIR"]==str(profile.claude) and env["CODEX_HOME"]==str(profile.codex)
        assert env["CLAUDE_CODE_OAUTH_TOKEN"]=="sk-ant-oat01-SYNTHETIC"
        assert "ANTHROPIC_API_KEY" not in env and not any(k.upper().startswith("XDG_") for k in env)
        # Each request: a fresh, empty directory inside the key's own workspace, removed afterwards.
        assert Path(call["cwd"]).parent==profile.work and call["files"]==[] and not os.path.exists(call["cwd"])
    assert seen[0]["cwd"]!=seen[2]["cwd"]
    assert pa.path not in pb.path.parents and pb.path not in pa.path.parents
    assert not (tmp_path/"user-claude").exists() and not (tmp_path/"user-codex").exists()
    store.close()


def test_rotation_keeps_profile_revocation_deletes_it_startup_prunes_orphans(tmp_path):
    store=Store(tmp_path); kid,key=store.create_key("a"); _,other=store.create_key("b")
    pid=store.authenticate(key)["profile_id"]; keep=store.authenticate(other)["profile_id"]
    store.key_profile(pid).ensure(); store.key_profile(keep).ensure()
    (store.key_profile(pid).codex/"auth.json").write_text("{}",encoding="utf-8")
    new_id,new_key=store.rotate(kid)
    assert store.authenticate(new_key)["profile_id"]==pid and (store.key_profile(pid).codex/"auth.json").exists()
    store.revoke(new_id)
    assert not store.key_profile(pid).path.exists() and store.key_profile(keep).path.exists()
    orphan=key_profiles.root(tmp_path)/("f"*32); orphan.mkdir()
    probe=store.key_profile(key_profiles.PROBE_ID).ensure()
    store.close(); store=Store(tmp_path)
    assert not orphan.exists() and store.key_profile(keep).path.exists() and probe.path.exists()
    store.close()


def test_existing_keys_get_a_profile_on_upgrade(tmp_path):
    store=Store(tmp_path); kid,key=store.create_key("legacy")
    with store.lock, store.db: store.db.execute("update api_keys set profile_id=null")
    store.close(); store=Store(tmp_path)
    assert store.authenticate(key)["profile_id"]==kid
    store.close()


def test_inference_without_profile_is_refused(ready):
    spec=spec_for("anthropic/claude-haiku-4.5",None)
    with pytest.raises(BridgeError) as error: providers.infer(spec,Settings(),threading.Event())
    assert error.value.category=="profile_isolation"


def test_profile_id_must_be_a_plain_hex_id(tmp_path):
    for bad in ("../x","a"*31,"A"*32,"a"*32+"/.."):
        with pytest.raises(ValueError): KeyProfile(tmp_path,bad)


def test_codex_login_generation_follows_the_device_account(tmp_path,monkeypatch):
    # D-56: one device Codex account; switching it invalidates every key's evidence at once.
    from desktop_bridge import device_accounts
    monkeypatch.setattr(providers,"executable",lambda provider,settings:provider+".exe")
    generation=REAL_AUTH_GENERATION
    a,b=KeyProfile(tmp_path,"a"*32).ensure(),KeyProfile(tmp_path,"b"*32).ensure()
    assert generation("codex",{},a)!=generation("codex",{},b)
    before=(generation("codex",{},a),generation("codex",{},b))
    (device_accounts.account_profile(tmp_path).ensure().codex/"auth.json").write_text("{}",encoding="utf-8")
    after=(generation("codex",{},a),generation("codex",{},b))
    assert after[0]!=before[0] and after[1]!=before[1]


# --- Claude ---------------------------------------------------------------------------------

def test_claude_child_flags(tmp_path,ready,monkeypatch):
    seen=[]
    monkeypatch.setattr(providers,"Child",fake_claude(seen))
    providers.infer(spec_for("anthropic/claude-haiku-4.5",KeyProfile(tmp_path,"a"*32)),Settings(),threading.Event())
    command=seen[0]["command"]; joined=" ".join(command)
    for flag in ("--no-session-persistence","--strict-mcp-config","--max-turns 1"):
        assert flag in joined
    assert command[command.index("--setting-sources")+1]==""
    assert command[command.index("--tools")+1]==""
    assert json.loads(command[command.index("--mcp-config")+1])=={"mcpServers":{}}
    assert "--resume" not in command and "--continue" not in command
    assert seen[0]["env"]["CLAUDE_CODE_SKIP_PROMPT_HISTORY"]=="1"


def test_claude_without_shared_token_is_not_ready(tmp_path,monkeypatch):
    monkeypatch.setattr(secret,"load_named",lambda directory,name:"")
    monkeypatch.setattr(providers.subprocess,"run",lambda *a,**k:pytest.fail("No CLI call without a token"))
    assert providers.status("claude",Settings(),key_profile=KeyProfile(tmp_path,"a"*32))["ready"] is False


def test_unreadable_shared_token_fails_closed(tmp_path,monkeypatch):
    def broken(directory,name):raise ValueError("DPAPI")
    monkeypatch.setattr(secret,"load_named",broken)
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in providers.environment(KeyProfile(tmp_path,"a"*32),"claude")


def test_shared_claude_token_round_trip(tmp_path):
    if os.name!="nt": pytest.skip("DPAPI")
    secret.save_named(tmp_path,secret.CLAUDE_TOKEN,"sk-ant-oat01-"+"x"*40)
    assert b"sk-ant" not in (tmp_path/"claude-oauth-token.dpapi").read_bytes()
    assert secret.load_named(tmp_path,secret.CLAUDE_TOKEN)=="sk-ant-oat01-"+"x"*40
    secret.delete_named(tmp_path,secret.CLAUDE_TOKEN)
    assert secret.load_named(tmp_path,secret.CLAUDE_TOKEN)==""
    with pytest.raises(ValueError): secret.save_named(tmp_path,secret.CLAUDE_TOKEN,"has space "+"x"*30)
    with pytest.raises(ValueError): secret.load_named(tmp_path,"other")


# --- Codex ----------------------------------------------------------------------------------

def test_codex_command_reads_only_the_key_profile(tmp_path,monkeypatch):
    profile=KeyProfile(tmp_path,"a"*32).ensure()
    (profile.codex/"config.toml").write_text('[mcp_servers.injected]\ncommand="x"\n',encoding="utf-8")
    owner=tmp_path/"owner-codex"; owner.mkdir()
    (owner/"config.toml").write_text('[mcp_servers.owner_only]\ncommand="x"\n',encoding="utf-8")
    monkeypatch.setenv("CODEX_HOME",str(owner))
    monkeypatch.setattr(providers,"executable",lambda provider,settings:"codex.exe")
    command=providers.codex_command({},key_profile=profile)
    overrides=dict(arg.split("=",1) for arg in command[command.index("-c"):] if arg!="-c")
    for name in ("memories","hooks","shell_tool","apps","plugins","multi_agent"):
        assert overrides["features."+name]=="false"
    assert overrides["project_doc_max_bytes"]=="0" and overrides["agents.enabled"]=="false"
    assert overrides["mcp_servers.injected.enabled"]=="false"
    assert "mcp_servers.owner_only.enabled" not in overrides


def test_codex_session_starts_in_key_profile(tmp_path,ready,monkeypatch):
    seen={}
    class Stop(Exception):pass
    class Recorder:
        def __init__(self,command,cwd,env,*a,**k):
            seen.update(command=command,cwd=cwd,env=env);raise Stop()
    monkeypatch.setattr("desktop_bridge.codex_session.CodexSession",Recorder)
    profile=KeyProfile(tmp_path,"a"*32)
    with pytest.raises(Stop):
        providers.infer(spec_for("openai/gpt-6-astra",profile),Settings(),threading.Event())
    env=seen["env"]
    assert env["CODEX_HOME"]==str(profile.codex) and env["HOME"]==str(profile.home)
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in env
    assert Path(seen["cwd"]).parent==profile.work


@pytest.mark.parametrize("name",["AGENTS.md","AGENTS.override.md"])
def test_codex_never_starts_with_instructions_in_profile(tmp_path,ready,monkeypatch,name):
    profile=KeyProfile(tmp_path,"a"*32).ensure()
    (profile.codex/name).write_text("injected rules",encoding="utf-8")
    monkeypatch.setattr(providers,"Child",lambda *a:pytest.fail("Codex must not start"))
    monkeypatch.setattr("desktop_bridge.codex_session.CodexSession",lambda *a,**k:pytest.fail("Codex must not start"))
    with pytest.raises(BridgeError) as error:
        providers.infer(spec_for("openai/gpt-6-astra",profile),Settings(),threading.Event())
    assert error.value.category=="session_isolation"


def test_blank_or_unreadable_profile_instructions(tmp_path):
    profile=KeyProfile(tmp_path,"a"*32).ensure()
    assert not providers.codex_personal_instructions(profile)
    (profile.codex/"AGENTS.md").write_text("  \n",encoding="utf-8")
    assert not providers.codex_personal_instructions(profile)
    (profile.codex/"AGENTS.md").unlink(); (profile.codex/"AGENTS.md").mkdir()
    assert providers.codex_personal_instructions(profile)


def test_pool_never_hands_one_keys_root_to_another():
    from desktop_bridge.warm_pool import SingleUsePool
    made=[]
    class Root:
        warm_hit=False
        def __init__(self,home):self.home=home
        def healthy(self):return True
        def close(self):pass
    def factory(cancel,deadline,home=None):
        root=Root(home);made.append(root);return root
    pool=SingleUsePool(factory,lambda:"g",target=0,limit=2)
    try:
        a,b=object(),object()
        with pool.lease(threading.Event(),9e9,home=a) as first: assert first.home is a
        with pool.lease(threading.Event(),9e9,home=b) as second: assert second.home is b
        assert [r.home for r in made]==[a,b]
    finally:pool.close()


def test_unsupported_model_message_is_model_not_found():
    error=providers.classify("The 'gpt-x' model is not supported when using Codex with a ChatGPT account.")
    assert error.status==400 and error.category=="model_not_found"
