"""Offline MLX evaluation and inference on mono 16 kHz PCM."""

import gc
import hashlib
import json
import time
import unicodedata
from pathlib import Path

import numpy as np
import soundfile as sf
from models import ALIGN, LARGE, SMALL, SPEAKER, VAD

SR = 16000


def chunks(stream):
    """Prefer a quiet boundary near 24 s, give both passes 450 ms context."""
    i = 0
    while i < len(stream):
        j = len(stream)
        if j - i > 27 * SR:
            start = i + 20 * SR
            stream.seek(start)
            levels = np.mean(
                stream.read(6 * SR, dtype="float32").reshape(-1, 800) ** 2, axis=1
            )
            # Break ties near the centre of a pause.
            j = (
                start
                + int(
                    np.argmin(
                        np.convolve(levels, [1, 2, 4, 2, 1], mode="same")
                        + np.abs(np.arange(len(levels)) - 80) * 1e-12
                    )
                )
                * 800
                + 400
            )
        a, b = max(0, i - 7200), min(len(stream), j + 7200)
        yield i, j, a, b
        i = j


def flatten(text):
    letters, indices = [], []
    for i, c in enumerate(text):
        if unicodedata.category(c)[0] in "LN" or c == "'":
            letters.append(c.lower())
            indices.append(i)
    return "".join(letters), indices


def bind(text, segments):
    """Keep punctuation with adjacent tokens. Never interpolate missing units."""
    clean, index = flatten(text)
    cursor = 0
    pairs = []
    for token in segments:
        s = flatten(token["text"])[0]
        if not s:
            continue
        k = clean.find(s, cursor)
        if k == -1:
            continue
        pairs.append((index[k], token))
        cursor = k + len(s)
    for i, (pos, token) in enumerate(pairs):
        end = pairs[i + 1][0] if i + 1 < len(pairs) else len(text)
        yield token, text[pos if i else 0 : end]


