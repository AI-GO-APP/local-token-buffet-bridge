"""Transcription contract, queueing and worker logic (D-63). No model, GPU or real speech."""
import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

import pytest

from desktop_bridge import transcription, transcription_worker as worker
from desktop_bridge.capacity import is_inference_request
from desktop_bridge.errors import BridgeError
from desktop_bridge.relay import allowed_path
from desktop_bridge.service import ApiServer, Runtime
from desktop_bridge.store import Store

AUDIO = base64.b64encode(b'synthetic audio').decode()
CHAT = {'model': 'openai/gpt-6-astra', 'messages': [{'role': 'user', 'content': 'synthetic'}]}
VALUE = {'duration': 4.5, 'language': 'zh', 'segments': [
    {'start': 0.0, 'end': 2.0, 'text': '合成句子一', 'speaker': 0, 'words': [{'word': '合成', 'start': 0.0, 'end': 1.0}]},
    {'start': 2.5, 'end': 4.0, 'text': '合成句子二', 'speaker': 1, 'words': [{'word': '句子', 'start': 2.5, 'end': 3.0}]},
    {'start': 4.0, 'end': 4.4, 'text': '無', 'speaker': None}]}


def body(**extra):
    return {'model': transcription.MODEL, 'language': 'zh', 'response_format': 'verbose_json',
            'input_audio': {'data': AUDIO, 'format': 'mp3'}, **extra}


@pytest.fixture
def bridge(tmp_path):
    made = []
    def build(transcriber, runner=None, **options):
        store = Store(tmp_path); _, key = store.create_key('synthetic')
        rt = Runtime(store, runner or (lambda *_: ('OK', {'prompt_tokens': 1, 'completion_tokens': 1}, 'stop')),
                     transcriber=transcriber, **options)
        api = ApiServer(rt, 0); api.start(); made.append((store, rt, api))
        def http(path, value=None):
            request = urllib.request.Request(f'http://127.0.0.1:{api.port}{path}', headers={
                'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'},
                data=None if value is None else json.dumps(value).encode())
            try: response = urllib.request.urlopen(request, timeout=10)
            except urllib.error.HTTPError as error: response = error
            with response: return response.status, json.load(response), response.headers
        return store, rt, store.authenticate(key), http
    yield build
    for store, rt, api in made: rt.stop(); api.stop(); store.close()


@pytest.mark.parametrize('change,status,parameter', [
    ({'model': 'openai/whisper-large-v3'}, 404, 'model'),
    ({'input_audio': {'url': 'https://x.example/a.mp3'}}, 400, 'input_audio'),
    ({'input_audio': {'data': 'data:audio/mp3;base64,AAAA', 'format': 'mp3'}}, 400, 'input_audio'),
    ({'input_audio': {'data': '', 'format': 'mp3'}}, 400, 'input_audio'),
    ({'input_audio': {'data': AUDIO, 'format': '../mp3'}}, 400, 'input_audio'),
    ({'language': 'Chinese'}, 400, 'language'),
    ({'temperature': True}, 400, 'temperature'), ({'temperature': 2}, 400, 'temperature'),
    ({'response_format': 'srt'}, 400, 'response_format'),
    ({'timestamp_granularities': ['char']}, 400, 'timestamp_granularities'),
    ({'diarize': True, 'response_format': 'json'}, 400, 'diarize'),
    ({'keyterms': ['']}, 400, 'keyterms'), ({'prompt': 1}, 400, 'prompt'),
    ({'file': 'x'}, 400, 'unknown_field')])
def test_invalid_requests_name_the_field_and_never_echo_the_value(change, status, parameter):
    with pytest.raises(BridgeError) as error: transcription.validate(body(**change))
    assert (error.value.status, error.value.parameter) == (status, parameter)
    assert 'example' not in error.value.message


def test_openrouter_request_maps_to_speakers_by_default_and_response_has_its_shape():
    spec = transcription.validate(body(timestamp_granularities=['segment'], provider={'only': ['azure']}, keyterms=['甲', '乙']))
    assert spec.audio == b'synthetic audio' and spec.header['diarize'] and not spec.header['words']
    assert spec.header['prompt'] == '甲、乙'
    result = transcription.response(spec, VALUE)
    assert result['segments'][1] == {'id': 1, 'start': 2.5, 'end': 4.0, 'text': '合成句子二', 'speaker': 1}
    assert 'speaker' not in result['segments'][2] and 'words' not in result
    assert result['usage'] == {'seconds': 4.5, 'cost': 0} and result['text'] == '合成句子一合成句子二無'
    words = transcription.response(transcription.validate(body(timestamp_granularities=['word'])), VALUE)['words']
    assert words == [{'word': '合成', 'start': 0.0, 'end': 1.0, 'speaker': 0}, {'word': '句子', 'start': 2.5, 'end': 3.0, 'speaker': 1}]
    plain = transcription.validate(body(response_format=None))
    assert not plain.header['diarize'] and set(transcription.response(plain, VALUE)) == {'text', 'usage'}
    assert not transcription.validate(body(diarize=False)).header['diarize']


