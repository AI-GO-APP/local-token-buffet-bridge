"""Synthetic per-key CLI profiles for provider unit tests.

Production refuses inference without the caller key's profile; unit tests that
build a spec by hand attach one explicitly instead of weakening that check.
"""
import atexit
import shutil
import tempfile

from desktop_bridge.key_profiles import KeyProfile

_ROOT = tempfile.mkdtemp(prefix='bridge-test-profiles-')
atexit.register(shutil.rmtree, _ROOT, True)


def isolated(spec, profile_id='a' * 32):
    spec.key_profile = KeyProfile(_ROOT, profile_id)
    return spec
