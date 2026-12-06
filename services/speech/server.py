"""SLQ Hub's speech service: text to speech on the CPU with Chatterbox models and VoxCPM2.

It serves only the Hub (the `core` network). There is no GPU here on purpose: speech runs while the chat model
stays loaded on the card, so a short sentence costs seconds instead of a model swap.

    GET  /health   torch, threads, loaded models, voice prompts kept, whether it is busy
    POST /speak    one text -> one audio file, as NDJSON lines: {"event": "progress", ...} per piece of text,
                   then {"event": "done", "audio": <base64>, ...} or {"event": "error", "message": ...}
    POST /free     forget every loaded model
    POST /hear     0.130.0, live talk: one spoken turn (a WAV) -> its text, by an English speech recognition model
    POST /say      0.130.0, live talk: a sentence or two -> its sound, by Kyutai's Pocket TTS in one of its voices

Live talk (0.130.0) has its own worker thread and models, so a person talking in a chat does not wait behind a
long /speak (an episode's lines): /hear {"model": {"key", "dir": Moonshine Streaming's folder}, "audio": base64 WAV}
-> {"text", "seconds", "compute"}; /say {"model": {"key", "dir": Pocket TTS's folder}, "text", "voice": a name
from its folder's embeddings/, "format"} -> the sound, its length and the time it took in X-Seconds and X-Compute.

A /speak body:

    {"model": {"key": "roest-v3", "family": "chatterbox-mtl" | "chatterbox-turbo",
               "files": {"t3": path, "s3gen": path, "ve": path, "tokenizer": path (mtl: a .json file,
                         turbo: a folder), "conds": path (optional)}},
     "text": "...", "language": "da",
     "voice": {"path": "/models/speech/.../mic.wav"} | {"audio": "<base64 of a WAV>"} | null,
     "cache_voice": false,
     "exaggeration": 0.5, "cfg_weight": 0.5, "temperature": 0.8, "top_p": 0.95, "min_p": 0.05, "top_k": 1000,
     "repetition_penalty": 2.0, "seed": 1234, "format": "mp3" | "wav" | "flac" | "ogg",
     "check": {"key": "roest-v3-check", "dir": "/models/speech/roest-v3-check"} (optional)}

VoxCPM2 (0.119.0) takes {"model": {"key": "voxcpm2", "family": "voxcpm2", "files": {"dir": its folder}}},
"style": the voice's description and how the text is said ("An old man, deep and warm voice, heartfelt"; with a
voice clip only how it is said), and "cfg_value" (2.0) and "timesteps" (10); it has no voice of its own: without
a clip and a style each request is a new voice, and a request's later pieces are said in its first piece's voice.

With "check" (0.118.0), each piece is heard back by a speech recognition model (wav2vec2 CTC, its folder) and
spoken again with another seed - up to CHECK_TRIES times, the best kept - when its end is missing or much of it
was not heard: Røst v3 Turbo stops early now and then ("Hvor er mon Alberte og Johanne?" came out "... og Joh").
An {"event": "again", "piece", "pieces", "heard", "attempt"} line says when it does, and the "done" event gets
"check": {"pieces": checked, "again": takes said again, "heard": [what it heard of each kept take],
"unsure": [{"piece", "heard"} still cut short after every try], "error": why it stopped listening (optional)}.
A check model that cannot load or listen costs the check, not the speech.

Every path must lie under SPEECH_MODELS (default /models/speech). The text is cut into sentences (the models
handle a sentence or two at a time), each is spoken with the same voice and seed, the pieces are trimmed and
joined with short pauses (longer between paragraphs), and the result is encoded once. The "done" event says
where the time went: T3's tokens and seconds, the decoder's seconds, and how many pieces ran to the token
ceiling instead of stopping by themselves (their end is probably noise). Nothing is written to
disk. Models are kept in memory and dropped after SPEECH_IDLE_MIN minutes without a request; so are the voice
prompts of the model's voice files, and of a clip sent as audio only when cache_voice is true (the Hub sends
false in a person's chat, so nothing of her voice stays here after the request).
"""
from __future__ import annotations

import asyncio
import base64
import gc
import hashlib
import io
import json
import logging
import math
import os
import random
import re
import struct
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

log = logging.getLogger("speech")

MODELS_ROOT = Path(os.environ.get("SPEECH_MODELS", "/models/speech")).resolve()
PORT = int(os.environ.get("SPEECH_PORT", "7100"))
IDLE_MIN = float(os.environ.get("SPEECH_IDLE_MIN", "15"))
MAX_MODELS = int(os.environ.get("SPEECH_MAX_MODELS", "2"))
VOXCPM_DTYPE = os.environ.get("SPEECH_VOXCPM_DTYPE", "bfloat16").strip().lower()
STYLE_CHARS = 300                   # a voice's description and how it says the text (VoxCPM2)
VOX_PATCHES = 1200                  # VoxCPM2's ceiling per piece: 6.25 patches a second, so over three minutes
ADOPT_SECONDS = 10                  # how much of a designed voice's first pieces the rest of the request clones
MAX_TEXT = 6000                     # characters per request (about seven minutes of speech)
MAX_VOICE_BYTES = 25 * 1024 * 1024
SR = 24000                          # what Chatterbox speaks at (S3GEN_SR)
TOKEN_SAMPLES = SR // 25            # the sound of one speech token (25 a second)
PIECE_CHARS = 260                   # text per model call: a sentence or two
PAUSE = 0.15                        # seconds between sentences
PARAGRAPH_PAUSE = 0.45              # ... and between paragraphs
CHECK_TRIES = 3                     # a piece spoken at most this often when the check hears it cut short
TAIL_OK = 0.8                       # of the last word's letters heard, in order, at the end
TAIL_END = 0.5                      # ... or this much when its very end was heard (a vowel the recognition drops)
WHOLE_OK = 0.7                      # of all the letters (difflib's ratio): a word or two the recognition hears
                                    # differently is normal ("hvor er" is said "vor"), half a sentence is not
FORMATS = {"mp3": ("mp3", "libmp3lame", 96_000), "ogg": ("ogg", "libopus", 48_000),
           "flac": ("flac", "flac", None), "wav": ("wav", "pcm_s16le", None)}


def cpu_threads() -> int:
    """SPEECH_THREADS, else the container's CPU quota (cgroup v2), else all CPUs but two."""
    if os.environ.get("SPEECH_THREADS"):
        return max(1, int(os.environ["SPEECH_THREADS"]))
    try:
        quota, period = Path("/sys/fs/cgroup/cpu.max").read_text().split()[:2]
        if quota != "max":
            return max(1, math.floor(int(quota) / int(period)))
    except (OSError, ValueError):
        pass
    return max(1, (os.cpu_count() or 4) - 2)


def cpu_name() -> str:
    """The CPU's model name and the vector instructions that matter for speed here (for /health)."""
    try:
        info = Path("/proc/cpuinfo").read_text(errors="replace")
    except OSError:
        return ""
    name = next((ln.split(":", 1)[1].strip() for ln in info.splitlines() if ln.startswith("model name")), "")
    flags = set(next((ln.split(":", 1)[1].split() for ln in info.splitlines() if ln.startswith("flags")), []))
    have = [f for f in ("avx2", "avx512f", "avx512_vnni", "avx_vnni", "avx512_bf16", "amx_bf16") if f in flags]
    return f"{name} ({', '.join(have)})" if have else name


# ---------------------------------------------------------------- text

_SENTENCE = re.compile(r"(?<=[.!?…])[\"'»”’)\]]*\s+")
_CLAUSE = re.compile(r"(?<=[,;:])\s+")


def _cut(sentence: str, limit: int) -> list[str]:
    """A sentence longer than `limit`: at commas, semicolons and colons, then between words."""
    if len(sentence) <= limit:
        return [sentence]
    out: list[str] = []
    cur = ""
    for part in _CLAUSE.split(sentence):
        if len(part) > limit:
            words = part.split()
            part = ""
            for w in words:
                if part and len(part) + 1 + len(w) > limit:
                    out.append(part)
                    part = w
                else:
                    part = f"{part} {w}".strip()
        if cur and len(cur) + 1 + len(part) > limit:
            out.append(cur)
            cur = part
        else:
            cur = f"{cur} {part}".strip()
    if cur:
        out.append(cur)
    return out


