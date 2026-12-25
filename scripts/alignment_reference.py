"""Estimate edge offsets against energy on isolated synthetic words."""

import os
import subprocess
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"
import numpy as np
import soundfile as sf
from mlx_audio import stt

samples = np.zeros(8000, "float32")
bounds = []
for c in "声隙测试时间定位":
    subprocess.run(["say", "-v", "Tingting", "-o", ".local/unit.aiff", c], check=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            ".local/unit.aiff",
            "-ar",
            "16000",
            ".local/unit.wav",
        ],
        check=True,
    )
    wave = sf.read(".local/unit.wav", dtype="float32")[0]
    indices = np.flatnonzero(abs(wave) > 0.01)
    bounds.append((np.array([indices[0], indices[-1]]) + len(samples)) / 16000)
    samples = np.concatenate([samples, wave, np.zeros(6400, "float32")])
model = stt.load(str(Path(os.environ["MODELS"]) / "Qwen3-ForcedAligner-0.6B-8bit"))
r = model.generate(samples, text="声隙测试时间定位", language="Chinese")
print(r.segments)
diff = np.absolute(np.array([[u.start_time, u.end_time] for u in r]) - bounds) * 1000
print("mean_ms", diff.mean(axis=0), "max_ms", diff.max(axis=0))
