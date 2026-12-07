"""Windows-only bundle identity. Never selects a provider account or a Mac profile."""
import json
import os
from pathlib import Path
import sys


def config():
    path = Path(getattr(sys, '_MEIPASS', Path(__file__).parent)) / 'windows-release.json'
    if not path.is_file():
        raise ValueError('Windows release configuration is missing.')
    return json.loads(path.read_text(encoding='utf-8'))


def profile(cfg, explicit=None):
    def checked(path):
        selected = Path(path).resolve()
        if getattr(sys, 'frozen', False):
            install_root = Path(sys.executable).resolve().parent.parent
            if (install_root / 'Update.exe').is_file() and selected.is_relative_to(install_root):
                raise ValueError('Keep the device profile outside the replaceable/uninstallable application directory.')
        return selected
    if explicit:
        return checked(explicit)
    if getattr(sys, 'frozen', False):
        installed, kept = binding_paths(cfg)
        for binding in (installed, kept):
            if not binding.is_file():
                continue
            value = json.loads(binding.read_text(encoding='utf-8'))
            if value['pack_id'] != cfg['pack_id']:
                raise ValueError('Profile binding belongs to another installer.')
            selected = checked(value['data_dir'])
            # Setup run over an existing install replaces the install root and drops the
            # binding there; the copy kept outside it restores the same profile (never a new one).
            for other in (installed, kept):
                if other != binding and not other.is_file():
                    try: atomic_json(other, value)
                    except OSError: pass
            return selected
    if cfg['local_probe']:
        if cfg.get('probe_data_dir'):
            return checked(cfg['probe_data_dir'])
        return Path(os.environ['LOCALAPPDATA']) / 'AIGO LLM Bridge Probes' / cfg['pack_id'] / 'data'
    from .paths import default_directory
    return default_directory().resolve()


def binding_paths(cfg):
    """The installed profile binding, and its copy kept outside the replaceable install root."""
    installed = Path(sys.executable).resolve().parent.parent / 'windows-profile.json'
    local = Path(os.environ.get('LOCALAPPDATA') or Path.home())
    return installed, local / 'AIGO LLM Bridge' / 'bindings' / (cfg['pack_id'] + '.json')


def stable_entry(name='AIGO-LLM-Bridge.exe'):
    current = Path(sys.executable).resolve().parent
    root = current.parent
    if current.name.lower() == 'current' and (root / 'Update.exe').is_file():
        stub = root / name
        if stub.is_file():
            return stub
    return current / name


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, sort_keys=True), encoding='utf-8')
    os.replace(temporary, path)
