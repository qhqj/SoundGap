"""Render absolute source intervals without cumulative frame-duration rounding."""

import os
import re
import shutil
import subprocess as sp
from pathlib import Path

import numpy as np
from media import FF, source

VIDEO = {"mp4", "mov", "mkv"}
AUDIO = {"wav": "pcm_s16le", "flac": "flac", "mp3": "libmp3lame", "aac": "aac"}
TEXT = {"srt", "vtt", "txt", "ass"}


def clock(us, mode):
    rate = 100 if mode == "ass" else 1000
    sec, f = divmod(round(us * rate / 1e6), rate)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if mode == "ass":
        return f"{h}:{m:02}:{s:02}.{f:02}"
    return f"{h:02}:{m:02}:{s:02}" + ("," if mode == "srt" else ".") + f"{f:03}"


def color(c):
    if not re.fullmatch("#[0-9a-fA-F]{6}", c):
        raise ValueError("字幕颜色格式错误")
    return "&H00" + c[5:] + c[3:5] + c[1:3]


def subtitle(cues, mode, style):
    result = "WEBVTT\n\n" if mode == "vtt" else ""
    if mode == "ass":
        font = re.sub(r"[,\r\n]", "", str(style.get("font", "PingFang SC")))
        size = int(style.get("size", 42))
        bg = 3 if style.get("background") else 1
        outline = float(style.get("stroke", 2))
        fg = color(style.get("color", "#ffffff"))
        edge = color(style.get("edge", "#000000"))
        margin = int(style.get("margin", 45))
        weight = -1 if style.get("bold") else 0
        result = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1280
PlayResY: 720
ScaledBorderAndShadow: yes
WrapStyle: 0
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font},{size},{fg},&H000000FF,{edge},&H88000000,{weight},0,0,0,100,100,0,0,{bg},{outline},1,2,50,50,{margin},1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    for i, c in enumerate(cues, 1):
        a, b = clock(c["a"], mode), clock(c["b"], mode)
        text = c["text"].strip().replace("\r", "")
        if mode == "ass":
            text = (
                text.replace("\\", "＼")
                .replace("{", "｛")
                .replace("}", "｝")
                .replace("\n", r"\N")
            )
            result += f"Dialogue: 0,{a},{b},Default,,0,0,0,,{text}\n"
        elif mode == "txt":
            result += text + "\n"
        else:
            if mode == "srt":
                result += str(i) + "\n"
            result += f"{a} --> {b}\n{text}\n\n"
    return result


def video_filter(spans):
    # A balanced expression avoids nesting linearly in the number of edits.
    offsets = []
    out = 0
    for a, b in spans:
        offsets.append(out - a)
        out += b - a

    def branch(i, j, select):
        if i + 1 == j:
            a, b = spans[i]
            return f"gte(pts,{a})*lt(pts,{b})" if select else str(offsets[i])
        k = (i + j) // 2
        t = "pts" if select else "PTS"
        return (
            f"if(lt({t},{spans[k][0]}),{branch(i, k, select)},{branch(k, j, select)})"
        )

    return f"settb=AVTB,select='{branch(0, len(spans), True)}',setpts='PTS+({branch(0, len(spans), False)})'"


