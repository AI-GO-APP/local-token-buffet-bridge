"""Initialize-only Codex resources; no caller data enters a resident CLI."""
import tempfile
import time

from . import providers
from .codex_session import CodexSession
from .errors import BridgeError


class CodexResource:
    warm_hit = False

    def __init__(self, settings, cancel, deadline, *, profile='standard', home=None):
        # `home` is the owning key's CLI profile: its CODEX_HOME, login and workspace.
        if home is None:
            raise BridgeError(503, 'profile_isolation', '找不到這把 key 的隔離設定目錄，未啟動 CLI。')
        began = time.monotonic()
        self.directory = tempfile.TemporaryDirectory(prefix='req-', dir=str(home.ensure().work))
        self.cwd = self.directory.name
        self.session = None
        try:
            command = (providers.codex_command(settings,profile=profile,cancel=cancel,key_profile=home) if profile != 'standard'
                       else providers.codex_command(settings,key_profile=home))
            self.session = CodexSession(command, self.cwd,
                providers.environment(home, 'codex', settings), cancel, max(.001, deadline - time.monotonic()),
                generation=providers.auth_generation('codex', settings, home),profile=profile)
            self.handshake_seconds = time.monotonic() - began
        except BaseException:
            self.directory.cleanup()
            raise

    def healthy(self):
        return self.session.healthy()

    def prepare(self, cancel, deadline):
        # The pool must own this root before a policy check can fail.
        self.session.verify_profile(cancel, deadline)

    def close(self):
        try:
            if self.session:
                self.session.close()
        finally:
            self.directory.cleanup()
