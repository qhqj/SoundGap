import json
import os
import sys
import traceback
from pathlib import Path

from media import analyze, audio_file, cached, ff, pauses, probe, source, thumbs
from models import install
from recognize import infer, speech_regions


def report(stage, progress=0, **extra):
    print(json.dumps(dict(stage=stage, progress=progress, **extra)), flush=True)


def run(req):
    op = req["op"]
    models = Path(os.environ["MODELS"])
    if op == "download":
        report("下载模型")
        install(models, req["name"])
        return True
    path = req["path"]
    meta = probe(path)
    track = int(req.get("track", 0))
    if track < 0 or track >= max(1, len(meta["audio"])):
        raise ValueError("无此音轨")
    folder = Path(os.environ["CACHE"]) / (meta["fingerprint"] + "-" + str(track))
    folder.mkdir(parents=True, exist_ok=True)
    if op == "open":
        return analyze(path, meta, track, folder, report, req.get("proxy", False))
    if meta["fingerprint"] != req["fingerprint"]:
        raise ValueError("素材已更改，请重新导入")
    if op == "translate":
        from translation import translate

        return translate(
            req["lines"], req["targetLang"], report, req.get("background", "")
        )
    if op == "thumbs":
        return thumbs(path, meta, folder, int(req["a"]), int(req["b"]), req["count"])
    if op == "export":
        from render import export

        return export(req, meta, report)
    if not meta["audio"]:
        raise ValueError("没有音轨")
    report("提取音频")
    wav = audio_file(path, track, folder)
    if op == "silence":
        report("语音活动检测" if req["vad"] else "检测静音")
        regions = speech_regions(wav, models) if req["vad"] else []
        return pauses(wav, req["threshold"], req["minimum"], req["protect"], regions)
    if op == "asr":
        offset = 0
        if "a" in req:
            offset = int(req["a"])
            end = int(req["b"])
            wav = cached(
                folder / f"{offset}-{end}.wav",
                lambda p: ff(
                    [
                        "-ss",
                        offset / 1e6,
                        *source(folder / "speech.wav"),
                        "-t",
                        (end - offset) / 1e6,
                        p,
                    ]
                ),
            )
        return infer(
            wav,
            models,
            req["asr"],
            req["speakers"],
            report,
            req.get("corrected"),
            offset,
            req.get("language", "Chinese"),
            resume=True,
        )
    raise ValueError("不支持的操作")


if __name__ == "__main__":
    try:
        request = json.load(sys.stdin)
        result = run(request)
        print(json.dumps(dict(result=result), ensure_ascii=False), flush=True)
    except Exception as e:
        traceback.print_exc()
        print(json.dumps(dict(error=str(e))), flush=True)
        sys.exit(1)
