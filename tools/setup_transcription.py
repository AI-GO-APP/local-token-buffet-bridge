"""Install, check or remove the optional transcription component of one Bridge profile (D-63).

    python tools/setup_transcription.py --data-dir <profile>            install
    python tools/setup_transcription.py --data-dir <profile> --check    verify without changes
    python tools/setup_transcription.py --data-dir <profile> --remove   uninstall

Run with Python 3.12 or 3.13. Needs about 4 GB of disk. Every package and model is pinned by
SHA-256. component.json is written last, so Bridge never sees a half-finished install.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / 'packaging/transcription/requirements-lock.txt'
WHISPER = 'https://huggingface.co/Systran/faster-whisper-large-v3/resolve/edaa852ec7e145841d8ffdb056a99866b5f0a478/'
WHISPER_FILES = {
    'config.json': 'a9306624f5ec14270a014b647e5c316b6e03a662c369758d1b90697a7b0655b9',
    'preprocessor_config.json': '7ccc62c6f2765af1f3b46c00c9b5894426835a05021c8b9c01eecb6dfb542711',
    'tokenizer.json': '6d8cbd7cd0d8d5815e478dac67b85a26bbe77c1f5e0c6d76d1ce2abc0e5f21ca',
    'vocabulary.json': 'c69260f2ab26d659b7c398f9a2b2b48ed0df16c3b47d7326782fd9cba71690c1',
    'model.bin': '69f74147e3334731bc3a76048724833325d2ec74642fb52620eda87352e3d4f1'}
DIARIZER = ('https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-segmentation-models/'
            'sherpa-onnx-nemotron-3-diarization-int8-2026-12-21.tar.bz2',
            'cbc655c4bead88b20d4b229b84db6084631a1699170d3c8c5ea38bfa3e5ccf53')
DIARIZER_FILE = ('nemotron-3-diarization.int8.onnx', 'f8080df07a3d4f9410cca87d2af09f07d0d71eb293665a7913ae13a262af3040')
# Loads the model and runs the encoder once on silence, which is what fails when a GPU library is missing.
SELF_TEST = '''
import sys, numpy, av, onnxruntime, opencc
from faster_whisper import WhisperModel
model = WhisperModel(sys.argv[1], device=sys.argv[2], compute_type=sys.argv[3], local_files_only=True)
model.encode(numpy.zeros((model.feature_extractor.mel_filters.shape[0], 3000), numpy.float32))
onnxruntime.InferenceSession(sys.argv[4], providers=['CPUExecutionProvider'])
print('ok', flush=True)
import os; os._exit(0)
'''


def digest(path):
    value = hashlib.sha256()
    with open(path, 'rb') as source:
        while part := source.read(1 << 20): value.update(part)
    return value.hexdigest()


def download(url, target, expected):
    if target.is_file() and digest(target) == expected: return
    partial = target.with_name(target.name + '.partial')
    print('下載', target.name, flush=True)
    with urllib.request.urlopen(url, timeout=60) as response, open(partial, 'wb') as out:
        shutil.copyfileobj(response, out, 1 << 20)
    if digest(partial) != expected:
        partial.unlink(); raise SystemExit(f'{target.name} 的 SHA-256 不符，已刪除；沒有安裝任何元件。')
    os.replace(partial, target)


def reuse(folder, target, expected):
    """Hard-link a file the owner already has, after checking it, instead of downloading 3 GB again."""
    source = Path(folder).resolve() / target.name
    if target.is_file() or not source.is_file() or digest(source) != expected: return
    try: os.link(source.resolve(), target)
    except OSError: shutil.copyfile(source, target)


def interpreter(runtime):
    return runtime / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')


def self_test(python, whisper, device, compute, diarizer):
    result = subprocess.run([str(python), '-I', '-c', SELF_TEST, str(whisper), device, compute, str(diarizer)],
                            capture_output=True, text=True, timeout=300)
    return result.stdout.strip().endswith('ok')


def install(root, args):
    if not (3, 12) <= sys.version_info[:2] <= (3, 13): raise SystemExit('請用 Python 3.12 或 3.13 執行。')
    models = root / 'models'; whisper = models / 'faster-whisper-large-v3'; whisper.mkdir(parents=True, exist_ok=True)
    for name, expected in WHISPER_FILES.items():
        if args.reuse_whisper: reuse(args.reuse_whisper, whisper / name, expected)
        download(WHISPER + name, whisper / name, expected)
    diarizer = models / DIARIZER_FILE[0]
    if not diarizer.is_file() or digest(diarizer) != DIARIZER_FILE[1]:
        archive = models / 'diarizer.tar.bz2'; download(DIARIZER[0], archive, DIARIZER[1])
        with tarfile.open(archive) as bundle:
            member = next(m for m in bundle if m.isfile() and Path(m.name).name == DIARIZER_FILE[0])
            diarizer.write_bytes(bundle.extractfile(member).read())
        archive.unlink()
        if digest(diarizer) != DIARIZER_FILE[1]: raise SystemExit('語者模型內容不符，沒有安裝。')
    runtime = root / ('runtime-' + digest(LOCK)[:12]); python = interpreter(runtime)
    if not (runtime / 'complete').is_file():
        print('安裝執行環境', flush=True)
        subprocess.run([sys.executable, '-m', 'venv', '--clear', str(runtime)], check=True)
        subprocess.run([str(python), '-m', 'pip', 'install', '--quiet', '--disable-pip-version-check',
                        '--require-hashes', '-r', str(LOCK)], check=True)
        (runtime / 'complete').touch()
    choices = [('cuda', 'int8_float16'), ('cpu', 'int8')]
    if args.device != 'auto': choices = [item for item in choices if item[0] == args.device]
    for device, compute in choices:
        print('自我測試', device, flush=True)
        if self_test(python, whisper, device, compute, diarizer): break
    else: raise SystemExit('轉錄引擎自我測試失敗，沒有啟用元件。')
    value = {'schema': 1, 'python': python.relative_to(root).as_posix(), 'whisper': whisper.relative_to(root).as_posix(),
             'diarizer': diarizer.relative_to(root).as_posix(), 'device': device, 'compute_type': compute}
    staged = root / 'component.json.new'; staged.write_text(json.dumps(value, indent=1), encoding='utf-8')
    os.replace(staged, root / 'component.json')
    for old in root.glob('runtime-*'):
        if old != runtime: shutil.rmtree(old, ignore_errors=True)
    print('完成：', device, compute, flush=True)
    if device == 'cpu': print('沒有可用的 NVIDIA 顯示卡，轉錄會比錄音長度慢，只適合短音檔。', flush=True)


def check(root):
    try: value = json.loads((root / 'component.json').read_text(encoding='utf-8'))
    except (OSError, ValueError): raise SystemExit('尚未安裝轉錄元件。')
    whisper, diarizer = root / value['whisper'], root / value['diarizer']
    bad = [name for name, expected in WHISPER_FILES.items() if not (whisper / name).is_file() or digest(whisper / name) != expected]
    if not diarizer.is_file() or digest(diarizer) != DIARIZER_FILE[1]: bad.append(DIARIZER_FILE[0])
    if bad: raise SystemExit('檔案不符：' + '、'.join(bad))
    if not self_test(root / value['python'], whisper, value['device'], value['compute_type'], diarizer): raise SystemExit('自我測試失敗。')
    print('轉錄元件正常：', value['device'], value['compute_type'])


def main():
    if isinstance(sys.stdout, io.TextIOWrapper): sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--data-dir', required=True, type=Path)
    parser.add_argument('--device', choices=('auto', 'cuda', 'cpu'), default='auto')
    parser.add_argument('--reuse-whisper', type=Path, help='已有的 faster-whisper-large-v3 資料夾；雜湊相符才沿用')
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--check', action='store_true'); action.add_argument('--remove', action='store_true')
    args = parser.parse_args()
    if not (args.data_dir / 'bridge.sqlite').is_file(): raise SystemExit('這個資料夾不是 Bridge 的 profile。')
    root = args.data_dir.resolve() / 'transcription'
    if args.check: return check(root)
    if args.remove:
        (root / 'component.json').unlink(missing_ok=True)  # Bridge stops accepting work first.
        shutil.rmtree(root, ignore_errors=True); print('已移除轉錄元件。'); return
    install(root, args)


if __name__ == '__main__':
    main()
