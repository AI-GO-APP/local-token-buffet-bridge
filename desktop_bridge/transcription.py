"""Speech-to-text with speakers, OpenRouter wire format, on this computer's GPU (D-63).

The engine is an optional component installed next to the profile by
tools/setup_transcription.py. Bridge owns the contract, the queue and the lifetime of one
disposable worker process per request; no media or text is written to disk or logged.
"""
import base64
import binascii
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import re
import sys

from .errors import BridgeError
from .process import Child

MODEL = 'local/whisper-large-v3-diarized'
PROVIDER = 'local'
PATHS = {'/api/v1/audio/transcriptions', '/v1/audio/transcriptions'}
# One GPU: requests run one at a time. The rest wait in RAM, so their number is bounded.
MAX_PENDING = 8
MAX_SECONDS = 3 * 3600
# About 13x real time on the reference GPU; longer audio cannot finish inside one 90 s round trip.
MAX_SYNC_SECONDS = 10 * 60
TIMEOUT_SECONDS = 3600
FORMAT = re.compile(r'[a-zA-Z0-9][a-zA-Z0-9+._-]{0,15}')
LANGUAGE = re.compile(r'[a-z]{2,3}')
IGNORED = ('user', 'session_id', 'trace', 'provider')
KNOWN = {'model', 'input_audio', 'language', 'prompt', 'temperature', 'response_format', 'timestamp_granularities',
         'diarize', 'keyterms', *IGNORED}
ERRORS = {
    'invalid_audio': (400, 'invalid_request', '無法解碼這段音訊；請確認 input_audio 的內容與格式。', 'input_audio'),
    'no_audio': (400, 'invalid_request', '檔案裡沒有聲音軌。', 'input_audio'),
    'too_long': (413, 'request_too_large', '音訊長度超過單次上限；超過 10 分鐘請改用 /bridge/v1/jobs，最長 3 小時。', 'input_audio'),
    'gpu': (503, 'transcription_unavailable', '顯示卡目前無法執行轉錄（記憶體不足或驅動問題），請稍後再試。', None),
    'component': (503, 'transcription_unavailable', '轉錄元件版本不符，請在這台電腦重新安裝轉錄元件。', None),
}


@dataclass
class TranscriptionSpec:
    audio: bytes
    header: dict
    verbose: bool


def is_body(body):
    """/bridge/v1/jobs tells request kinds apart by shape; chat and Decisions never carry input_audio."""
    return isinstance(body, dict) and 'input_audio' in body


def invalid(parameter, message):
    raise BridgeError(400, 'invalid_request', message, parameter)


def validate(body, synchronous=True):
    if not isinstance(body, dict): raise BridgeError(400, 'invalid_request', 'Request body 必須是 JSON object。')
    if set(body) - KNOWN:
        raise BridgeError(400, 'unsupported_parameter', '轉錄端點不支援這個參數，請移除後重試。', 'unknown_field')
    if body.get('model') != MODEL:
        raise BridgeError(404, 'model_not_found', f'轉錄端點目前只提供 {MODEL}。', 'model')
    source = body.get('input_audio')
    if not isinstance(source, dict) or set(source) != {'data', 'format'}:
        invalid('input_audio', 'input_audio 必須包含 base64 的 data 與 format；不接受 url。')
    data, kind = source['data'], source['format']
    if not isinstance(kind, str) or not FORMAT.fullmatch(kind): invalid('input_audio', 'input_audio.format 無效。')
    if not isinstance(data, str) or not data: invalid('input_audio', 'input_audio.data 必須是 base64 字串。')
    try: audio = base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError): invalid('input_audio', 'input_audio.data 不是合法的 base64（不要加 data URI 前綴）。')
    if not audio: invalid('input_audio', 'input_audio.data 是空的。')
    language = body.get('language')
    if language is not None and (not isinstance(language, str) or not LANGUAGE.fullmatch(language)):
        invalid('language', 'language 必須是 ISO-639-1 小寫代碼，例如 zh。')
    prompt = body.get('prompt')
    if prompt is not None and (not isinstance(prompt, str) or len(prompt) > 2000): invalid('prompt', 'prompt 必須是 2,000 字以內的字串。')
    terms = body.get('keyterms')
    if terms is not None and (not isinstance(terms, list) or len(terms) > 1000
                              or any(not isinstance(term, str) or not 1 <= len(term) <= 100 for term in terms)):
        invalid('keyterms', 'keyterms 必須是最多 1,000 個、每個 1–100 字的字串陣列。')
    temperature = body.get('temperature')
    if temperature is not None and (type(temperature) not in (int, float) or not math.isfinite(temperature) or not 0 <= temperature <= 1):
        invalid('temperature', 'temperature 必須介於 0 到 1。')
    response_format = body.get('response_format') or 'json'
    if response_format not in ('json', 'verbose_json'): invalid('response_format', 'response_format 支援 json 或 verbose_json。')
    verbose = response_format == 'verbose_json'
    granularities = body.get('timestamp_granularities')
    if granularities is None: granularities = []
    if not isinstance(granularities, list) or any(item not in ('word', 'segment') for item in granularities):
        invalid('timestamp_granularities', 'timestamp_granularities 只接受 word 與 segment。')
    diarize = body.get('diarize')
    if diarize is not None and type(diarize) is not bool: invalid('diarize', 'diarize 必須是 boolean。')
    if diarize and not verbose: invalid('diarize', 'diarize 需要搭配 response_format=verbose_json。')
    hint = ' '.join(filter(None, [prompt, '、'.join(terms or [])]))
    return TranscriptionSpec(audio, {
        'format': kind.lower(), 'language': language, 'prompt': hint[:2000], 'temperature': temperature,
        # Speakers are the point of this endpoint: verbose_json carries them unless the caller opts out.
        'diarize': verbose and diarize is not False, 'words': verbose and 'word' in granularities,
        'max_seconds': MAX_SYNC_SECONDS if synchronous else MAX_SECONDS}, verbose)


