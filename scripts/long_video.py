"""One-hour synthetic container smoke test, low resolution, not a throughput benchmark."""

import os
import sys
import time
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from tempfile import TemporaryDirectory

import media
import recognize
from render import export

source = Path(".local/pair.wav").resolve()
with TemporaryDirectory(dir=".local") as temp:
    folder = Path(temp).resolve()
    os.chdir(folder)
    p = folder / "long.mp4"
    start = time.monotonic()
    media.ff(
        [
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x180:rate=2",
            "-stream_loop",
            "-1",
            "-i",
            source,
            "-t",
            "3600",
            "-c:v",
            "libx264",
            "-crf",
            30,
            "-preset",
            "ultrafast",
            "-c:a",
            "aac",
            "-b:a",
            "64k",
            p,
        ]
    )

    def log(*args):
        print(round(time.monotonic() - start, 2), *args, flush=True)

    m = media.probe(p)
    data = media.analyze(str(p), m, 0, folder, log)
    log(
        "import",
        m["duration"],
        m["fps"],
        p.stat().st_size,
        len(data["peaks"]),
        len(data.get("thumbs", "")),
    )
    wav = media.audio_file(p, 0, folder)
    result = recognize.infer(wav, os.environ["MODELS"], speakers=True, report=log)
    log(
        result["stats"],
        len(result["words"]),
        len(result["unaligned"]),
        {w["speaker"] for w in result["words"]},
    )
    keep = [dict(a=i * 36000000, b=(i + 1) * 36000000 - 1000000) for i in range(100)]
    req = dict(
        path=str(p),
        target=str(folder / "edited.mp4"),
        track=0,
        ext="mp4",
        sub="none",
        hw=True,
        bitrate=1,
        jobs=[dict(keep=keep, cues=[])],
    )
    edited = export(req, m, lambda *args: None)[0]
    info = media.probe(edited)
    assert abs(info["duration"] - 3500000000) < 500000
    media.ff(["-xerror", "-i", edited, "-f", "null", "-"])
    log(
        "decoded",
        info["duration"],
        info["video"]["duration"],
        info["audio"][0]["duration"],
    )