def split_text(text: str, limit: int = PIECE_CHARS) -> list[tuple[str, float]]:
    """Pieces of at most `limit` characters along sentence ends, each with the pause that follows it
    (none after the last). A line break starts a new paragraph."""
    pieces: list[tuple[str, float]] = []
    paragraphs = [" ".join(p.split()) for p in re.split(r"\n\s*", text.strip())]
    for para in (p for p in paragraphs if p):
        cur = ""
        for sentence in (s.strip() for s in _SENTENCE.split(para)):
            for part in _cut(sentence, limit) if sentence else []:
                if cur and len(cur) + 1 + len(part) > limit:
                    pieces.append((cur, PAUSE))
                    cur = part
                else:
                    cur = f"{cur} {part}".strip()
        if cur:
            pieces.append((cur, PAUSE))
        if pieces:
            pieces[-1] = (pieces[-1][0], PARAGRAPH_PAUSE)
    if pieces:
        pieces[-1] = (pieces[-1][0], 0.0)
    return pieces


def max_tokens(text: str) -> int:
    """A ceiling on speech tokens (25 per second) for a piece of text: about three per character, which is
    far more than speech needs, so a model that loses its place stops instead of babbling for 40 s."""
    return int(min(1000, 75 + 3 * len(text)))


# ---------------------------------------------------------------- the check (0.118.0)

DA_ONES = ("nul", "en", "to", "tre", "fire", "fem", "seks", "syv", "otte", "ni", "ti", "elleve", "tolv", "tretten",
           "fjorten", "femten", "seksten", "sytten", "atten", "nitten")
DA_TENS = ("", "", "tyve", "tredive", "fyrre", "halvtreds", "tres", "halvfjerds", "firs", "halvfems")


def da_number(n: int) -> str:
    """A number in Danish words (0.128.0): the check's recognition writes "20" where "tyve" was said - Søren's "Jeg er
    kun tyve år" was heard as "... kun 20 år", judged cut short and spoken three times."""
    if n < 20:
        return DA_ONES[n]
    if n < 100:
        tens, one = divmod(n, 10)
        return DA_TENS[tens] if not one else f"{DA_ONES[one]}og{DA_TENS[tens]}"
    if n < 1000:
        hundreds, rest = divmod(n, 100)
        head = "hundrede" if hundreds == 1 else f"{DA_ONES[hundreds]} hundrede"
        return head if not rest else f"{head} og {da_number(rest)}"
    if n < 1_000_000:
        thousands, rest = divmod(n, 1000)
        head = "tusind" if thousands == 1 else f"{da_number(thousands)} tusind"
        return head if not rest else f"{head} {'og ' if rest < 100 else ''}{da_number(rest)}"
    return str(n)


def letters(text: str) -> str:
    """Only the letters, lower case: the recognition joins and splits words and leaves out punctuation; numbers in
    digits as their Danish words (the check is Danish: Røst v3's recognition)."""
    import unicodedata
    text = re.sub(r"\d{1,6}", lambda m: f" {da_number(int(m.group()))} ", text)
    return re.sub(r"[^a-zæøåäöüéèáàíóúýþð]", "", unicodedata.normalize("NFC", text.lower()))


def heard_against(said: str, heard: str) -> dict:
    """How much of what was to be said was heard: `whole` (difflib's ratio over the letters), `tail` (the part of
    the last word's letters matched in order) and `end` (letters after the last one matched). A piece cut short
    loses its end: "... og Johanne" heard as "... og i" (tail 0.0) or "... og joh" (0.43, 4 letters missing). The
    recognition also drops or changes a letter inside a word the take said whole - "Janne" or "hjanne" for
    "Johanne" (0.71), "har" for "her" (0.67) - so a tail of TAIL_END is enough when the very end was heard.
    `ok`: whole >= WHOLE_OK and (tail >= TAIL_OK or (tail >= TAIL_END and end <= 1)). Measured on Røst v3 Turbo
    (2026-12-04, 23 takes): every good take passes, the cut ones and "bliver vagt" for "bliver mørkt" do not."""
    import difflib
    a, b = letters(said), letters(heard)
    if not a:
        return {"whole": 1.0, "tail": 1.0, "ok": True}
    blocks = difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()
    matched = [False] * len(a)
    for blk in blocks:
        for k in range(blk.a, blk.a + blk.size):
            matched[k] = True
    words = [w for w in (letters(x) for x in said.split()) if w]
    n = len(words[-1]) if words else len(a)
    if n < 3 and len(words) > 1:                          # "... til os." - the last two words
        n += len(words[-2])
    n = max(1, min(n, len(a)))
    whole = 2 * sum(blk.size for blk in blocks) / (len(a) + len(b))
    tail = sum(matched[-n:]) / n
    end = len(a) - 1 - max((k for k, m in enumerate(matched) if m), default=-1)
    ok = whole >= WHOLE_OK and (tail >= TAIL_OK or (tail >= TAIL_END and end <= 1))
    return {"whole": round(whole, 3), "tail": round(tail, 3), "end": end, "ok": ok}


class Listener:
    """Speech recognition to check a piece with: a wav2vec2 CTC model in a folder (CoRal's Røst v3 wav2vec2 315M
    for Danish), on the CPU, greedy decoding - letters are all the check needs."""

    def __init__(self, folder: Path):
        import torch
        from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor
        self.torch = torch
        self.processor = Wav2Vec2Processor.from_pretrained(str(folder))
        self.model = Wav2Vec2ForCTC.from_pretrained(str(folder)).float().eval()      # stored in 16 bit

    def hear(self, wav: np.ndarray) -> str:
        if wav.size < SR // 10:
            return ""
        import soxr
        x = soxr.resample(wav.astype(np.float32), SR, 16000)
        inp = self.processor(x, sampling_rate=16000, return_tensors="pt")
        with self.torch.inference_mode():
            ids = self.torch.argmax(self.model(**inp).logits, dim=-1)
        return str(self.processor.batch_decode(ids)[0]).strip()


async def best_take(run, one, heard, send, checked: dict, piece: str, i: int, n: int):
    """One piece's take. With the check (`heard` given), the take is heard back, and while it sounds cut short or
    much of it was not heard it is spoken again with another seed - up to CHECK_TRIES takes, the best kept, and a
    piece still not right is listed in checked["unsure"]. `run(fn, *args)` runs a function on the service's
    thread; `one(attempt)` speaks the piece (attempt 0: the seed as before the check); `heard(wav)` returns
    (what it heard, heard_against's score) or None when it cannot listen - then the take in hand is kept and the
    rest goes unchecked. Returns (wav, stats, whether the check still listens)."""
    wav, st = await run(one, 0)
    got = await run(heard, wav) if heard is not None else None
    if got is None:
        return wav, st, False
    checked["pieces"] += 1
    said, score = got
    best = (score["ok"], score["tail"], score["whole"], wav, st, said)
    listening = True
    for attempt in range(1, CHECK_TRIES):
        if best[0]:
            break
        log.info("piece %d heard as %r (tail %.2f, whole %.2f): again", i + 1, said, score["tail"], score["whole"])
        checked["again"] += 1
        await send({"event": "again", "piece": i + 1, "pieces": n, "heard": said, "attempt": attempt + 1})
        w2, st2 = await run(one, attempt)
        got = await run(heard, w2)
        if got is None:
            listening = False
            break
        said, score = got
        cand = (score["ok"], score["tail"], score["whole"], w2, st2, said)
        if cand[:3] > best[:3]:
            best = cand
    ok, _, _, wav, st, said = best
    checked.setdefault("heard", []).append(said)
    if not ok:
        checked["unsure"].append({"piece": piece, "heard": said})
    return wav, st, listening


# ---------------------------------------------------------------- audio

def trim(wav: np.ndarray, threshold_db: float = -45.0, keep: float = 0.04) -> np.ndarray:
    """Cut leading and trailing near-silence, keeping `keep` seconds on each side."""
    if wav.size == 0:
        return wav
    frame = int(0.01 * SR)
    n = len(wav) // frame
    if n < 3:
        return wav
    rms = np.sqrt(np.mean(wav[: n * frame].reshape(n, frame) ** 2, axis=1) + 1e-12)
    loud = np.nonzero(20 * np.log10(rms) > threshold_db)[0]
    if loud.size == 0:
        return wav[:0]
    pad = int(keep * SR)
    start = max(0, loud[0] * frame - pad)
    end = min(len(wav), (loud[-1] + 1) * frame + pad)
    return wav[start:end]