def component(directory):
    """The installed engine, or None. Every path stays inside the component's own directory."""
    root = (Path(directory) / 'transcription').resolve()
    try:
        value = json.loads((root / 'component.json').read_text(encoding='utf-8'))
        if value.get('schema') != 1 or value['device'] not in ('cuda', 'cpu'): return None
        found = {}
        for name in ('python', 'whisper', 'diarizer'):
            # The venv interpreter may itself be a link; only its location inside root is checked.
            path = root / value[name]
            if '..' in Path(value[name]).parts or Path(value[name]).is_absolute() or not path.exists(): return None
            found[name] = str(path)
        return {**found, 'device': value['device'], 'compute_type': str(value['compute_type'])}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def worker_script():
    return Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent.parent)) / 'desktop_bridge/transcription_worker.py'


def environment():
    """Only what Python and the GPU driver need; no credential or caller setting reaches the worker."""
    keep = ('SYSTEMROOT', 'WINDIR', 'PATH', 'TEMP', 'TMP', 'TMPDIR', 'USERPROFILE', 'LOCALAPPDATA', 'APPDATA', 'HOME',
            'PROGRAMDATA', 'NUMBER_OF_PROCESSORS', 'PROCESSOR_ARCHITECTURE', 'LANG')
    return {name: os.environ[name] for name in keep if name in os.environ} | {'PYTHONUTF8': '1', 'PYTHONNOUSERSITE': '1'}


def run(spec, directory, cancel, timeout, child=Child):
    """Returns the worker's JSON for one recording, or raises a content-free BridgeError."""
    engine = component(directory)
    if engine is None: raise not_installed()
    header = {**spec.header, **{name: engine[name] for name in ('whisper', 'diarizer', 'device', 'compute_type')},
              'threads': max(2, min(8, (os.cpu_count() or 4) // 3))}
    payload = json.dumps(header, ensure_ascii=False).encode() + b'\n' + spec.audio
    process = child([engine['python'], '-I', '-B', str(worker_script())], str(Path(directory) / 'transcription'), environment())
    try: raw = process.communicate(payload, cancel, timeout)
    finally: process.close()
    del payload
    try: value = json.loads(raw)
    except ValueError: value = {'error': 'engine'}
    if 'error' in value:
        status, category, message, parameter = ERRORS.get(value['error'],
            (502, 'transcription_failed', '轉錄引擎沒有完成這段音訊。', None))
        raise BridgeError(status, category, message, parameter)
    return value


def not_installed():
    return BridgeError(503, 'transcription_unavailable', '這台電腦尚未安裝轉錄元件。')


def response(spec, value):
    """OpenRouter STTResponse. Local compute has no list price, so cost is a true zero."""
    segments = value['segments']
    result = {'text': join_text(segments, value.get('language')),
              'usage': {'seconds': value['duration'], 'cost': 0}}
    if not spec.verbose: return result
    result.update(task='transcribe', language=value.get('language'), duration=value['duration'], segments=[])
    words = []
    for index, item in enumerate(segments):
        row = {'id': index, 'start': item['start'], 'end': item['end'], 'text': item['text']}
        speaker = {} if item.get('speaker') is None else {'speaker': item['speaker']}
        result['segments'].append({**row, **speaker})
        words += [{**word, **speaker} for word in item.get('words') or []]
    if spec.header['words']: result['words'] = words
    return result


def join_text(segments, language):
    return ('' if language in ('zh', 'ja', 'yue') else ' ').join(item['text'] for item in segments)