def infer(
    wav,
    root,
    asr=SMALL,
    speakers=False,
    report=lambda *args: None,
    corrected=None,
    offset=0,
    language="Chinese",
    resume=False,
):
    import mlx.core as mx
    from mlx_audio import stt, vad

    if asr not in (SMALL, LARGE):
        raise ValueError("未知模型")
    root = Path(root)
    stats = {}

    def load(name):
        report("加载 " + name, 0)
        t = time.perf_counter()
        model = (vad if name == SPEAKER else stt).load(str(root / name))
        stats[name] = round(time.perf_counter() - t, 3)
        return model

    def free():
        gc.collect()
        mx.clear_cache()

    with sf.SoundFile(wav) as f:
        assert f.samplerate == SR and f.channels == 1
        parts = list(chunks(f))
        if corrected is not None and len(parts) != 1:
            raise ValueError("请选取不超过 27 秒的片段")
        raw = []
        signature = hashlib.sha256(
            json.dumps([asr, language, parts]).encode()
        ).hexdigest()[:20]
        checkpoint = Path(wav).with_suffix("." + signature + ".partial.json")
        if corrected is None:
            if resume and checkpoint.is_file():
                raw = json.loads(checkpoint.read_text())
            model = load(asr)
            t = time.perf_counter()
            for n, (i, j, a, b) in enumerate(parts):
                if n < len(raw):
                    report("恢复语音识别", (n + 1) / len(parts))
                    continue
                f.seek(a)
                samples = f.read(b - a, dtype="float32")
                text = ""
                if np.max(abs(samples), initial=0) > 1e-5:
                    text = model.generate(
                        samples, language=language, max_tokens=512
                    ).text.strip()
                raw.append(dict(start=a, end=b, text=text))
                if resume:
                    temp = checkpoint.with_suffix(".tmp")
                    temp.write_text(json.dumps(raw, ensure_ascii=False))
                    temp.replace(checkpoint)
                report("语音识别", (n + 1) / len(parts))
                mx.clear_cache()
            stats["asr"] = time.perf_counter() - t
            del model
            free()
        else:
            raw = [dict(start=0, end=len(f), text=corrected)]
        model = load(ALIGN)
        words = []
        skipped = []
        t = time.perf_counter()
        for n, (i, j, a, b) in enumerate(parts):
            f.seek(a)
            text = raw[n]["text"]
            if flatten(text)[0]:
                out = model.generate(
                    f.read(b - a, dtype="float32"),
                    text=text,
                    language=language or "Chinese",
                )
                pending = ""
                for unit, label in bind(text, out.segments):
                    s = a + round(unit["start"] * SR)
                    e = min(b, a + round(unit["end"] * SR))
                    if not i * 2 <= s + e < j * 2:
                        continue
                    start = offset + round(s * 1e6 / SR)
                    end = offset + round(e * 1e6 / SR)
                    if end <= start:
                        skipped.append(label)
                        if words and 0 <= start - words[-1]["b"] <= 80000:
                            words[-1]["text"] += label
                            words[-1]["review"] = True
                        else:
                            pending += label
                        continue
                    if words and start < words[-1]["b"]:
                        prev = words[-1]
                        if (
                            prev["text"] == label
                            and prev["a"] <= start
                            and end <= prev["b"] + 40000
                        ):
                            continue
                    words.append(
                        dict(
                            a=start,
                            b=end,
                            text=pending + label,
                            speaker="",
                            review=bool(pending),
                        )
                    )
                    pending = ""
            report("强制对齐", (n + 1) / len(parts))
            mx.clear_cache()
        stats["align"] = time.perf_counter() - t
        del model
        free()
        if speakers:
            model = load(SPEAKER)
            t = time.perf_counter()
            f.seek(0)
            names = {}

            # Streaming output preserves speaker slots within a recording.
            def stamp(seg, correction=0):
                if seg.speaker not in names:
                    names[seg.speaker] = chr(65 + len(names))
                return (
                    offset + round((seg.start + correction) * 1e6),
                    offset + round((seg.end + correction) * 1e6),
                    names[seg.speaker],
                )

            turns = []
            if len(f) < 90 * SR:
                turns = [
                    stamp(x) for x in model.generate(f.read(dtype="float32")).segments
                ]
            else:
                # feed() offsets segments by processed feature frames. Snap that
                # origin to the exact PCM position to remove block padding drift.
                state = model.init_streaming_state()
                proc = model._processor_config
                step = (
                    proc.hop_length
                    * model.config.fc_encoder_config.subsampling_factor
                    / proc.sampling_rate
                )
                block = SR * 8
                for pos in range(0, len(f), block):
                    shift = pos / SR - state.frames_processed * step
                    samples = f.read(block, dtype="float32", fill_value=0)
                    packet, state = model.feed(samples, state, sample_rate=SR)
                    turns.extend(stamp(x, shift) for x in packet.segments)
                    report("说话人区分", min(1, (pos + block) / len(f)))
                del state
            turns.sort()
            cursor = 0
            for w in words:
                while cursor < len(turns) and turns[cursor][1] <= w["a"]:
                    cursor += 1
                active = set()
                for k in range(cursor, len(turns)):
                    a, b, name = turns[k]
                    if a >= w["b"]:
                        break
                    if b > w["a"]:
                        active.add(name)
                w["speaker"] = "+".join(sorted(active))
            stats["speaker"] = time.perf_counter() - t
            del model
            free()
    if corrected is None and resume:
        checkpoint.unlink(missing_ok=True)
    stats["metal"] = mx.get_peak_memory()
    return dict(words=words, raw=raw, unaligned=skipped, stats=stats)


def speech_regions(wav, root):
    from mlx_audio import vad

    model = vad.load(str(Path(root) / VAD))
    spans = []
    with sf.SoundFile(wav) as f:
        for pos in range(0, len(f), SR * 60):
            data = f.read(60 * SR, dtype="float32")
            for r in model.generate(
                data, sample_rate=SR, return_seconds=True
            ).timestamps:
                spans.append([round((pos / SR + r[k]) * 1e6) for k in ["start", "end"]])
    return spans