# (format tag, bits) -> sample type: integer PCM and IEEE float, the WAVs ffmpeg, libsndfile and torchaudio write
WAV_KINDS = {(1, 8): "u8", (1, 16): "<i2", (1, 24): "i24", (1, 32): "<i4", (3, 32): "<f4", (3, 64): "<f8"}
NOT_WAV = "the voice clip must be a WAV file (the Hub converts other formats)"


def parse_wav(data: bytes, max_seconds: float = 60.0) -> tuple[np.ndarray, int]:
    """A WAV -> (mono float32 samples, sample rate), at most max_seconds of it: integer PCM of 8-32 bits or 32/64-bit
    float, plain or WAVE_FORMAT_EXTENSIBLE (the Røst voice samples are 32-bit float). A reader of its own on
    purpose: the Hub converts what people give it to WAV with ffmpeg in the sandbox, so no media library parses
    their files here. (The Hub has the same reader in backend/app/audio/wavfile.py.)"""
    mv = memoryview(data)
    if len(mv) < 12 or bytes(mv[:4]) != b"RIFF" or bytes(mv[8:12]) != b"WAVE":
        raise ValueError(NOT_WAV)
    fmt = payload = None
    pos = 12
    while pos + 8 <= len(mv) and (fmt is None or payload is None):
        cid, size = bytes(mv[pos:pos + 4]), int.from_bytes(mv[pos + 4:pos + 8], "little")
        body = mv[pos + 8:pos + 8 + size]               # a data chunk may claim more than there is (a stream)
        if cid == b"fmt " and len(body) >= 16:
            tag, channels, rate, _, _, bits = struct.unpack_from("<HHIIHH", body)
            if tag == 0xFFFE and len(body) >= 26:         # extensible: the sub-format GUID starts with the tag
                tag = struct.unpack_from("<H", body, 24)[0]
            fmt = (tag, channels, rate, bits)
        elif cid == b"data":
            payload = body
        pos += 8 + size + (size & 1)
    if fmt is None or payload is None:
        raise ValueError(NOT_WAV)
    tag, channels, rate, bits = fmt
    kind = WAV_KINDS.get((tag, bits))
    if kind is None or not 1 <= channels <= 8 or not 4000 <= rate <= 192000:
        raise ValueError(NOT_WAV + f" (this one is format {tag}, {bits} bits, {channels} channels, {rate} Hz)")
    frame = bits // 8 * channels
    raw = payload[: min(len(payload) // frame, int(rate * max_seconds)) * frame]
    if kind == "u8":
        x = (np.frombuffer(raw, np.uint8).astype(np.float32) - 128.0) / 128.0
    elif kind == "i24":
        b = np.frombuffer(raw, np.uint8).reshape(-1, 3).astype(np.int32)
        v = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
        x = np.where(v >= 1 << 23, v - (1 << 24), v).astype(np.float32) / float(1 << 23)
    elif kind[1] == "f":
        x = np.clip(np.nan_to_num(np.frombuffer(raw, kind).astype(np.float32), nan=0.0, posinf=0.0, neginf=0.0),
                    -1.0, 1.0)
    else:
        x = np.frombuffer(raw, kind).astype(np.float32) / float(1 << (bits - 1))
    if channels > 1:
        x = x.reshape(-1, channels).mean(axis=1)
    return x.astype(np.float32), rate


def read_wav(data: bytes) -> np.ndarray:
    """A voice clip (a WAV) -> mono float32 at 24 kHz."""
    x, rate = parse_wav(data)
    if rate != SR:
        import librosa
        x = librosa.resample(x, orig_sr=rate, target_sr=SR)
    return x.astype(np.float32)


def encode(wav: np.ndarray, fmt: str) -> bytes:
    import av
    container_fmt, codec, bit_rate = FORMATS[fmt]
    pcm = np.clip(wav, -1.0, 1.0)
    buf = io.BytesIO()
    with av.open(buf, "w", format=container_fmt) as out:
        stream = out.add_stream(codec, rate=SR)
        stream.layout = "mono"
        if bit_rate:
            stream.bit_rate = bit_rate
        if codec in ("pcm_s16le", "flac"):
            frame = av.AudioFrame.from_ndarray((pcm * 32767).astype(np.int16)[None, :], format="s16", layout="mono")
        else:
            frame = av.AudioFrame.from_ndarray(pcm.astype(np.float32)[None, :], format="fltp", layout="mono")
        frame.sample_rate = SR
        for packet in stream.encode(frame):
            out.mux(packet)
        for packet in stream.encode(None):
            out.mux(packet)
    return buf.getvalue()


def give_back_memory() -> None:
    """Collect, then hand freed heap memory back to the system: glibc keeps it otherwise (a dropped 3 GB model
    left 1.9 GB resident; malloc_trim brought it to 0.8 GB)."""
    gc.collect()
    try:
        import ctypes
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except (OSError, AttributeError):
        pass


def inside_models(path: str) -> Path:
    p = Path(path).resolve()
    if MODELS_ROOT != p and MODELS_ROOT not in p.parents:
        raise ValueError(f"{path} is not under {MODELS_ROOT}")
    if not p.exists():
        raise ValueError(f"{path} is missing - download the model again (Settings -> Models)")
    return p


# ---------------------------------------------------------------- live talk (0.130.0)

TALK_CHARS = 600                    # a /say: a sentence or two of a spoken reply
HEAR_SECONDS = 60                   # a /hear: one turn of a conversation
HEAR_MAX_BYTES = 8 * 1024 * 1024    # 60 s of 16 kHz 16-bit mono is 1.9 MB; a browser's 48 kHz float WAV 11.5 MB...
                                    # ... so the page sends 16 kHz 16-bit
VOICE_NAME = re.compile(r"[a-z0-9_]{1,40}")


class Ear:
    """English speech recognition for a live conversation: Moonshine Streaming (Useful Sensors, MIT) in a folder,
    on the CPU. Small hears 5 s in 0.9 s on two threads of a 2.3 GHz Xeon, Medium in 2.5 s (measured 2026-12-05)."""

    def __init__(self, folder: Path):
        import torch
        from transformers import AutoProcessor, MoonshineStreamingForConditionalGeneration
        self.torch = torch
        self.processor = AutoProcessor.from_pretrained(str(folder))
        self.model = MoonshineStreamingForConditionalGeneration.from_pretrained(str(folder)).float().eval()

    def hear(self, wav16k: np.ndarray) -> str:
        if wav16k.size < 16000 // 5:                     # under 0.2 s: nothing said
            return ""
        inp = self.processor(wav16k.astype(np.float32), sampling_rate=16000, return_tensors="pt")
        cap = int(len(wav16k) / 16000 * 6.5) + 10          # the model card's ceiling: 6.5 tokens a second
        with self.torch.inference_mode():
            ids = self.model.generate(**inp, max_new_tokens=cap)
        return unloop(str(self.processor.batch_decode(ids, skip_special_tokens=True)[0]).strip())


def unloop(text: str) -> str:
    """Speech recognition can go round in a loop on unclear sound until its token limit: chat 360 (2026-12-06) got
    "I don't know what to say." six times from one turn. A phrase of up to 12 words said three or more times in a
    row is kept once; said twice, it stays (people do repeat themselves)."""
    words = text.split()
    norm = [re.sub(r"[^\w']", "", w.lower()) for w in words]
    out: list[str] = []
    i = 0
    while i < len(words):
        step = 0
        for n in range(1, 13):
            if i + 3 * n > len(words):
                break
            a = norm[i:i + n]
            if any(a) and norm[i + n:i + 2 * n] == a and norm[i + 2 * n:i + 3 * n] == a:
                j = i + 3 * n
                while norm[j:j + n] == a:
                    j += n
                out += words[j - n:j]                     # the last time it was said: its full stop ends it
                step = j - i
                break
        if step:
            i += step
        else:
            out.append(words[i])
            i += 1
    return " ".join(out)


class Pocket:
    """Kyutai's Pocket TTS (MIT), English: 100M parameters, faster than real time on two CPU threads (5 s of speech
    in 2.2 s on a 2.3 GHz Xeon, measured 2026-12-05) - the voice of a live conversation. The weights are Kyutai's
    release without voice cloning: its voices are the states Kyutai saved from their voice prompts, one
    .safetensors file each in the folder's embeddings/."""

    def __init__(self, folder: Path):
        import tempfile

        import torch
        import yaml
        from pocket_tts import TTSModel
        from pocket_tts.models import tts_model
        base = Path(tts_model.__file__).resolve().parent.parent / "config" / "english.yaml"
        cfg = yaml.safe_load(base.read_text())
        cfg["weights_path"] = str(folder / "model.safetensors")          # the local files, not hf:// paths
        cfg.pop("weights_path_without_voice_cloning", None)
        cfg["flow_lm"]["lookup_table"]["tokenizer_path"] = str(folder / "tokenizer.json")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pocket.yaml"
            path.write_text(yaml.safe_dump(cfg))
            self.model = TTSModel.load_model(config=str(path))
        self.torch = torch
        self.folder = folder
        self.states: dict[str, object] = {}
        if self.model.sample_rate != SR:
            raise ValueError(f"Pocket TTS speaks at {self.model.sample_rate} Hz, not {SR}")

    def voices(self) -> list[str]:
        return sorted(p.stem for p in (self.folder / "embeddings").glob("*.safetensors"))

    def say(self, text: str, voice: str) -> np.ndarray:
        path = self.folder / "embeddings" / f"{voice}.safetensors"
        if not VOICE_NAME.fullmatch(voice or "") or not path.is_file():
            raise ValueError(f"{voice!r} is not one of its voices: {', '.join(self.voices())}")
        state = self.states.get(voice)
        if state is None:
            state = self.states[voice] = self.model.get_state_for_audio_prompt(path)
        # Not under inference_mode: the package generates in a thread of its own (under no_grad), and its in-place
        # updates fail on tensors made in inference mode ("Inplace update to inference tensor outside InferenceMode").
        audio = self.model.generate_audio(state, text)                 # (the state is copied, kept for the next)
        return audio.reshape(-1).float().numpy()


def read_wav_16k(data: bytes) -> np.ndarray:
    """A spoken turn (a WAV) -> mono float32 at 16 kHz, at most HEAR_SECONDS."""
    x, rate = parse_wav(data, max_seconds=HEAR_SECONDS)
    if rate != 16000:
        import soxr
        x = soxr.resample(x.astype(np.float32), rate, 16000)
    return x.astype(np.float32)


class Talk:
    """Live talk's own models (one ear, one voice) and worker thread: a turn waits for nothing but the turn before
    it. The models are small (Pocket 0.2 GB, Moonshine Small 0.6 GB in float32) and dropped with the others when
    idle."""

    def __init__(self):
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="talk")
        self.lock = asyncio.Lock()
        self._mutex = threading.Lock()
        self.ear: tuple[str, Ear] | None = None
        self.voice: tuple[str, Pocket] | None = None
        self.last_used = 0.0

    def _folder(self, spec: dict, needs: str) -> Path:
        if not isinstance(spec, dict):
            raise ValueError("model is {\"key\": ..., \"dir\": its folder}")
        folder = inside_models(str(spec.get("dir") or ""))
        if not folder.is_dir() or not (folder / needs).is_file():
            raise ValueError(f"{spec.get('dir')} is not the model's folder (no {needs})")
        return folder

    def get_ear(self, spec: dict) -> Ear:
        folder = self._folder(spec, "config.json")
        with self._mutex:
            if self.ear and self.ear[0] == str(folder):
                return self.ear[1]
        t0 = time.time()
        ear = Ear(folder)
        log.info("loaded the ear %s in %.1f s", spec.get("key") or folder.name, time.time() - t0)
        with self._mutex:
            self.ear = (str(folder), ear)
        return ear

    def get_voice(self, spec: dict) -> Pocket:
        folder = self._folder(spec, "model.safetensors")
        with self._mutex:
            if self.voice and self.voice[0] == str(folder):
                return self.voice[1]
        t0 = time.time()
        voice = Pocket(folder)
        log.info("loaded the voice %s in %.1f s", spec.get("key") or folder.name, time.time() - t0)
        with self._mutex:
            self.voice = (str(folder), voice)
        return voice

    def _names(self) -> list[str]:
        return [name for name, have in (("ear", self.ear), ("talk voice", self.voice)) if have]

    def loaded(self) -> list[str]:
        with self._mutex:
            return self._names()

    def free(self) -> int:
        with self._mutex:
            n = len(self._names())
            self.ear = self.voice = None
        return n

    async def run(self, fn, *args):
        return await asyncio.get_running_loop().run_in_executor(self.pool, fn, *args)


# ---------------------------------------------------------------- models

class Voice:
    """A model's voice prompt: T3's conditioning and S3Gen's reference."""

    def __init__(self, t3, gen: dict):
        self.t3, self.gen = t3, gen


class Model:
    """One loaded Chatterbox model (both families share the parts: T3 writes speech tokens, S3Gen turns them
    into sound, the voice encoder describes a voice)."""

    family = ""

    def __init__(self, files: dict):
        import perth
        import torch
        from chatterbox.models.voice_encoder import VoiceEncoder
        self.torch = torch
        self.files = files
        ve = VoiceEncoder()
        ve_path = inside_models(files["ve"])
        if ve_path.suffix == ".safetensors":
            from safetensors.torch import load_file
            ve.load_state_dict(load_file(ve_path))
        else:
            ve.load_state_dict(torch.load(ve_path, map_location="cpu", weights_only=True))
        self.ve = ve.eval()
        self.watermarker = perth.PerthImplicitWatermarker()
        self.voices: OrderedDict[str, Voice] = OrderedDict()
        self.default: Voice | None = None
        self.loaded_at = time.time()

    def _builtin(self):
        conds = self.files.get("conds")
        if not conds:
            return None
        if self.family == "chatterbox-turbo":
            from chatterbox.tts_turbo import Conditionals
        else:
            from chatterbox.mtl_tts import Conditionals
        c = Conditionals.load(inside_models(conds), map_location="cpu")
        return Voice(c.t3, c.gen)

    def voice(self, clip: np.ndarray | None, key: str, exaggeration: float, cache: bool = True) -> Voice:
        """The voice prompt for a clip (kept for the next request when `cache`), or the model's built-in voice."""
        if clip is None:
            if self.default is None:
                self.default = self._builtin()
            if self.default is None:
                raise ValueError("this model has no built-in voice: give a voice clip")
            return self._with_exaggeration(self.default, exaggeration)
        cache_key = f"{key}:{exaggeration:.3f}"
        if cache_key in self.voices:
            self.voices.move_to_end(cache_key)
            return self.voices[cache_key]
        v = self._prepare(clip, exaggeration)
        if cache:
            self.voices[cache_key] = v
            while len(self.voices) > 16:
                self.voices.popitem(last=False)
        return v

    def _with_exaggeration(self, v: Voice, exaggeration: float) -> Voice:
        return v

    def _prepare(self, clip: np.ndarray, exaggeration: float) -> Voice:
        import librosa
        torch = self.torch
        from chatterbox.models.s3tokenizer import S3_SR
        from chatterbox.models.t3.modules.cond_enc import T3Cond
        ref24 = clip.astype(np.float32)
        ref16 = librosa.resample(ref24, orig_sr=SR, target_sr=S3_SR)
        gen = self.s3gen.embed_ref(ref24[: 10 * SR], SR, device="cpu")
        tokens = None
        if plen := self.t3.hp.speech_cond_prompt_len:
            tokens, _ = self.s3gen.tokenizer.forward([ref16[: 6 * S3_SR]], max_len=plen)
            tokens = torch.atleast_2d(tokens)
        emb = torch.from_numpy(self.ve.embeds_from_wavs([ref16], sample_rate=S3_SR)).mean(axis=0, keepdim=True)
        return Voice(T3Cond(speaker_emb=emb, cond_prompt_speech_tokens=tokens,
                            emotion_adv=exaggeration * torch.ones(1, 1, 1)), gen)

    roles = ("t3", "s3gen", "ve", "tokenizer")          # the files a request must give
    slots = 1                                           # of MAX_MODELS this model takes

    def speak(self, text: str, language: str, voice: Voice, p: dict, style: str = "") -> tuple[np.ndarray, dict]:
        """One piece of text -> (its sound, {"tokens", "stopped", "t3", "decoder"}): T3's speech tokens, whether
        it ended them itself (else it ran to the ceiling), and the seconds T3 and the decoder took. `style` is for
        models that take a description (VoxCPM2); the others say the text as their voice does."""
        raise NotImplementedError


class Multilingual(Model):
    """Chatterbox Multilingual (and its fine-tunes, like Røst v3): a 0.5B Llama T3 with classifier-free
    guidance and a 10-step S3Gen."""

    family = "chatterbox-mtl"

    def __init__(self, files: dict):
        super().__init__(files)
        from safetensors.torch import load_file
        from chatterbox.models.s3gen import S3Gen
        from chatterbox.models.t3 import T3
        from chatterbox.models.t3.modules.t3_config import T3Config
        from chatterbox.models.tokenizers import MTLTokenizer
        t3 = T3(T3Config.multilingual())
        state = load_file(inside_models(files["t3"]))
        if "model" in state.keys():
            state = state["model"][0]
        t3.load_state_dict(state)
        self.t3 = t3.eval()
        s3gen = S3Gen()
        s3gen.load_state_dict(self.torch.load(inside_models(files["s3gen"]), map_location="cpu", weights_only=True))
        self.s3gen = s3gen.eval()
        self.tokenizer = MTLTokenizer(str(inside_models(files["tokenizer"])))

    def _with_exaggeration(self, v: Voice, exaggeration: float) -> Voice:
        from chatterbox.models.t3.modules.cond_enc import T3Cond
        if float(v.t3.emotion_adv[0, 0, 0]) == float(exaggeration):
            return v
        return Voice(T3Cond(speaker_emb=v.t3.speaker_emb, cond_prompt_speech_tokens=v.t3.cond_prompt_speech_tokens,
                            emotion_adv=exaggeration * self.torch.ones(1, 1, 1)), v.gen)

    def speak(self, text: str, language: str, voice: Voice, p: dict, style: str = "") -> tuple[np.ndarray, dict]:
        torch = self.torch
        import torch.nn.functional as F
        from chatterbox.mtl_tts import SUPPORTED_LANGUAGES, punc_norm
        from chatterbox.models.s3tokenizer import drop_invalid_tokens
        lang = (language or "").lower()
        if lang not in SUPPORTED_LANGUAGES:
            raise ValueError(f"language {language!r} is not one this model speaks ({', '.join(SUPPORTED_LANGUAGES)})")
        tokens = self.tokenizer.text_to_tokens(punc_norm(text), language_id=lang)
        tokens = torch.cat([tokens, tokens], dim=0)                       # two rows for classifier-free guidance
        tokens = F.pad(tokens, (1, 0), value=self.t3.hp.start_text_token)
        tokens = F.pad(tokens, (0, 1), value=self.t3.hp.stop_text_token)
        t0 = time.time()
        with torch.inference_mode():
            speech = self.t3.inference(t3_cond=voice.t3, text_tokens=tokens, max_new_tokens=max_tokens(text),
                                       temperature=p["temperature"], cfg_weight=p["cfg_weight"],
                                       repetition_penalty=p["repetition_penalty"], min_p=p["min_p"],
                                       top_p=p["top_p"])
        with torch.inference_mode():
            stats = {"tokens": int(speech.shape[-1]), "t3": time.time() - t0, "decoder": 0.0,
                     "stopped": bool(speech.numel()) and int(speech[0, -1]) == self.t3.hp.stop_speech_token}
            speech = drop_invalid_tokens(speech[0])
            speech = speech[speech < 6561]                                # only real speech tokens reach S3Gen
            if speech.numel() == 0:
                return np.zeros(0, np.float32), stats
            t1 = time.time()
            # upstream drops T3's last token: emitted just before the end with weak attention, it decodes to noise
            wav, _ = self.s3gen.inference(speech_tokens=speech, ref_dict=voice.gen)
            wav = wav.squeeze(0).detach().cpu().numpy()[: max(1, speech.numel() - 1) * TOKEN_SAMPLES]
            stats["decoder"] = time.time() - t1
        return self.watermarker.apply_watermark(wav, sample_rate=SR).astype(np.float32), stats


class Turbo(Model):
    """Chatterbox Turbo (and Røst v3 Turbo): a 350M GPT-2 T3 without guidance and a 2-step S3Gen - about three
    times faster. Voice clips must be longer than five seconds."""

    family = "chatterbox-turbo"

    def __init__(self, files: dict):
        super().__init__(files)
        from safetensors.torch import load_file
        from transformers import AutoTokenizer
        from chatterbox.models.s3gen import S3Gen
        from chatterbox.models.t3 import T3
        from chatterbox.models.t3.modules.t3_config import T3Config
        hp = T3Config(text_tokens_dict_size=50276)
        hp.llama_config_name = "GPT2_medium"
        hp.speech_tokens_dict_size = 6563
        hp.input_pos_emb = None
        hp.speech_cond_prompt_len = 375
        hp.use_perceiver_resampler = False
        hp.emotion_adv = False
        t3 = T3(hp)
        state = load_file(inside_models(files["t3"]))
        if "model" in state.keys():
            state = state["model"][0]
        t3.load_state_dict(state)
        del t3.tfmr.wte
        self.t3 = t3.eval()
        s3gen = S3Gen(meanflow=True)
        s3gen.load_state_dict(load_file(inside_models(files["s3gen"])), strict=True)
        self.s3gen = s3gen.eval()
        tok = AutoTokenizer.from_pretrained(str(inside_models(files["tokenizer"])))
        if tok.pad_token is None:
            tok.pad_token = tok.eos_token
        self.tokenizer = tok

    def _prepare(self, clip: np.ndarray, exaggeration: float) -> Voice:
        if len(clip) <= 5 * SR:
            raise ValueError("the voice clip must be longer than five seconds for this model")
        import pyloudnorm
        try:                                    # as Turbo does: the clip at -27 LUFS
            gain = 10.0 ** ((-27 - pyloudnorm.Meter(SR).integrated_loudness(clip)) / 20.0)
            if math.isfinite(gain) and gain > 0:
                clip = clip * gain
        except Exception:  # noqa: BLE001 - a clip it cannot measure is used as it is
            pass
        return super()._prepare(clip, 0.0)

    def speak(self, text: str, language: str, voice: Voice, p: dict, style: str = "") -> tuple[np.ndarray, dict]:
        torch = self.torch
        from chatterbox.tts_turbo import punc_norm
        from chatterbox.models.s3gen.const import S3GEN_SIL
        ids = self.tokenizer(punc_norm(text), return_tensors="pt", padding=True, truncation=True).input_ids
        limit = max_tokens(text)
        t0 = time.time()
        with torch.inference_mode():
            speech = self.t3.inference_turbo(t3_cond=voice.t3, text_tokens=ids, temperature=p["temperature"],
                                             top_k=int(p["top_k"]), top_p=p["top_p"],
                                             repetition_penalty=p["repetition_penalty"], max_gen_len=limit)
        with torch.inference_mode():
            n = int(speech.shape[-1])         # one before its loop and up to `limit` in it, the stop token removed
            stats = {"tokens": n, "stopped": n <= limit, "t3": time.time() - t0, "decoder": 0.0}
            speech = speech[speech < 6561]
            if speech.numel() == 0:
                return np.zeros(0, np.float32), stats
            t1 = time.time()
            speech = torch.cat([speech, torch.tensor([S3GEN_SIL] * 3, dtype=torch.long)])
            wav, _ = self.s3gen.inference(speech_tokens=speech, ref_dict=voice.gen, n_cfm_timesteps=2)
            stats["decoder"] = time.time() - t1
        wav = wav.squeeze(0).detach().cpu().numpy()
        return self.watermarker.apply_watermark(wav, sample_rate=SR).astype(np.float32), stats


class VoxCPM2(Model):
    """OpenBMB's VoxCPM2 (0.119.0; 2B, Apache-2.0, 30 languages with Danish): a MiniCPM-4 language model writes
    speech latents patch by patch (6.25 a second), a local DiT shapes each, an audio VAE makes 48 kHz sound (here
    resampled to SR). The voice: a description in parentheses before the text ("(An old man, deep and warm,
    heartfelt)Glædelig jul") - a new voice each time -, or a clip it clones, with a style ("(sad, quiet)...").
    Built in bf16 and filled weight by weight: the package's own loader builds it in float32 first (about 9 GB
    for a moment). bf16 holds about 5.5 GB; SPEECH_VOXCPM_DTYPE=float32 about 10.5 GB and every model slot."""

    family = "voxcpm2"
    roles = ("dir",)
    slots = MAX_MODELS          # alone: 5.5 GB in bf16 and up to 6.5 with a clip's encoding (measured 2026-12-04);
                                # a Chatterbox model and the check beside it come too close to the 12 GB

    def __init__(self, files: dict):
        import perth
        import torch
        from safetensors import safe_open
        from transformers import LlamaTokenizerFast
        from voxcpm.model.voxcpm2 import VoxCPM2Model, VoxCPMConfig
        from voxcpm.modules.audiovae import AudioVAEV2
        dtype = {"bfloat16": torch.bfloat16, "bf16": torch.bfloat16, "float32": torch.float32,
                 "fp32": torch.float32}.get(VOXCPM_DTYPE)
        if dtype is None:
            raise ValueError(f"SPEECH_VOXCPM_DTYPE is bfloat16 or float32, not {VOXCPM_DTYPE!r}")
        self.torch, self.files = torch, files
        self.voices: OrderedDict[str, Voice] = OrderedDict()
        self.default = None
        self.loaded_at = time.time()
        self.watermarker = perth.PerthImplicitWatermarker()      # as every model here: AI speech, marked
        self.dtype = "bfloat16" if dtype is torch.bfloat16 else "float32"
        folder = inside_models(files["dir"])
        for name in ("config.json", "model.safetensors", "tokenizer.json"):
            inside_models(str(folder / name))
        config = VoxCPMConfig.model_validate_json((folder / "config.json").read_text())
        config.device, config.dtype = "cpu", self.dtype
        config.max_length = 2048                        # the KV caches: a piece, its text and a 20 s clip fit
        vae = AudioVAEV2(config=config.audio_vae_config)                 # float32, as the package keeps it
        vae_file = folder / "audiovae.safetensors"
        if vae_file.is_file():
            from safetensors.torch import load_file
            state = load_file(str(vae_file))
        else:
            state = torch.load(str(inside_models(str(folder / "audiovae.pth"))), map_location="cpu",
                               weights_only=True)
        vae.load_state_dict(state.get("state_dict", state), strict=True)
        del state
        before = torch.get_default_dtype()
        torch.set_default_dtype(dtype)                  # built in its own dtype: no float32 copy first
        try:
            model = VoxCPM2Model(config, LlamaTokenizerFast.from_pretrained(str(folder)), vae, None, device="cpu")
        finally:
            torch.set_default_dtype(before)
        for name, child in model.named_children():      # what the package's .to(dtype) does, the VAE aside
            if name != "audio_vae":
                child.to(dtype)
        params = model.state_dict()
        with safe_open(str(folder / "model.safetensors"), framework="pt") as f:
            keys = set(f.keys())
            for k in keys:
                if k in params:
                    params[k].copy_(f.get_tensor(k))
        missing = [k for k in params if not k.startswith("audio_vae.") and k not in keys]
        if missing:
            raise ValueError(f"model.safetensors lacks {len(missing)} of VoxCPM2's weights ({missing[0]}, ...)")
        self.model = model.eval()

    def voice(self, clip: np.ndarray | None, key: str, exaggeration: float, cache: bool = True) -> Voice:
        """A clip's reference (kept for the next request when `cache`), or none: then the style makes the voice -
        and the request's pieces so far become its reference (adopt)."""
        if clip is None:
            return Voice(None, {})
        if key in self.voices:
            self.voices.move_to_end(key)
            return self.voices[key]
        v = Voice(None, {"cache": self._reference(clip), "fixed": True})
        if cache:
            self.voices[key] = v
            while len(self.voices) > 16:
                self.voices.popitem(last=False)
        return v

    def _reference(self, wav: np.ndarray) -> dict:
        """The package's _encode_wav for sound in hand (it reads a file): at most 20 s, at the VAE's rate, padded
        to whole patches, encoded."""
        import soxr
        torch, m = self.torch, self.model
        rate = m._encode_sample_rate
        x = torch.from_numpy(soxr.resample(wav.astype(np.float32), SR, rate)[: 20 * rate].astype(np.float32))
        x = x.unsqueeze(0)
        patch = m.patch_size * m.chunk_size
        if x.size(1) % patch:
            x = torch.nn.functional.pad(x, (0, patch - x.size(1) % patch))
        with torch.inference_mode():
            feat = m.audio_vae.encode(x, rate).cpu()
        return {"ref_audio_feat": feat.view(m.audio_vae.latent_dim, -1, m.patch_size).permute(1, 2, 0),
                "mode": "reference"}

    def adopt(self, voice: Voice, wav: np.ndarray) -> None:
        """After a piece in a voice made from the style: the rest of the request in that voice (the model makes a
        new voice each time it reads a description). The reference grows with each piece up to ADOPT_SECONDS: from
        one short piece (2.4 s) it cloned well with one seed of two here, from 9.8 s of speech well; continuing
        from the piece instead read the description aloud (2026-12-04)."""
        if voice is None or voice.gen.get("fixed"):
            return
        so_far = voice.gen.setdefault("so_far", [])
        so_far += [wav, np.zeros(int(PAUSE * SR), np.float32)]
        sound = np.concatenate(so_far)
        if len(sound) >= 2 * SR:
            voice.gen["cache"] = self._reference(sound)
        if len(sound) >= ADOPT_SECONDS * SR:
            voice.gen["fixed"] = True
            voice.gen.pop("so_far", None)

    def speak(self, text: str, language: str, voice: Voice, p: dict, style: str = "") -> tuple[np.ndarray, dict]:
        import soxr
        torch, m = self.torch, self.model
        target = f"({style}){text}" if style else text
        cap = min(int(len(m.text_tokenizer(target)) * 6.0 + 10), VOX_PATCHES)   # the package's own ceiling
        chunks: list[np.ndarray] = []
        t0 = time.time()
        with torch.inference_mode():
            gen = m._generate_with_prompt_cache(
                target_text=target, prompt_cache=(voice.gen.get("cache") if voice else None), min_len=2,
                max_len=VOX_PATCHES, inference_timesteps=int(p["timesteps"]), cfg_value=float(p["cfg_value"]),
                retry_badcase=False, streaming=True)          # streaming: the VAE decodes patch by patch (memory)
            try:
                for audio, _tokens, _feats in gen:
                    chunks.append(audio.reshape(-1).float().numpy())
            finally:
                gen.close()
        stats = {"tokens": len(chunks), "stopped": len(chunks) < cap, "t3": time.time() - t0, "decoder": 0.0}
        if not chunks:
            return np.zeros(0, np.float32), stats
        wav = soxr.resample(np.concatenate(chunks), m.sample_rate, SR).astype(np.float32)
        return self.watermarker.apply_watermark(wav, sample_rate=SR).astype(np.float32), stats


FAMILIES = {Multilingual.family: Multilingual, Turbo.family: Turbo, VoxCPM2.family: VoxCPM2}
DEFAULTS = {"exaggeration": 0.5, "cfg_weight": 0.5, "temperature": 0.8, "top_p": 0.95, "min_p": 0.05,
            "top_k": 1000, "repetition_penalty": 2.0, "cfg_value": 2.0, "timesteps": 10}
LIMITS = {"exaggeration": (0.0, 2.0), "cfg_weight": (0.0, 1.0), "temperature": (0.05, 2.0), "top_p": (0.05, 1.0),
          "min_p": (0.0, 1.0), "top_k": (0, 5000), "repetition_penalty": (1.0, 3.0), "cfg_value": (0.5, 5.0),
          "timesteps": (4, 30)}


class Speaker:
    """The loaded models (at most MAX_MODELS, least recently used goes first) and the one worker thread that
    runs them, so torch gets the CPU threads and /health stays responsive."""

    def __init__(self, threads: int):
        self.threads = threads
        self.models: OrderedDict[str, Model] = OrderedDict()
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="speak")
        self.lock = asyncio.Lock()
        self.busy = False
        self.last_used = time.time()
        self._mutex = threading.Lock()

    def model(self, spec: dict) -> Model:
        family = spec.get("family")
        if family not in FAMILIES:
            raise ValueError(f"unknown model family {family!r}")
        files = spec.get("files") or {}
        for role in FAMILIES[family].roles:
            if not files.get(role):
                raise ValueError(f"the model's {role} file is not given")
        for path in files.values():              # every file there and inside the models, before anything is built
            inside_models(str(path))
        key = str(spec.get("key") or "") + "|" + "|".join(f"{k}={files[k]}" for k in sorted(files))
        with self._mutex:
            if key in self.models:
                self.models.move_to_end(key)
                return self.models[key]
            need = FAMILIES[family].slots       # make room first: two models at once is what the memory holds
            while self.models and sum(getattr(m, "slots", 1) for m in self.models.values()) + need > MAX_MODELS:
                gone = self.models.popitem(last=False)[0]          # (no name may keep the old model alive)
                log.info("dropped %s", gone.split("|", 1)[0])
        give_back_memory()
        t0 = time.time()
        m = FAMILIES[family](files)
        m.label = str(spec.get("key") or family)
        log.info("loaded %s (%s) in %.1f s", m.label, family, time.time() - t0)
        with self._mutex:
            self.models[key] = m
        return m

    def listener(self, spec: dict) -> tuple[str, Listener]:
        """The check's recognition model (one kept; another folder replaces it)."""
        folder = inside_models(str(spec.get("dir") or ""))
        if not folder.is_dir() or not (folder / "config.json").is_file():
            raise ValueError(f"{spec.get('dir')} is not a speech recognition model's folder")
        key = str(spec.get("key") or folder.name)
        with self._mutex:
            have = getattr(self, "_listener", None)
            if have and have[0] == str(folder):
                return key, have[1]
        t0 = time.time()
        lis = Listener(folder)
        log.info("loaded the check %s in %.1f s", key, time.time() - t0)
        with self._mutex:
            self._listener = (str(folder), lis)
        return key, lis

    def free(self) -> int:
        with self._mutex:
            n = len(self.models) + (1 if getattr(self, "_listener", None) else 0)
            self.models.clear()
            self._listener = None
        give_back_memory()
        return n

    def loaded(self) -> list[str]:
        with self._mutex:
            return [getattr(m, "label", k.split("|", 1)[0]) for k, m in self.models.items()] + \
                (["check"] if getattr(self, "_listener", None) else [])

    def voices(self) -> int:
        """Voice prompts kept for the next request (the models' voice files, and clips sent with cache_voice)."""
        with self._mutex:
            return sum(len(m.voices) for m in self.models.values())

    async def run(self, fn, *args):
        return await asyncio.get_running_loop().run_in_executor(self.pool, fn, *args)