def test_sync_and_job_requests_return_the_same_result_with_metadata_only(bridge, tmp_path):
    seen = []
    store, rt, caller, http = bridge(lambda spec, *_: seen.append(spec.header['max_seconds']) or VALUE)
    code, value, headers = http('/api/v1/audio/transcriptions', body())
    assert code == 200 and value['segments'][0]['speaker'] == 0 and headers['X-Generation-Id'].startswith('gen-')
    code, job, _ = http('/bridge/v1/jobs', body()); assert code == 202
    deadline = time.monotonic() + 5
    while (state := http('/bridge/v1/jobs/' + job['id'])[1])['status'] != 'completed': assert time.monotonic() < deadline; time.sleep(.02)
    assert state['result'] == value
    assert seen == [transcription.MAX_SYNC_SECONDS, transcription.MAX_SECONDS]
    row = store.request(job['id'], caller['id'])
    assert (row['protocol'], row['provider'], row['cost_usd'], row['calls_completed']) == ('transcription', 'local', 0, 1)
    stored = b''.join(p.read_bytes() for p in Path(tmp_path).rglob('*') if p.is_file())
    assert '合成句子一'.encode() not in stored and AUDIO.encode() not in stored and b'synthetic audio' not in stored
    assert http('/bridge/v1/preflight', body())[1]['model'] == transcription.MODEL
    assert http('/bridge/v1/model-capabilities')[1]['transcription']['available'] is True
    assert transcription.MODEL not in json.dumps(http('/api/v1/models')[1])


def test_one_recording_at_a_time_never_blocks_chat_and_the_wait_is_bounded(bridge):
    release, running, peak, lock = threading.Event(), [], [], threading.Lock()
    def transcriber(*_):
        with lock: running.append(1); peak.append(len(running))
        assert release.wait(10)
        with lock: running.pop()
        return VALUE
    _, rt, caller, _ = bridge(transcriber, max_workers=2, max_pending=32)
    tasks = [rt.submit(body(), caller, 10, protocol='transcription', synchronous=False) for _ in range(transcription.MAX_PENDING)]
    chat = rt.submit(CHAT, caller, 10)
    assert chat.done.wait(5) and chat.error is None  # Passed seven queued recordings with one slot left.
    with pytest.raises(BridgeError) as error: rt.submit(body(), caller, 10, protocol='transcription', synchronous=False)
    assert error.value.status == 429
    tasks[-1].cancel.set(); assert tasks[-1].done.wait(2) and tasks[-1].error.status == 499
    release.set()
    assert all(t.done.wait(5) for t in tasks) and max(peak) == 1
    assert sum(t.error is None for t in tasks) == transcription.MAX_PENDING - 1


def test_job_deadline_outlives_the_chat_timeout_but_sync_does_not(bridge):
    release = threading.Event()
    _, rt, caller, _ = bridge(lambda *_: release.wait(5) and VALUE)
    long = rt.submit(body(), caller, 10, protocol='transcription', synchronous=False)
    short = rt.submit(body(), caller, 10, protocol='transcription')
    assert long.deadline - time.time() > 3000 and short.deadline - time.time() <= 90
    release.set(); assert long.done.wait(5) and short.done.wait(5)


def test_missing_component_is_a_clear_503_and_paths_may_not_escape(tmp_path):
    store = Store(tmp_path); _, key = store.create_key('synthetic'); rt = Runtime(store, lambda *_: None)
    try:
        assert rt.transcription_state()['available'] is False
        with pytest.raises(BridgeError) as error: rt.submit(body(), store.authenticate(key), 10, protocol='transcription')
        assert (error.value.status, error.value.category) == (503, 'transcription_unavailable')
    finally: rt.stop(); store.close()
    root = tmp_path / 'transcription'; root.mkdir()
    (tmp_path / 'outside').write_text(''); (root / 'inside').write_text('')
    value = {'schema': 1, 'python': 'inside', 'whisper': 'inside', 'diarizer': 'inside', 'device': 'cpu', 'compute_type': 'int8'}
    (root / 'component.json').write_text(json.dumps(value)); assert transcription.component(tmp_path)['python'] == str((root / 'inside').resolve())
    for bad in ({'python': '../outside'}, {'python': str((tmp_path / 'outside').resolve())}, {'device': 'x'}, {'schema': 2}, {'whisper': 'missing'}):
        (root / 'component.json').write_text(json.dumps({**value, **bad})); assert transcription.component(tmp_path) is None