def pcm(path, track, channels, rate, spans, mutes, report):
    # Decode once, copy exactly the cumulative number of kept samples.
    samples = lambda t: round(t * rate / 1e6)
    pieces = []
    total = 0
    for a, b in spans:
        count = samples(total + b - a) - samples(total)
        pieces.append((samples(a), samples(a) + count))
        total += b - a
    silences = [(samples(x["a"]), samples(x["b"])) for x in mutes]
    block = rate * channels * 4
    args = [
        FF,
        "-nostdin",
        "-v",
        "error",
        *source(path),
        "-map",
        f"0:a:{track}",
        "-af",
        "aresample=async=1:first_pts=0",
        "-ar",
        str(rate),
        "-ac",
        str(channels),
        "-f",
        "f32le",
        "-",
    ]
    with sp.Popen(args, stdout=sp.PIPE) as proc, open("audio.pcm", "wb") as f:
        pos = k = 0
        while buf := proc.stdout.read(block):
            data = np.frombuffer(buf, np.float32).reshape(-1, channels).copy()
            end = pos + len(data)
            for a, b in silences:
                if b <= pos or a >= end:
                    continue
                data[max(0, a - pos) : b - pos] = 0
            while k < len(pieces):
                a, b = pieces[k]
                if a >= end:
                    break
                i, j = max(a, pos), min(b, end)
                if j > i:
                    chunk = data[i - pos : j - pos]
                    fade = min(round(0.003 * rate), (b - a) // 2)
                    if fade and (i < a + fade or j > b - fade):
                        t = np.arange(i, j)
                        chunk *= np.clip(np.minimum(t - a, b - 1 - t) / fade, 0, 1)[
                            :, None
                        ]
                    chunk.tofile(f)
                if b > end:
                    break
                k += 1
            pos = end
            report("处理音频", min(0.99, pos / pieces[-1][1]))
        if proc.wait():
            raise ValueError("音轨解码失败")
        f.truncate(samples(total) * channels * 4)
    return ["-f", "f32le", "-ar", str(rate), "-ac", str(channels), "-i", "audio.pcm"]


def encode(args, duration, report):
    with sp.Popen(
        [
            FF,
            "-hide_banner",
            "-loglevel",
            "error",
            "-nostdin",
            "-y",
            "-progress",
            "pipe:1",
            *args,
        ],
        stdout=sp.PIPE,
        text=True,
    ) as p:
        for line in p.stdout:
            if line.startswith("out_time_us=") and line.split("=")[1].strip().isdigit():
                report("编码导出", min(1, int(line.split("=")[1]) / duration))
        if p.wait():
            raise ValueError("编码失败，请检查格式与编码器")


def subtitle_language(req):
    if req.get("view") == "双语":
        return "mul"
    if req.get("view") == "译文":
        return {
            "zh": "zho",
            "zh-Hant": "zho",
            "en": "eng",
            "ja": "jpn",
            "ko": "kor",
            "fr": "fra",
            "de": "deu",
            "es": "spa",
        }.get(req.get("targetLang"), "und")
    return "und"


def render(req, meta, job, out, report):
    ext = req["ext"]
    style = req.get("style", {})
    cues = job["cues"]
    spans = [(int(s["a"]), int(s["b"])) for s in job["keep"]]
    if not spans or any(
        a < 0 or a >= b or b > meta["duration"] or i and a < spans[i - 1][1]
        for i, (a, b) in enumerate(spans)
    ):
        raise ValueError("无效的导出范围")
    duration = sum(b - a for a, b in spans)
    if ext in TEXT:
        if not cues:
            raise ValueError("请先生成字幕")
        out.write_text(subtitle(cues, ext, style), encoding="utf8")
        return
    path = req["path"]
    video = ext in VIDEO
    if video and not meta["video"]:
        raise ValueError("当前素材没有视频")
    if not video and not meta["audio"]:
        raise ValueError("当前素材没有音频")
    args = source(path) if video else []
    maps = []
    if meta["audio"]:
        track = int(req["track"])
        a = meta["audio"][track]
        rate = int(a["sample_rate"]) if ext in ["wav", "flac"] else 48000
        args += pcm(
            path,
            track,
            min(a["channels"], 2),
            rate,
            spans,
            req.get("mutes", []),
            report,
        )
        maps += ["-map", "1:a" if video else "0:a", "-c:a", AUDIO.get(ext, "aac")]
        if ext not in ["wav", "flac"]:
            maps += ["-b:a", str(int(req.get("audioRate", 192))) + "k"]
    if not video:
        encode(args + maps + [str(out)], duration, report)
        return
    filters = video_filter(spans)
    if req.get("width"):
        filters += f",scale={int(req['width'])}:-2"
    if req.get("fps"):
        filters += f",fps={float(req['fps'])}"
    mode = req.get("sub", "none")
    if mode != "none":
        if not cues:
            raise ValueError("尚无可用字幕")
        if mode == "hard":
            Path("text.ass").write_text(subtitle(cues, "ass", style))
            filters += ",ass=text.ass"
        else:
            Path("text.srt").write_text(subtitle(cues, "srt", style))
            args += ["-i", "text.srt"]
            maps += [
                "-map",
                "2:s" if meta["audio"] else "1:s",
                "-c:s",
                "srt" if ext == "mkv" else "mov_text",
                "-metadata:s:s:0",
                "language=" + subtitle_language(req),
            ]
    Path("video.filter").write_text(filters)
    args += [
        "-map",
        "0:" + str(meta["video"]["index"]),
        *maps,
        "-/filter:v",
        "video.filter",
        "-pix_fmt",
        "yuv420p",
        "-fps_mode",
        "vfr",
    ]
    hevc = req.get("codec") == "hevc"
    if hevc and ext != "mkv":
        args += ["-tag:v", "hvc1"]
    if ext != "mkv":
        args += ["-movflags", "+faststart"]
    if not req.get("fps"):
        args += ["-enc_time_base", "1:1000000"]
    rate = int(req.get("bitrate", 6))
    if req.get("hw"):
        try:
            encode(
                args
                + [
                    "-c:v",
                    "hevc_videotoolbox" if hevc else "h264_videotoolbox",
                    "-allow_sw",
                    "0",
                    "-b:v",
                    str(rate) + "M",
                    str(out),
                ],
                duration,
                report,
            )
            return
        except ValueError:
            report("硬件不可用，改用软件编码")
    encode(
        args
        + [
            "-c:v",
            "libx265" if hevc else "libx264",
            "-preset",
            "fast",
            "-crf",
            str(int(req.get("crf", 19))),
            str(out),
        ],
        duration,
        report,
    )


def export(req, meta, report):
    target = Path(req["target"])
    jobs = req["jobs"]
    files = [
        target
        if len(jobs) == 1
        else target.with_name(f"{target.stem}_{i + 1:03}{target.suffix}")
        for i in range(len(jobs))
    ]
    if not jobs or any(os.path.lexists(f) for f in files):
        raise FileExistsError("输出重名或没有可用片段")
    for i, (job, f) in enumerate(zip(jobs, files)):

        def stage(name, progress=0):
            report(f"{name} {i + 1}/{len(jobs)}", progress)

        out = Path("result." + req["ext"])
        render(req, meta, job, out, stage)
        if not out.stat().st_size:
            raise ValueError("导出为空")
        try:
            os.link(out, f)
        except FileExistsError:
            raise
        except OSError:
            with f.open("xb") as dest, out.open("rb") as src:
                shutil.copyfileobj(src, dest)
        out.unlink()
    return list(map(str, files))
