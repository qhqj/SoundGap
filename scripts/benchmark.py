"""Run a synthetic duration sweep. Each CLI invocation owns its inference memory."""

import json
import os
import resource
import subprocess
import sys
import time
from pathlib import Path

start = time.perf_counter()
os.environ["HF_HUB_OFFLINE"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
import psutil
from recognize import SMALL, infer

minutes = int(sys.argv[1])
wav = Path(f".local/bench{minutes}.wav")
subprocess.run(
    [
        "ffmpeg",
        "-v",
        "error",
        "-stream_loop",
        "-1",
        "-i",
        ".local/pair.wav",
        "-t",
        str(60 * minutes),
        "-y",
        wav,
    ],
    check=True,
)
before = psutil.swap_memory().used
started = time.perf_counter()


def log(phase, fraction):
    print(
        phase,
        round(fraction, 3),
        round(time.perf_counter() - started, 2),
        psutil.Process().memory_info().rss,
        flush=True,
    )


result = infer(
    wav,
    os.environ["MODELS"],
    sys.argv[2] if len(sys.argv) > 2 else SMALL,
    minutes == 1,
    log,
)
elapsed = time.perf_counter() - started
wav.unlink()
summary = dict(
    minutes=minutes,
    stats=result["stats"],
    rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    total=elapsed,
    rtf=elapsed / (minutes * 60),
    swap_delta=psutil.swap_memory().used - before,
    words=len(result["words"]),
    skipped=len(result["unaligned"]),
)
Path(f".local/bench{minutes}.json").write_text(json.dumps(result, ensure_ascii=False))
print(json.dumps(summary), flush=True)
