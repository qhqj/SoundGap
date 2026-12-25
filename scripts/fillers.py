"""Compare written filler occurrences on the TTS prefix, not semantic cut quality."""

import os, re, gc
from collections import Counter
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"
import numpy as np
import soundfile as sf
from mlx_audio import stt
from mlx import core as mx

pattern = re.compile("嗯嗯|啊啊|我我我|这个这个|那个|这个|就是|然后|嗯|啊|呃|额")


def terms(s):
    return Counter(pattern.findall(re.sub(r"[^一-龥]", "", s.split("方案")[0])))


ref = terms("嗯啊呃额那个这个就是然后嗯嗯啊啊我我我这个这个")
audio, sr = sf.read(".local/voice.wav", dtype="float32")
assert sr == 16000
noise = np.random.default_rng(42).normal(size=len(audio)).astype(np.float32)
noise *= np.sqrt(np.mean(audio**2) / np.mean(noise**2)) / 10 ** (15 / 20)
for size in ["0.6B", "1.7B"]:
    m = stt.load(str(Path(os.environ["MODELS"]) / ("Qwen3-ASR-" + size + "-8bit")))
    for name, wav in [("clean", audio), ("15dB", audio + noise)]:
        text = m.generate(wav, language="Chinese").text
        hyp = terms(text)
        tp = sum((hyp & ref).values())
        print(
            size,
            name,
            tp,
            sum(ref.values()),
            sum(hyp.values()) - tp,
            sum(hyp.values()),
            text,
            flush=True,
        )
    del m
    gc.collect()
    mx.clear_cache()