def params(body: dict) -> dict:
    out = {}
    for k, default in DEFAULTS.items():
        v = body.get(k)
        v = default if v is None else v
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError(f"{k} must be a number")
        lo, hi = LIMITS[k]
        out[k] = min(hi, max(lo, float(v)))
    return out


def clean_style(style) -> str:
    """A request's style for VoxCPM2: text of at most STYLE_CHARS, one line, without parentheses of its own (it
    goes inside the one pair before the text)."""
    style = style or ""
    if not isinstance(style, str) or len(style) > STYLE_CHARS:
        raise ValueError(f"style is text of at most {STYLE_CHARS} characters")
    style = re.sub(r"\s*,[\s,]*", ", ", re.sub(r"[()\[\]]", ",", style))     # brackets become commas, one at a time
    return re.sub(r"\s+", " ", style).strip(" ,")


def seed_all(seed: int) -> None:
    import torch
    random.seed(seed)
    np.random.seed(seed % 2**32)
    torch.manual_seed(seed)


# ---------------------------------------------------------------- HTTP

def make_app(speaker: Speaker, talk: Talk | None = None):
    from aiohttp import web
    cpu = cpu_name()
    talk = talk or Talk()

    async def health(_request):
        import torch
        return web.json_response({"ok": True, "torch": torch.__version__, "threads": speaker.threads, "cpu": cpu,
                                  "loaded": speaker.loaded() + talk.loaded(), "voices": speaker.voices(),
                                  "busy": speaker.busy,
                                  "voxcpm_dtype": VOXCPM_DTYPE})

    async def free(_request):
        async with speaker.lock:
            n = speaker.free()
        async with talk.lock:
            n += talk.free()
        give_back_memory()
        return web.json_response({"freed": n})

    async def hear(request):
        """One spoken turn -> its text (0.130.0)."""
        t0 = time.time()
        try:
            body = await request.json()
            if not isinstance(body, dict) or not body.get("audio"):
                raise ValueError("the body is {\"model\": ..., \"audio\": base64 WAV}")
            data = base64.b64decode(body["audio"], validate=True)
            if len(data) > HEAR_MAX_BYTES:
                raise ValueError(f"the turn is over {HEAR_MAX_BYTES // 2**20} MB; send 16 kHz 16-bit mono")
            spec = body.get("model") or {}
            talk._folder(spec, "config.json")
            wav = read_wav_16k(data)
        except (ValueError, TypeError, OSError, json.JSONDecodeError, base64.binascii.Error) as exc:
            return web.json_response({"error": str(exc)}, status=400)
        talk.last_used = time.time()
        try:
            async with talk.lock:
                ear = await talk.run(talk.get_ear, spec)
                t1 = time.time()
                text = await talk.run(ear.hear, wav)
        except Exception as exc:  # noqa: BLE001 - the Hub gets the reason, the log the trace
            log.exception("hear failed")
            return web.json_response({"error": f"{exc.__class__.__name__}: {exc}"[:500]}, status=500)
        finally:
            talk.last_used = time.time()
        return web.json_response({"text": text, "seconds": round(len(wav) / 16000, 2),
                                  "compute": round(time.time() - t1, 3), "total": round(time.time() - t0, 3)})

    async def say(request):
        """A sentence or two -> its sound (0.130.0)."""
        t0 = time.time()
        try:
            body = await request.json()
            if not isinstance(body, dict):
                raise ValueError("the body must be a JSON object")
            text = " ".join(str(body.get("text") or "").split())
            if not text:
                raise ValueError("there is no text to say")
            if len(text) > TALK_CHARS:
                raise ValueError(f"the text is {len(text)} characters; at most {TALK_CHARS} per /say")
            fmt = str(body.get("format") or "mp3").lower()
            if fmt not in FORMATS:
                raise ValueError(f"format is one of {', '.join(FORMATS)}")
            voice = str(body.get("voice") or "")
            spec = body.get("model") or {}
            talk._folder(spec, "model.safetensors")
        except (ValueError, TypeError, OSError, json.JSONDecodeError) as exc:
            return web.json_response({"error": str(exc)}, status=400)
        talk.last_used = time.time()
        try:
            async with talk.lock:
                model = await talk.run(talk.get_voice, spec)
                t1 = time.time()
                wav = await talk.run(model.say, text, voice)
                compute = time.time() - t1
            wav = trim(wav)
            if wav.size == 0:
                raise ValueError("the model produced no sound for this text")
            peak = float(np.max(np.abs(wav)))
            if peak > 0.98:
                wav = (wav * (0.98 / peak)).astype(np.float32)
            data = await talk.run(encode, wav, fmt)
        except ValueError as exc:
            return web.json_response({"error": str(exc)}, status=400)
        except Exception as exc:  # noqa: BLE001
            log.exception("say failed")
            return web.json_response({"error": f"{exc.__class__.__name__}: {exc}"[:500]}, status=500)
        finally:
            talk.last_used = time.time()
        mime = {"mp3": "audio/mpeg", "ogg": "audio/ogg", "flac": "audio/flac", "wav": "audio/wav"}[fmt]
        return web.Response(body=data, content_type=mime, headers={
            "X-Seconds": f"{len(wav) / SR:.2f}", "X-Compute": f"{compute:.3f}", "X-Total": f"{time.time() - t0:.3f}",
            "Cache-Control": "no-store"})

    async def speak(request):
        try:
            body = await request.json()
            if not isinstance(body, dict):
                raise ValueError("the body must be a JSON object")
            text = str(body.get("text") or "").strip()
            if not text:
                raise ValueError("there is no text to speak")
            if len(text) > MAX_TEXT:
                raise ValueError(f"the text is {len(text)} characters; at most {MAX_TEXT} per request")
            fmt = str(body.get("format") or "mp3").lower()
            if fmt not in FORMATS:
                raise ValueError(f"format is one of {', '.join(FORMATS)}")
            p = params(body)
            seed = int(body.get("seed") if body.get("seed") is not None else random.randint(1, 2**31 - 1))
            voice_spec = body.get("voice") or None
            if voice_spec is not None and not isinstance(voice_spec, dict):
                raise ValueError("voice is {\"path\": ...}, {\"audio\": base64 WAV} or null")
            clip_data = None
            cache_voice = True                    # a model's own voice file; a clip sent as audio only when asked
            if voice_spec:
                if voice_spec.get("path"):
                    path = inside_models(str(voice_spec["path"]))
                    if path.suffix.lower() != ".wav" or not path.is_file():
                        raise ValueError(f"{voice_spec['path']} is not a .wav file")
                    if path.stat().st_size > MAX_VOICE_BYTES:
                        raise ValueError("the voice clip is over 25 MB; 10-20 seconds of speech is enough")
                    clip_data = path.read_bytes()
                elif voice_spec.get("audio"):
                    clip_data = base64.b64decode(voice_spec["audio"], validate=True)
                    cache_voice = body.get("cache_voice") is True
                if clip_data is not None and len(clip_data) > MAX_VOICE_BYTES:
                    raise ValueError("the voice clip is over 25 MB; 10-20 seconds of speech is enough")
            pieces = split_text(text)
            if not pieces:
                raise ValueError("there is no text to speak")
            style = clean_style(body.get("style"))
            check_spec = body.get("check") or None
            if check_spec is not None and (not isinstance(check_spec, dict) or not check_spec.get("dir")):
                raise ValueError("check is {\"key\": ..., \"dir\": a recognition model's folder} or null")
            if check_spec:
                inside_models(str(check_spec["dir"]))
        except (ValueError, TypeError, OSError, json.JSONDecodeError, base64.binascii.Error) as exc:
            return web.json_response({"error": str(exc)}, status=400)

        resp = web.StreamResponse(headers={"Content-Type": "application/x-ndjson", "Cache-Control": "no-store"})
        await resp.prepare(request)

        async def send(obj: dict) -> None:
            await resp.write((json.dumps(obj) + "\n").encode())

        t0 = time.time()
        speaker.last_used = time.time()
        try:
            await send({"event": "queued", "busy": speaker.busy})
            async with speaker.lock:
                speaker.busy = True
                try:
                    await send({"event": "started", "pieces": len(pieces)})
                    model = await speaker.run(speaker.model, body.get("model") or {})
                    clip = None
                    key = ""
                    if clip_data is not None:
                        key = hashlib.sha256(clip_data).hexdigest()
                        clip = await speaker.run(read_wav, clip_data)
                        if len(clip) < 2 * SR:
                            raise ValueError("the voice clip is shorter than two seconds; 10-20 seconds works best")
                    voice = await speaker.run(model.voice, clip, key, p["exaggeration"], cache_voice)
                    checked: dict = {"pieces": 0, "again": 0, "unsure": []}
                    listener = None
                    if check_spec:
                        try:
                            listener = (await speaker.run(speaker.listener, check_spec))[1]
                        except Exception as exc:  # noqa: BLE001 - speech without the check rather than none
                            log.exception("the check's model could not load; speaking without it")
                            checked["error"] = f"{exc.__class__.__name__}: {exc}"[:300]
                    parts: list[np.ndarray] = []
                    totals = {"tokens": 0, "capped": 0, "t3": 0.0, "decoder": 0.0}
                    for i, (piece, pause) in enumerate(pieces):
                        def one(attempt, piece=piece, i=i):
                            seed_all(seed + i + attempt * 10007)          # the first try as before the check
                            sound, st = model.speak(piece, str(body.get("language") or "en"), voice, p, style)
                            return trim(sound), st

                        def heard(wav, piece=piece):
                            try:
                                text_heard = listener.hear(wav)
                            except Exception as exc:  # noqa: BLE001 - speech without the check rather than none
                                log.exception("the check could not listen; the rest goes unchecked")
                                checked["error"] = f"{exc.__class__.__name__}: {exc}"[:300]
                                return None
                            return text_heard, heard_against(piece, text_heard)
                        wav, st, listening = await best_take(speaker.run, one, heard if listener else None, send,
                                                             checked, piece, i, len(pieces))
                        if not listening:
                            listener = None
                        if hasattr(model, "adopt") and i + 1 < len(pieces):    # a designed voice keeps its sound
                            await speaker.run(model.adopt, voice, wav)
                        totals["tokens"] += st["tokens"]
                        totals["t3"] += st["t3"]
                        totals["decoder"] += st["decoder"]
                        if not st["stopped"]:
                            totals["capped"] += 1
                            log.warning("piece %d of %d ran to the ceiling of %d tokens: the model did not stop by "
                                        "itself", i + 1, len(pieces), max_tokens(piece))
                        parts.append(wav)
                        if pause and wav.size:
                            parts.append(np.zeros(int(pause * SR), np.float32))
                        await send({"event": "progress", "piece": i + 1, "pieces": len(pieces),
                                    "seconds": round(sum(len(x) for x in parts) / SR, 2)})
                    wav = np.concatenate(parts) if parts else np.zeros(0, np.float32)
                    if wav.size == 0:
                        raise ValueError("the model produced no sound for this text")
                    peak = float(np.max(np.abs(wav)))
                    if peak > 0.98:              # quieter as a whole rather than clipped by the encoder
                        wav = (wav * (0.98 / peak)).astype(np.float32)
                    data = await speaker.run(encode, wav, fmt)
                finally:
                    speaker.busy = False
                    speaker.last_used = time.time()
            await send({"event": "done", "format": fmt, "sample_rate": SR, "seconds": round(len(wav) / SR, 2),
                        "compute": round(time.time() - t0, 2), "seed": seed, "pieces": len(pieces),
                        "threads": speaker.threads, "tokens": totals["tokens"], "capped": totals["capped"],
                        "t3_seconds": round(totals["t3"], 2), "decoder_seconds": round(totals["decoder"], 2),
                        **({"check": checked} if check_spec else {}),
                        "audio": base64.b64encode(data).decode()})
        except (ConnectionResetError, asyncio.CancelledError):
            log.info("the Hub went away; stopped after the piece in hand")
            raise
        except ValueError as exc:
            await send({"event": "error", "message": str(exc)})
        except Exception as exc:  # noqa: BLE001 - the Hub gets the reason, the log the trace
            log.exception("speak failed")
            await send({"event": "error", "message": f"{exc.__class__.__name__}: {exc}"[:500]})
        await resp.write_eof()
        return resp

    app = web.Application(client_max_size=40 * 1024 * 1024)
    app.add_routes([web.get("/health", health), web.post("/free", free), web.post("/speak", speak),
                    web.post("/hear", hear), web.post("/say", say)])

    async def idle(_app):
        async def loop():
            while True:
                await asyncio.sleep(60)
                if speaker.loaded() and not speaker.busy and time.time() - speaker.last_used > IDLE_MIN * 60:
                    async with speaker.lock:
                        log.info("idle for %d minutes: freeing %d model(s)", IDLE_MIN, speaker.free())
                if talk.loaded() and not talk.lock.locked() and time.time() - talk.last_used > IDLE_MIN * 60:
                    async with talk.lock:
                        log.info("no talk for %d minutes: freeing %d model(s)", IDLE_MIN, talk.free())
                        give_back_memory()
        task = asyncio.get_running_loop().create_task(loop())
        yield
        task.cancel()

    app.cleanup_ctx.append(idle)
    return app


def warm_up() -> None:
    """librosa compiles its numba helpers on first use (seconds on a small CPU); do it before the first request."""
    try:
        import librosa
        x = np.sin(np.linspace(0, 2000, SR * 2)).astype(np.float32)
        librosa.resample(x, orig_sr=SR, target_sr=16000)
        librosa.effects.trim(x)
        np.abs(librosa.stft(x, n_fft=400, hop_length=160))
    except Exception:  # noqa: BLE001
        log.exception("warm-up failed")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    threads = cpu_threads()
    import torch
    torch.set_num_threads(threads)
    log.info("torch %s on %d CPU threads, models under %s", torch.__version__, threads, MODELS_ROOT)
    threading.Thread(target=warm_up, daemon=True).start()
    from aiohttp import web
    web.run_app(make_app(Speaker(threads)), host="0.0.0.0", port=PORT, access_log=None)


if __name__ == "__main__":
    main()