def fake_component(monkeypatch, tmp_path, source):
    script = tmp_path / 'fake_worker.py'; script.write_text(source, encoding='utf-8')
    (tmp_path / 'transcription').mkdir(exist_ok=True)
    monkeypatch.setattr(transcription, 'worker_script', lambda: script)
    monkeypatch.setattr(transcription, 'component', lambda _: {
        'python': sys.executable, 'whisper': 'w', 'diarizer': 'd', 'device': 'cpu', 'compute_type': 'int8'})


def test_worker_process_gets_header_and_audio_on_stdin_without_credentials(monkeypatch, tmp_path):
    fake_component(monkeypatch, tmp_path, '''
import json, os, sys
header = json.loads(sys.stdin.buffer.readline()); data = sys.stdin.buffer.read()
print(json.dumps({"duration": len(data), "language": header["language"], "segments": [],
                  "leak": "SYNTHETIC_TOKEN" in os.environ, "args": len(sys.argv)}))''')
    monkeypatch.setenv('SYNTHETIC_TOKEN', 'x')
    value = transcription.run(transcription.validate(body()), tmp_path, threading.Event(), 30)
    assert value == {'duration': 15, 'language': 'zh', 'segments': [], 'leak': False, 'args': 1}


@pytest.mark.parametrize('output,status', [('{"error":"gpu"}', 503), ('{"error":"too_long"}', 413),
    ('{"error":"no_audio"}', 400), ('{"error":"engine","kind":"X"}', 502), ('not json', 502), ('', 502)])
def test_worker_failures_become_fixed_errors(monkeypatch, tmp_path, output, status):
    fake_component(monkeypatch, tmp_path, f'import sys; sys.stdin.buffer.read(); print({output!r})')
    with pytest.raises(BridgeError) as error: transcription.run(transcription.validate(body()), tmp_path, threading.Event(), 30)
    assert error.value.status == status


def test_cancelling_stops_the_worker_process(monkeypatch, tmp_path):
    fake_component(monkeypatch, tmp_path, 'import sys, time; sys.stdin.buffer.read(); time.sleep(60)')
    cancel = threading.Event(); threading.Timer(.5, cancel.set).start(); began = time.monotonic()
    with pytest.raises(BridgeError) as error: transcription.run(transcription.validate(body()), tmp_path, cancel, 30)
    assert error.value.status == 499 and time.monotonic() - began < 10


def test_words_follow_the_speaker_who_talks_most_and_jitter_is_not_a_turn():
    turns = [(0.0, 2.0, 5), (2.0, 4.0, 2)]
    def word(text, start, end): return {'word': text, 'start': start, 'end': end}
    rows = worker.split_by_speaker([{'words': [word('甲', .1, 1), word('乙', 1.2, 1.9), word('丙', 1.9, 3), word('丁', 3, 3.9)]}], turns)
    assert [(r['text'], r['speaker']) for r in rows] == [('甲乙', 0), ('丙丁', 1)]  # Numbered by first appearance.
    assert worker.speaker_at(turns, 4.2, 4.6, None) == 2 and worker.speaker_at(turns, 9, 9.5, 5) == 5
    jitter = worker.split_by_speaker([{'words': [word('一', 0, 1), word('二', 1, 1.1), word('三', 1.1, 2)]}], [(0, 1, 0), (1, 1.1, 1), (1.1, 2, 0)])
    assert [(r['text'], r['speaker']) for r in jitter] == [('一二三', 0)]


def test_routes_are_recognised_by_the_agent_relay():
    for path in transcription.PATHS:
        assert allowed_path('POST', path) and is_inference_request('POST', path)


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows process settings')
def test_worker_gives_way_without_being_throttled():
    script = ('import ctypes; from desktop_bridge.transcription_worker import yield_to_owner; ok = yield_to_owner(); '
              'k = ctypes.WinDLL("kernel32"); k.GetCurrentProcess.restype = ctypes.c_void_p; '
              'k.GetPriorityClass.argtypes = [ctypes.c_void_p]; print(ok, k.GetPriorityClass(k.GetCurrentProcess()))')
    done = subprocess.run([sys.executable, '-c', script], capture_output=True, text=True, timeout=30,
                          cwd=Path(__file__).resolve().parents[2])
    assert done.stdout.split() == ['True', str(0x4000)], done.stderr


@pytest.mark.parametrize('text,expected', [
    ('好的,還缺幾臺?', '好的，還缺幾臺？'), ('用 AI,然後再看', '用 AI，然後再看'), ('結束了.', '結束了。'),
    ('共 3.5 萬,約 1,200 台', '共 3.5 萬，約 1,200 台'), ('Hello, world. 10:30', 'Hello, world. 10:30')])
def test_chinese_punctuation_is_full_width(text, expected):
    assert worker.full_width(text) == expected
