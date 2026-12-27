"""One transcription in one disposable process: Whisper text plus Nemotron speakers (D-63).

Runs under the optional component's own Python (tools/setup_transcription.py), never inside
the packaged Bridge, so it must not import desktop_bridge. stdin is one JSON header line
followed by the raw media bytes; stdout is one JSON object. Media and text stay in RAM and
errors are fixed categories only.
"""
import ctypes
import io
import json
import os
import re
import sys
import threading

RATE = 16000
# Nemotron 3 geometry, checked against the model metadata before use.
SPEAKERS, HOP, FFT, WIN, FACTOR = 8, 160, 512, 400, 8
CHUNK, LOOKAHEAD, FIFO, UPDATE, CACHE, HIDDEN = 340, 40, 40, 300, 264, 512
HISTORY = (FFT // 2 // HOP + 1) * HOP
GEOMETRY = {'model_type': 'nemotron_3_diarization', 'version': '1', 'sample_rate': RATE, 'n_fft': FFT,
            'win_length': WIN, 'hop_length': HOP, 'num_speakers': SPEAKERS, 'hidden_size': HIDDEN,
            'subsampling_factor': FACTOR, 'chunk_length': CHUNK, 'chunk_right_context': LOOKAHEAD,
            'fifo_length': FIFO, 'speaker_cache_length': CACHE, 'speaker_cache_update_period': UPDATE}
CHINESE_PROMPT = '以下是繁體中文的會議錄音。'


class Failure(Exception):
    pass


def decode(data, kind, limit):
    """Any container or codec FFmpeg knows, video included, to 16 kHz mono float32."""
    import av
    import numpy as np
    if kind == 'pcm':
        audio = np.frombuffer(data[:len(data) // 2 * 2], '<i2').astype(np.float32) / 32768
        if len(audio) > limit * RATE: raise Failure('too_long')
        return audio
    parts, count = [], 0
    try:
        with av.open(io.BytesIO(data)) as media:
            if not media.streams.audio: raise Failure('no_audio')
            resampler = av.AudioResampler(format='flt', layout='mono', rate=RATE)
            def take(frames):
                nonlocal count
                for frame in frames:
                    part = frame.to_ndarray().reshape(-1); parts.append(part); count += part.size
                if count > limit * RATE: raise Failure('too_long')
            for frame in media.decode(media.streams.audio[0]): take(resampler.resample(frame))
            take(resampler.resample(None))
    except Failure:
        raise
    except Exception:
        # A recording cut off at the end is still worth transcribing.
        if count < RATE: raise Failure('invalid_audio') from None
    if not count: raise Failure('invalid_audio')
    return np.nan_to_num(np.concatenate(parts).astype(np.float32))


# --- Speaker diarisation -------------------------------------------------------------
# NumPy port of the 30.4 s profile of sherpa-onnx's Nemotron diariser
# (sherpa-onnx/csrc/nemotron-diarization*.cc, Copyright 2026 Xiaomi Corporation and
# Pingfeng Luo, Apache License 2.0). Model: nvidia/Nemotron-3-Diarization, OpenMDW-1.1.

def window(samples, first_frame, frames):
    import numpy as np
    start, size = first_frame * HOP - FFT // 2, (frames - 1) * HOP + FFT
    out = np.zeros(size, np.float32)
    low, high = max(0, start), min(len(samples), start + size)
    previous = np.concatenate(([0], samples[:-1])).astype(np.float32)
    out[low - start:high - start] = samples[low:high] - np.float32(.97) * previous[low:high]
    return out


def select_frames(probs):
    """Rows to keep in the speaker cache; len(probs) marks a silence slot."""
    import numpy as np
    count = len(probs); stride = count + 1; budget = CACHE // SPEAKERS - 1; boost = np.float32(np.log(2))
    complement = np.log(np.maximum(np.float32(.25), 1 - probs))
    scores = np.full((SPEAKERS, stride), -np.inf, np.float32)
    active = probs > .5
    value = np.log(np.maximum(probs, 1e-30)) - complement + complement.sum(1, keepdims=True) + boost
    scores[:, :count] = np.where(active, value, -np.inf).T
    for row in scores:
        frames = row[:count]
        weak_out = (frames > 0).sum() >= budget // 2
        late = np.arange(count) >= CACHE
        drop = (frames <= 0) if weak_out else np.zeros(count, bool)
        frames[late & ~drop] += np.float32(.05)
        frames[drop] = -np.inf
        weak = min(count, budget * 3 // 2)
        order = np.argsort(-frames, kind='stable')[:weak]
        frames[order[:budget * 3 // 4]] += 2 * boost
        frames[order] += boost
        row[count] = np.inf
    flat = scores.reshape(-1); total = flat.size
    order = np.argsort(-flat, kind='stable')[:CACHE]
    order = np.where(np.isneginf(flat[order]), total, order)
    order = np.sort(np.concatenate((order, np.full(CACHE - len(order), total))))
    return np.where(order == total, count, order % stride).astype(int)


class SpeakerCache:
    def __init__(self):
        import numpy as np
        self.context = np.zeros((0, HIDDEN), np.float32); self.cached = 0
        self.saved = np.zeros((0, SPEAKERS), np.float32)

    def update(self, embeds, logits, silence):
        import numpy as np
        size = len(self.context); end = size + CHUNK; fifo = end - self.cached
        if fifo <= FIFO:
            self.context = np.concatenate((self.context, embeds[size:end])); return
        candidates = self.cached + min(fifo, max(UPDATE, fifo - FIFO))
        if candidates <= CACHE:
            self.context = embeds[:end].copy(); self.cached = candidates; return
        rows = logits[len(self.saved) * FACTOR:candidates * FACTOR].astype(np.float64)
        fresh = (1 / (1 + np.exp(-rows))).reshape(-1, FACTOR, SPEAKERS).mean(1).astype(np.float32)
        probs = np.concatenate((self.saved, fresh))
        keep = select_frames(probs)
        self.saved = np.concatenate((probs, np.zeros((1, SPEAKERS), np.float32)))[keep]
        self.context = np.concatenate((np.concatenate((embeds[:candidates], silence[None]))[keep], embeds[candidates:end]))
        self.cached = CACHE


def diarize(audio, model, threads):
    """[(start, end, speaker slot)] in seconds; overlapping speakers give overlapping turns."""
    import numpy as np
    import onnxruntime
    options = onnxruntime.SessionOptions(); options.intra_op_num_threads = threads; options.log_severity_level = 4
    session = onnxruntime.InferenceSession(model, options, providers=['CPUExecutionProvider'])
    meta = session.get_modelmeta().custom_metadata_map
    if any(meta.get(name) != str(value) for name, value in GEOMETRY.items()): raise Failure('component')
    cache, offset, activity = SpeakerCache(), 0, []
    frames_wanted = (CHUNK + LOOKAHEAD) * FACTOR
    while len(audio) - offset >= HOP:
        available = min(len(audio) - offset, (frames_wanted - 1) * HOP + WIN // 2)
        valid = available // HOP; frames = min(frames_wanted, valid + 1); commit = min(CHUNK * FACTOR, valid)
        history = min(offset, HISTORY); context = len(cache.context)
        logits, embeds, silence = session.run(['logits', 'embeds', 'silence'], {
            'frontend/preemphasized': window(audio[offset - history:offset + available], history // HOP, frames)[None],
            'chunk_mel_length': np.array(valid, np.int64), 'context_embeds': cache.context[None],
            'context_length': np.array(context, np.int64)})
        first = context * FACTOR
        activity.append(logits[0, first:first + commit] > 0)
        if valid > commit: cache.update(embeds[0], logits[0], silence)
        offset += commit * HOP
    if not activity: return []
    active = np.concatenate(activity); turns = []
    for slot in range(SPEAKERS):
        edges = np.flatnonzero(np.diff(np.concatenate(([0], active[:, slot].astype(np.int8), [0]))))
        turns += [(a * HOP / RATE, b * HOP / RATE, slot) for a, b in zip(edges[::2].tolist(), edges[1::2].tolist())]
    return sorted(turns)


# --- Joining words and speakers ------------------------------------------------------

def speaker_at(turns, start, end, previous):
    """Who speaks most of [start, end]; the nearest turn within a second when nobody does."""
    share = {}
    for a, b, slot in turns:
        if a >= end + 1: break
        overlap = min(b, end) - max(a, start)
        if overlap > 0: share[slot] = share.get(slot, 0) + overlap
    if share:
        best = max(share.values())
        return previous if share.get(previous) == best else max(share, key=share.get)
    middle = (start + end) / 2
    near = [(min(abs(a - middle), abs(b - middle)), slot) for a, b, slot in turns if a - 1 < middle < b + 1]
    return min(near)[1] if near else previous


def split_by_speaker(segments, turns):
    """Split each text segment where the speaker changes. Speakers are numbered by first appearance."""
    out, numbers, previous = [], {}, None
    for segment in segments:
        pieces = []
        for word in segment['words']:
            previous = speaker_at(turns, word['start'], word['end'], previous)
            if pieces and pieces[-1]['speaker'] == previous: pieces[-1]['words'].append(word)
            else: pieces.append({'speaker': previous, 'words': [word]})
        # One short word between two pieces of the same speaker is boundary jitter, not a turn.
        joined = []
        for index, piece in enumerate(pieces):
            brief = len(piece['words']) == 1 and piece['words'][0]['end'] - piece['words'][0]['start'] < .3
            if brief and joined and index + 1 < len(pieces) and pieces[index + 1]['speaker'] == joined[-1]['speaker']:
                piece['speaker'] = joined[-1]['speaker']
            if joined and joined[-1]['speaker'] == piece['speaker']: joined[-1]['words'] += piece['words']
            else: joined.append(piece)
        for piece in joined:
            number = None if piece['speaker'] is None else numbers.setdefault(piece['speaker'], len(numbers))
            out.append({'start': piece['words'][0]['start'], 'end': piece['words'][-1]['end'], 'speaker': number,
                        'text': ''.join(w['word'] for w in piece['words']), 'words': piece['words']})
    return out


def transcribe(audio, header):
    from faster_whisper import WhisperModel
    model = WhisperModel(header['whisper'], device=header['device'], compute_type=header['compute_type'],
                         cpu_threads=header['threads'], local_files_only=True)
    language = header.get('language'); prompt = header.get('prompt') or ''
    if language == 'zh': prompt = CHINESE_PROMPT + prompt
    found, info = model.transcribe(audio, language=language, beam_size=5, vad_filter=True,
        vad_parameters=dict(min_silence_duration_ms=600), condition_on_previous_text=False,
        temperature=header.get('temperature') or [0, .2, .4, .6, .8, 1], initial_prompt=prompt or None, word_timestamps=True)
    segments = []
    for item in found:
        words = [{'word': w.word, 'start': round(float(w.start), 2), 'end': round(float(w.end), 2)} for w in item.words or []]
        if words: segments.append({'words': words})
    return segments, info.language


def run(header, data):
    audio = decode(data, header['format'], header['max_seconds']); del data
    turns, failed = [], []
    def speakers():
        try: turns.extend(diarize(audio, header['diarizer'], header['threads']))
        except Exception as error: failed.append(error)
    thread = threading.Thread(target=speakers, daemon=True) if header['diarize'] else None
    if thread: thread.start()
    segments, language = transcribe(audio, header)
    if thread: thread.join()
    if failed: raise failed[0]
    if thread: segments = split_by_speaker(segments, turns)
    else:
        segments = [{'start': s['words'][0]['start'], 'end': s['words'][-1]['end'],
                     'text': ''.join(w['word'] for w in s['words']), 'words': s['words']} for s in segments]
    if language == 'zh':
        from opencc import OpenCC
        taiwan = OpenCC('s2twp').convert
        def convert(text): return full_width(taiwan(text))
        for segment in segments:
            segment['text'] = convert(segment['text'])
            for word in segment['words']: word['word'] = convert(word['word'])
    for segment in segments:
        segment['text'] = segment['text'].strip()
        if not header.get('words'): segment.pop('words')
    return {'duration': round(len(audio) / RATE, 2), 'language': language, 'segments': [s for s in segments if s['text']]}


def full_width(text):
    """Whisper writes Chinese with ASCII punctuation; keep it only between Latin text and numbers."""
    marks = dict(zip(',?!:;.', '，？！：；。'))
    return re.sub(r'(?<=[\u4e00-\u9fff])[,?!:;.]|[,?!:;](?=[\u4e00-\u9fff])', lambda m: marks[m[0]], text)


def yield_to_owner():
    """Below-normal priority, but no power throttling.

    Windows slows down children of a windowless app; that made one recording take
    96 s instead of 43 s, while the owner only needs us to give way when busy.
    """
    class Throttling(ctypes.Structure):
        _fields_ = [('Version', ctypes.c_uint32), ('ControlMask', ctypes.c_uint32), ('StateMask', ctypes.c_uint32)]
    kernel = ctypes.WinDLL('kernel32')
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    kernel.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    kernel.SetProcessInformation.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
    process, state = kernel.GetCurrentProcess(), Throttling(1, 1, 0)  # execution speed: controlled, off
    lowered = kernel.SetPriorityClass(process, 0x4000)
    return bool(lowered and kernel.SetProcessInformation(process, 4, ctypes.byref(state), ctypes.sizeof(state)))


def main():
    # Libraries may print; keep the real stdout for the single JSON answer.
    answer = os.fdopen(os.dup(1), 'wb'); os.dup2(2, 1)
    os.environ.update(HF_HUB_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1')
    if os.name == 'nt': yield_to_owner()
    try:
        header = json.loads(sys.stdin.buffer.readline(65536))
        result = run(header, sys.stdin.buffer.read())
    except Failure as error:
        result = {'error': str(error)}
    except Exception as error:
        text = str(error).lower()
        gpu = any(word in text for word in ('out of memory', 'cuda', 'cublas', 'cudnn'))
        result = {'error': 'gpu' if gpu else 'engine', 'kind': type(error).__name__}
    answer.write(json.dumps(result, ensure_ascii=False, separators=(',', ':')).encode()); answer.flush()
    # Skip interpreter teardown: CTranslate2 can block on its CUDA threads there.
    os._exit(0)


if __name__ == '__main__':
    main()
