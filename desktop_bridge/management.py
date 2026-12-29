"""Loopback-only management plane, separate from the inference/relay API."""
from __future__ import annotations

import csv
import io
import json
import os
from pathlib import Path
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from . import __version__, claude_setup, device_accounts, providers, secret
from .key_profiles import PROBE_ID
from .store import LOG_COLUMNS,keep_default


def auth_status(store):
    """Device-level accounts (D-56), each checked from a scratch key profile, exactly as a key's
    CLI child sees them: Claude via the setup-token, Codex via the device Codex account.

    Never reads the owner's own CLI login; that is not what inference uses.
    """
    probe = store.key_profile(PROBE_ID)
    values = {"claude": providers.status("claude", store, key_profile=probe),
              "codex": providers.status("codex", store, key_profile=probe)}
    values["codex"]["mode"] = device_accounts.mode(store.directory)
    return values


def claude_token_set(store):
    try: return bool(secret.load_named(store.directory, secret.CLAUDE_TOKEN))
    except (OSError, ValueError): return False


def codex_token(value):
    """A ChatGPT personal access token: ``at-`` and printable ASCII only. Never logged or echoed."""
    if not isinstance(value, str): raise ValueError()
    value = value.strip()
    low, high = secret.LENGTHS[secret.CODEX_TOKEN]
    if not value.startswith(device_accounts.TOKEN_PREFIX) or not low <= len(value) <= high: raise ValueError()
    if not all(33 <= ord(c) <= 126 for c in value): raise ValueError()
    return value
from .tunnel import Tunnel
from .contract import POLICIES
from .connection_test import probe
from .handoff import integration
from .public_endpoint import PublicEndpoint
from .windows import startup_enabled, set_startup


