"""Closing a child whose group exits at the same moment (macOS reports EPERM for an unreaped group)."""
import os
import subprocess
import sys

import pytest

from desktop_bridge.process import Child

pytestmark = pytest.mark.skipif(os.name == 'nt', reason='POSIX process groups')


def denied(*_):
    raise PermissionError(1, 'Operation not permitted')


def test_group_that_just_exited_closes_quietly(tmp_path, monkeypatch):
    child = Child([sys.executable, '-c', 'pass'], tmp_path, None)
    assert child.proc.stdout.read() == b''  # EOF: it is exiting, and nobody has reaped it.
    # The race: poll() said "running" just before the exit became visible.
    monkeypatch.setattr(child.proc, 'poll', lambda: None)
    monkeypatch.setattr(os, 'killpg', denied)
    child.close()
    assert child.proc.returncode == 0 and child.proc.stdout.closed


def test_running_child_is_still_ended_when_the_group_signal_is_denied(tmp_path, monkeypatch):
    child = Child([sys.executable, '-c', 'import time;time.sleep(60)'], tmp_path, None)
    wait = child.proc.wait
    first = []
    def fast(timeout=None):
        if not first:
            first.append(1)
            raise subprocess.TimeoutExpired('synthetic', timeout)
        return wait(timeout)
    monkeypatch.setattr(child.proc, 'wait', fast)
    monkeypatch.setattr(os, 'killpg', denied)
    child.close()
    assert child.proc.returncode == -9
