"""One model per process. Run against scripts/sample.sh output only."""

import json
import os
import resource
import sys
import time
from pathlib import Path

t0 = time.perf_counter()
os.environ["HF_HUB_OFFLINE"] = "1"
import mlx.core as mx
import soundfile as sf
from mlx_audio import stt, vad

name = sys.argv[1]
speaker = "sortformer" in name
align = "Aligner" in name
audio, sr = sf.read(
    ".local/pair.wav" if speaker else ".local/voice.wav", dtype="float32"
)
assert sr == 16000
root = Path(os.environ["MODELS"])
t1 = time.perf_counter()
model = (vad if speaker else stt).load(str(root / name))
t2 = time.perf_counter()
for turn in range(2):
    before = time.perf_counter()
    opts = {} if speaker else {"language": "Chinese"}
    if align:
        opts["text"] = Path(".local/asr.txt").read_text()
    res = model.generate(audio, **opts)
    if speaker:
        result = [vars(s) for s in res.segments]
    elif align:
        result = res.segments
    else:
        result = res.text
        if "0.6B" in name:
            Path(".local/asr.txt").write_text(result)
    mx.synchronize()
    end = time.perf_counter()
    print(
        json.dumps(
            dict(
                name=name,
                run=turn,
                import_s=t1 - t0,
                load_s=t2 - t1,
                seconds=end - before,
                rtf=(end - before) * sr / len(audio),
                rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                metal=mx.get_peak_memory(),
                output=result,
            ),
            ensure_ascii=False,
        ),
        flush=True,
    )