class ManagementServer:
    def __init__(self, store, runtime, api, relay=None, on_shutdown=None, preview=False):
        self.store, self.runtime, self.api, self.relay = store, runtime, api, relay
        self.on_shutdown = on_shutdown or (lambda: None)
        self.preview = preview
        self.tunnel = Tunnel()
        self.token = secrets.token_urlsafe(32)
        self.auth = {}
        self.auth_checking = False
        self.auth_lock = threading.Lock()
        self.mutation_lock = threading.Lock()
        self.test_lock = threading.Lock()
        self.public_endpoint = PublicEndpoint(store)
        self.public_check_lock = threading.Lock()
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_): pass

            def reply(self, status, value, content_type="application/json; charset=utf-8"):
                raw = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False).encode()
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
                self.send_header("Connection", "close")
                self.end_headers()
                self.close_connection = True
                try: self.wfile.write(raw)
                except (BrokenPipeError, ConnectionResetError): pass

            def do_GET(self): self.dispatch(False)
            def do_POST(self): self.dispatch(True)

            def dispatch(self, post):
                # Host validation also blocks DNS rebinding. No CORS is exposed.
                if self.headers.get("Host") != f"127.0.0.1:{owner.port}":
                    return self.reply(403, {"error": "管理台僅允許本機存取。"})
                origin = self.headers.get("Origin")
                if origin and origin != owner.origin:
                    return self.reply(403, {"error": "不允許跨來源管理操作。"})
                path = urlsplit(self.path).path
                if not post:
                    asset = owner.asset(path)
                    if asset is not None:
                        raw, mime = asset
                        return self.reply(200, raw, mime)
                supplied = self.headers.get("Authorization", "")
                if not secrets.compare_digest(supplied.encode(), ("Bearer " + owner.token).encode()):
                    return self.reply(401, {"error": "管理連線已失效，請從 Bridge 捷徑重新開啟。"})
                try:
                    query = parse_qs(urlsplit(self.path).query)
                    if not post:
                        if path == "/manage/state": return self.reply(200, owner.state())
                        if path == "/manage/handoff": return self.reply(200, integration(owner.store,query.get('model',[None])[0],public_status=owner.public_endpoint.snapshot(),catalog=getattr(owner.runtime,'models',None)))
                        if path == "/manage/logs":
                            return self.reply(200, {"logs": owner.logs(query)})
                        if path == "/manage/export":
                            stream = io.StringIO(newline="")
                            writer = csv.DictWriter(stream, fieldnames=LOG_COLUMNS)
                            writer.writeheader()
                            # Prevent spreadsheet formulas in user-defined model slugs.
                            for row in owner.logs(query, limit=10000):
                                writer.writerow({k: ("'" + v if isinstance(v, str) and v.startswith(("=", "+", "-", "@")) else v) for k, v in row.items()})
                            return self.reply(200, stream.getvalue().encode("utf-8-sig"), "text/csv; charset=utf-8")
                    else:
                        if self.headers.get("Transfer-Encoding"):
                            raise ValueError("不支援此傳輸格式。")
                        length = int(self.headers.get("Content-Length", "0"))
                        if not 0 < length <= 65536: raise ValueError("管理請求大小無效。")
                        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                            raise ValueError("請使用 JSON。")
                        self.connection.settimeout(5)
                        raw = self.rfile.read(length)
                        if len(raw) != length: raise ValueError("請求不完整。")
                        data = json.loads(raw)
                        if not isinstance(data, dict): raise ValueError("請求格式無效。")
                        if path == "/manage/test-connection":
                            return self.reply(200, owner.test_connection(data))
                        if path == "/manage/check-public":
                            if data or not owner.public_check_lock.acquire(blocking=False): raise ValueError()
                            try: return self.reply(200, owner.public_endpoint.check())
                            finally: owner.public_check_lock.release()
                        with owner.mutation_lock:
                            result = owner.action(path, data)
                        return self.reply(200, result)
                    self.reply(404, {"error": "找不到管理端點。"})
                except (ValueError, TypeError, KeyError, UnicodeError):
                    self.reply(400, {"error": "資料無效，請確認名稱、模型、HTTPS 網址與數值範圍；Relay 需先完成裝置配對。"})
                except OSError:
                    self.reply(400, {"error": "操作未完成，請檢查本機權限與執行設定。"})
                except Exception:
                    self.reply(500, {"error": "管理操作未完成，請重新整理後再試。"})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_port
        self.origin = f"http://127.0.0.1:{self.port}"
        self.url = self.origin + "/#session=" + self.token
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True, name="bridge-management")

    def asset(self, path):
        names = {'/': ('index.html', 'text/html'), '/platform.js': ('platform.js', 'text/javascript'),
                 '/app.js': ('app.js', 'text/javascript'), '/integration.js': ('integration.js', 'text/javascript'),
                 '/style.css': ('style.css', 'text/css')}
        if path in names:
            name, mime = names[path]
            return (Path(__file__).parent / 'web' / name).read_bytes(), mime + '; charset=utf-8'

    def start(self):
        self.thread.start()
        self.refresh_auth()
        if self.store.get("tunnel_name") and self.store.get("public_url"):
            try: self.tunnel.start(self.store.get("tunnel_name"))
            except ValueError: pass

    def stop(self):
        self.tunnel.stop()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def refresh_auth(self):
        with self.auth_lock:
            if self.auth_checking: return
            self.auth_checking = True
        def check():
            try:
                values = auth_status(self.store)
                with self.auth_lock: self.auth = values
                # D-59: a recheck (or a saved login/token) also re-reads the account model lists and prices.
                models = getattr(self.runtime, "models", None)
                if hasattr(models, "refresh"): models.refresh(getattr(self.runtime, "pricing", None))
            finally:
                with self.auth_lock: self.auth_checking = False
        threading.Thread(target=check, daemon=True, name="bridge-auth-status").start()

    def state(self):
        settings = {k: self.store.get(k) for k in ("public_url", "tunnel_name", "port", "retention_days", "timeout_s", "inference_workers", "inference_pending", "inference_resident", "claude_path", "codex_path", "models", "relay_enabled", "default_fallbacks")}
        with self.store.lock:
            counts = dict(self.store.db.execute("select status,count(*) from requests group by status"))
        keys = self.store.keys()
        with self.auth_lock:
            auth = {p: {"ready": bool(s.get("ready")), **({"mode": s["mode"]} if "mode" in s else {})}
                    for p, s in self.auth.items()}
            checking = self.auth_checking
        auth.setdefault("claude", {})["token_set"] = claude_token_set(self.store)
        codex = auth.setdefault("codex", {})
        codex["token_set"] = bool(device_accounts.access_token(self.store.directory))
        codex["login_set"] = (device_accounts.account_profile(self.store.directory).codex/"auth.json").is_file()
        return {"version": __version__, "preview": self.preview, **self.runtime.capacity(), "accepting": self.store.get("accepting"), "settings": settings,
                "endpoint": (settings["public_url"] or f"http://127.0.0.1:{self.api.port}") + "/api/v1",
                "local_port": self.api.port, "startup": startup_enabled(self.store.directory), "keys": keys,
                "counts": counts, "auth": auth, "auth_checking": checking,
                "public_endpoint": self.public_endpoint.snapshot(),
                "tunnel": self.tunnel.state, "relay": self.relay.state if self.relay else "未啟用",
                "logs": self.store.logs(limit=6), "usable_models": self.usable_models()}

    def usable_models(self):
        """D-59: model IDs the device accounts can use, from the cached lists only; None if unknown."""
        catalog = getattr(self.runtime, "models", None)
        try: models = catalog.cached_account_models() if hasattr(catalog, "cached_account_models") else None
        except Exception: return None
        return None if models is None else [m["id"] for m in models]

    def logs(self, query, limit=500):
        return self.store.logs(query.get("status", [""])[0], query.get("provider", [""])[0], limit=limit)

    def test_connection(self, data):
        # Network waits must not hold the management mutation lock.
        provider, model, key = data.get('provider'), data.get('model'), data.get('key')
        protocol = data.get('protocol', 'chat')
        if protocol not in {'chat', 'decisions'}: raise ValueError()
        if provider not in {'claude', 'codex'} or not isinstance(model, str): raise ValueError()
        if not isinstance(key, str) or not key.strip() or len(key) > 256: raise ValueError()
        key = key.strip()
        with self.mutation_lock:
            endpoint = (self.store.get('public_url') or f'http://127.0.0.1:{self.api.port}') + '/api/v1'
            if data.get('endpoint') != endpoint: raise ValueError()
            if not any(m['id'] == model and m['provider'] == provider for m in self.store.get('models')): raise ValueError()
        result = {'provider': provider, 'model': model, 'endpoint': endpoint, 'success': False,
                  'elapsed_ms': 0, 'http_status': None}
        identity = self.store.authenticate(key)
        if not identity:
            return {**result, 'code': 'invalid_key', 'message': 'Key 無效或已撤銷；未送出測試請求。'}
        if provider not in identity['providers']:
            return {**result, 'code': 'scope_denied', 'message': '這把 Key 未開放此模型來源；未送出測試請求。'}
        if not self.test_lock.acquire(blocking=False):
            return {**result, 'code': 'busy', 'message': '另一個連線測試仍在執行，請稍後再試。'}
        try:
            value = probe(endpoint, model, key) if protocol == 'chat' else probe(endpoint, model, key, protocol)
            self.public_endpoint.observe(endpoint, model, protocol, value)
            return {**result, **value, 'protocol': protocol}
        finally: self.test_lock.release()

    def action(self, path, data):
        if path == "/manage/accepting":
            if type(data.get("accepting")) is not bool: raise ValueError()
            self.store.set("accepting", data["accepting"])
        elif path == "/manage/auth": self.refresh_auth()
        elif path == "/manage/keys/create":
            allowed = data.get("providers", ["claude", "codex"])
            if not isinstance(allowed, list) or not all(isinstance(p, str) for p in allowed): raise ValueError()
            kid, key = self.store.create_key(data["label"], allowed, int(data.get("rpm", 600)))
            # "token" is the pre-glossary name of the same Key, kept for older clients.
            return {"id": kid, "key": key, "token": key}
        elif path in {"/manage/keys/revoke", "/manage/keys/rotate"}:
            kid = data["id"]
            if not any(k["id"] == kid and not k["revoked_ts"] for k in self.store.keys()): raise ValueError()
            if path.endswith("rotate"):
                new_id, key = self.store.rotate(kid)
                self.runtime.cancel_key(kid)
                return {"id": new_id, "key": key, "token": key}
            self.store.revoke(kid)
            self.runtime.cancel_key(kid)
        elif path == "/manage/claude-token":
            # The owner pastes their own `claude setup-token` output; stored with DPAPI/Keychain only.
            if data.get("clear") is True and set(data) == {"clear"}: secret.delete_named(self.store.directory, secret.CLAUDE_TOKEN)
            elif isinstance(data.get("token"), str) and set(data) == {"token"}:
                secret.save_named(self.store.directory, secret.CLAUDE_TOKEN, data["token"].strip())
            else: raise ValueError()
            self.refresh_auth()
        elif path == "/manage/claude-login":
            # D-57: official `claude setup-token`; on Windows the printed token is saved automatically.
            if data: raise ValueError()
            running = getattr(self, "claude_setup_process", None)
            if not (running and running.poll() is None): self.claude_setup_process = claude_setup.open_setup(self.store)
        elif path == "/manage/codex-login":
            # D-56: one device Codex account for every key; the owner signs in in a new console.
            if data: raise ValueError()
            providers.open_codex_login(self.store, device_accounts.account_profile(self.store.directory))
        elif path == "/manage/codex-token":
            # Plan B: a ChatGPT personal access token, stored with DPAPI/Keychain only.
            if data.get("clear") is True and set(data) == {"clear"}: secret.delete_named(self.store.directory, secret.CODEX_TOKEN)
            elif set(data) == {"token"}: secret.save_named(self.store.directory, secret.CODEX_TOKEN, codex_token(data["token"]))
            else: raise ValueError()
            self.refresh_auth()
        elif path == "/manage/codex-logout":
            if data: raise ValueError()
            providers.codex_logout(self.store, self.store.directory)
            self.refresh_auth()
        elif path == "/manage/logs/clear": self.store.prune(all_finished=True)
        elif path == "/manage/settings": self.save_settings(data)
        elif path == "/manage/pair":
            if not isinstance(data.get("key"), str): raise ValueError()
            secret.save(self.store.directory, data["key"])
        elif path == "/manage/tunnel/start": self.tunnel.start(self.store.get("tunnel_name"))
        elif path == "/manage/tunnel/stop": self.tunnel.stop()
        elif path == "/manage/shutdown": self.on_shutdown()
        else: raise ValueError()
        return {"ok": True}

    def save_settings(self, data):
        capacity_fields={'inference_workers','inference_pending'}
        if set(data) in (capacity_fields,capacity_fields|{'inference_resident'}):
            # Dedicated narrow API; the six-page settings form remains unchanged.
            self.runtime.configure_capacity(data['inference_workers'],data['inference_pending'],data.get('inference_resident'))
            return
        if set(data)=={'parameter_policy'}:
            # Dedicated narrow API (D-51); takes effect on the next request, no restart.
            if data['parameter_policy'] not in POLICIES: raise ValueError()
            with self.store.lock, self.store.db:
                self.store.db.execute("insert or replace into settings values (?,?)",('parameter_policy',json.dumps(data['parameter_policy'])))
            return
        if set(data)=={'default_fallbacks'}:
            # Dedicated narrow API (D-66); takes effect on the next request, no restart.
            chosen=data['default_fallbacks'];known={m['id'] for m in self.store.get('models')}|{''}
            if (not isinstance(chosen,dict) or set(chosen)!={'claude','codex'}
                    or any(not isinstance(v,str) or v not in known for v in chosen.values())):raise ValueError()
            self.store.set('default_fallbacks',chosen)
            return
        for name in (capacity_fields|{'inference_resident'})&set(data):
            if type(data[name]) is not int or data[name]!=self.store.get(name):
                raise ValueError('Supply both capacity settings in a dedicated paused/idle request.')
        names = ("public_url", "tunnel_name", "claude_path", "codex_path")
        values = {}
        for name in names:
            if not isinstance(data.get(name), str): raise ValueError()
            values[name] = data[name].strip()
        for name, low, high in (("port", 1024, 65535), ("retention_days", 1, 365), ("timeout_s", 10, 1800)):
            values[name] = int(data[name])
            if not low <= values[name] <= high: raise ValueError()
        if values["public_url"]:
            url = urlsplit(values["public_url"])
            _ = url.port  # Reject malformed ports before persisting values.
            if url.scheme != "https" or not url.hostname or url.path not in {"", "/"} or url.query or url.fragment or url.username or url.password:
                raise ValueError()
            values["public_url"] = values["public_url"].rstrip("/")
        models = data.get("models")
        if not isinstance(models, list) or not 1 <= len(models) <= 100: raise ValueError()
        clean = []
        for m in models:
            if not isinstance(m, dict) or m.get("provider") not in {"claude", "codex"}: raise ValueError()
            if not isinstance(m.get("id"), str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_./:-]{0,120}", m["id"]): raise ValueError()
            if not isinstance(m.get("native"), str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,100}", m["native"]): raise ValueError()
            clean.append({k: m[k] for k in ("id", "provider", "native")})
        if len({m["id"] for m in clean}) != len(clean): raise ValueError()
        if type(data.get("startup")) is not bool or type(data.get("relay_enabled")) is not bool: raise ValueError()
        if data["relay_enabled"] and (not values["public_url"] or not secret.load(self.store.directory)): raise ValueError()
        registered={m['id'] for m in clean}
        values['default_fallbacks']={p:m if m in registered else '' for p,m in self.store.get('default_fallbacks').items()}
        values.update(models=clean, default_model=keep_default(clean,self.store.get('default_model')), relay_enabled=data["relay_enabled"])
        old_url, old_relay = self.store.get("public_url"), self.store.get("relay_enabled")
        if data["startup"] != startup_enabled(self.store.directory): set_startup(data["startup"], self.store.directory)
        with self.store.lock, self.store.db:
            self.store.db.executemany("insert or replace into settings values (?,?)", [(k, json.dumps(v)) for k, v in values.items()])
        self.store.prune()
        if self.relay and (old_relay != values["relay_enabled"] or old_url != values["public_url"]):
            self.relay.stop()
            if values["relay_enabled"]: self.relay.start()
