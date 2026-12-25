import base64
import hashlib
import json
import os
import subprocess as sp
from fractions import Fraction
from pathlib import Path

import numpy as np
import soundfile as sf
from imageio_ffmpeg import get_ffmpeg_exe

FF = get_ffmpeg_exe()
PROBE = os.getenv("FFPROBE", "ffprobe")


def probe(path):
    p = Path(path)
    result = json.loads(
        sp.check_output(
            [
                PROBE,
                "-v",
                "error",
                "-protocol_whitelist",
                "file,pipe",
                "-show_streams",
                "-show_format",
                "-of",
                "json",
                str(p),
            ]
        )
    )
    streams = result["streams"]
    audio = [s for s in streams if s["codec_type"] == "audio"]
    video = next(
        (
            s
            for s in streams
            if s["codec_type"] == "video" and not s["disposition"].get("attached_pic")
        ),
        None,
    )
    if not (audio or video):
        raise ValueError("没有可用的音视频流")
    dur = round(float(result["format"]["duration"]) * 1e6)
    if dur <= 0:
        raise ValueError("无法获取时长")
    with p.open("rb") as f:
        h = hashlib.sha256(str(p.stat().st_size).encode())
        for pos in [0, p.stat().st_size // 2, max(0, p.stat().st_size - 131072)]:
            f.seek(pos)
            h.update(f.read(131072))
    rot = next(
        (
            d["rotation"]
            for d in (video or {}).get("side_data_list", [])
            if "rotation" in d
        ),
        0,
    )
    return dict(
        duration=dur,
        fingerprint=h.hexdigest(),
        streams=streams,
        audio=audio,
        video=video,
        rotation=rot,
        start=float(result["format"].get("start_time", 0)),
        name=p.name,
        fps=float(Fraction(video["avg_frame_rate"]))
        if video and video["avg_frame_rate"] != "0/0"
        else 0,
    )


def ff(args, **kw):
    return sp.run(
        [FF, "-nostdin", "-loglevel", "error", "-y", *map(str, args)], check=True, **kw
    )


def source(path):
    return ["-protocol_whitelist", "file,pipe", "-i", str(path)]


def cached(target, write):
    if not target.is_file():
        temp = target.with_name("part-" + target.name)
        write(temp)
        os.replace(temp, target)
    return target


def audio_file(path, track, folder):
    return cached(
        folder / "speech.wav",
        lambda out: ff(
            [
                *source(path),
                "-map",
                f"0:a:{track}",
                "-af",
                "aresample=async=1:first_pts=0",
                "-ac",
                "1",
                "-ar",
                "16000",
                out,
            ]
        ),
    )


def index_frames(path, meta, folder):
    # Keep presentation timestamps, never decoded pictures.
    def build(out):
        result = sp.check_output(
            [
                PROBE,
                "-v",
                "error",
                "-protocol_whitelist",
                "file,pipe",
                "-select_streams",
                str(meta["video"]["index"]),
                "-show_entries",
                "packet=pts_time",
                "-of",
                "csv=p=0",
                path,
            ]
        )
        pts = sorted(
            set(
                round((float(x.split(b",")[0]) - meta["start"]) * 1e6)
                for x in result.splitlines()
                if x.split(b",")[0] not in (b"", b"N/A")
            )
        )
        with out.open("wb") as f:
            np.save(f, np.asarray(pts, dtype="<i8"))

    pts = np.load(cached(folder / "pts.npy", build))
    if len(pts) > 2:
        delta = np.diff(pts)
        meta["vfr"] = bool(
            np.ptp(delta) > max(2, 1.1e6 * float(Fraction(meta["video"]["time_base"])))
        )
    return base64.b64encode(pts.tobytes()).decode()


def peaks(path, track, folder):
    def build(out):
        # Preserve L/R at 10 ms. Use the min/max pyramid in the renderer.
        with (
            sp.Popen(
                [
                    FF,
                    "-v",
                    "error",
                    *source(path),
                    "-map",
                    f"0:a:{track}",
                    "-af",
                    "aresample=async=1:first_pts=0",
                    "-ac",
                    "2",
                    "-ar",
                    "12000",
                    "-f",
                    "s16le",
                    "-",
                ],
                stdout=sp.PIPE,
            ) as proc,
            out.open("wb") as f,
        ):
            while buf := proc.stdout.read(480 * 1000):
                data = np.frombuffer(buf + b"\0" * (-len(buf) % 480), "<i2").reshape(
                    -1, 120, 2
                )
                np.stack([data.min(axis=1), data.max(axis=1)], axis=2).astype(
                    "<i2"
                ).tofile(f)
            if proc.wait():
                raise ValueError("波形解码失败")

    return base64.b64encode(cached(folder / "peaks.bin", build).read_bytes()).decode()


def thumbs(path, meta, folder, start, end, count):
    count = max(1, min(int(count), 48))
    dur = max(0.04, (end - start) / 1e6)

    def build(out):
        vf = f"fps={count / dur:.9f}:round=up,scale=144:80:force_original_aspect_ratio=decrease,pad=144:80:(ow-iw)/2:(oh-ih)/2,tile={count}x1"
        ff(
            [
                "-ss",
                start / 1e6,
                *source(path),
                "-map",
                "0:" + str(meta["video"]["index"]),
                "-t",
                dur,
                "-vf",
                vf,
                "-frames:v",
                1,
                "-q:v",
                4,
                out,
            ]
        )

    return base64.b64encode(
        cached(folder / f"{start}-{end}-{count}.jpg", build).read_bytes()
    ).decode()


def analyze(path, meta, track, folder, report, proxy=False):
    data = dict(meta=meta)
    if meta["audio"]:
        report("波形分析", 0.12)
        data["peaks"] = peaks(path, track, folder)
    if meta["video"]:
        report("读取帧时间", 0.45)
        data["frames"] = index_frames(path, meta, folder)
        report("生成缩略图", 0.6)
        try:
            data["thumbs"] = thumbs(path, meta, folder, 0, meta["duration"], 18)
        except (OSError, sp.SubprocessError):
            pass
    if proxy or track != 0:
        report("生成兼容预览", 0.75)

        def build(out):
            args = source(path)
            if meta["video"]:
                args += [
                    "-map",
                    "0:" + str(meta["video"]["index"]),
                    "-vf",
                    "scale=trunc(iw/2)*2:trunc(ih/2)*2",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:v",
                    "h264_videotoolbox",
                    "-b:v",
                    "5M",
                    "-fps_mode",
                    "vfr",
                ]
            if meta["audio"]:
                args += ["-map", f"0:a:{track}", "-c:a", "aac"]
            ff([*args, out])

        data["proxy"] = str(cached(folder / "preview.mp4", build))
    return data


def pauses(wav, threshold, minimum, protect, regions):
    ranges = []
    with sf.SoundFile(wav) as f:
        pos = 0
        start = None
        for block in f.blocks(blocksize=160000, dtype="float32", fill_value=0):
            rms = np.sqrt(np.mean(block.reshape(-1, 160) ** 2, axis=1))
            for quiet in rms < 10 ** (float(threshold) / 20):
                if quiet and start is None:
                    start = pos
                if not quiet and start is not None:
                    ranges.append((start, pos))
                    start = None
                pos += 10000
        if start is not None:
            ranges.append((start, round(len(f) / 16000 * 1e6)))
    if protect < 0 or minimum <= 0:
        raise ValueError("请检查保护和静音时长")
    quiet = []
    k = 0
    for a, b in ranges:
        while k < len(regions) and regions[k][1] <= a:
            k += 1
        j = k
        while j < len(regions) and regions[j][0] < b:
            x, y = regions[j]
            if x > a:
                quiet.append((a, x))
            a = max(a, y)
            j += 1
        if a < b:
            quiet.append((a, b))
    return [
        dict(a=a + protect, b=b - protect, text="停顿")
        for a, b in quiet
        if b - a >= minimum and b - a > 2 * protect
    ]
