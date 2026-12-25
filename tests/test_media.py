import subprocess as sp
import sys
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
import media
import recognize
import render


@pytest.fixture
def video(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    p = tmp_path / "source.mp4"
    media.ff(
        [
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=320x180:r=60:d=10",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=600:duration=10",
            "-vf",
            "select='if(lt(t,5),not(mod(n,3)),not(mod(n,2)))'",
            "-fps_mode",
            "vfr",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            p,
        ]
    )
    return p


def job(video, keep, ext="mp4", sub="none"):
    req = dict(
        path=str(video),
        target=str(video.parent / ("out." + ext)),
        track=0,
        ext=ext,
        sub=sub,
        hw=False,
        jobs=[dict(keep=keep, cues=[dict(a=0, b=2000000, text="声隙")])],
        mutes=[dict(a=2000000, b=3000000)],
    )
    return render.export(req, media.probe(video), lambda *a: None)[0]


def test_pts_index_and_reuse(video):
    m = media.probe(video)
    media.index_frames(video, m, video.parent)
    assert m["vfr"]
    pts = np.load("pts.npy")
    assert set(np.diff(pts)) == {33333, 33334, 50000}
    assert media.peaks(video, 0, video.parent) == media.peaks(video, 0, video.parent)
    assert media.thumbs(video, m, video.parent, 0, 10000000, 5)


@pytest.mark.parametrize("count", [1, 100, 1000])
def test_precise_vfr_exports(video, count):
    interval = 10000000 // count
    keep = [
        dict(a=i * interval, b=i * interval + interval * 4 // 5) for i in range(count)
    ]
    out = job(video, keep)
    info = media.probe(out)
    assert abs(info["duration"] - 8000000) < 55000
    assert abs(float(info["audio"][0]["duration"]) - 8) < 0.001
    sp.run(
        [media.FF, "-xerror", "-v", "error", "-i", out, "-f", "null", "-"], check=True
    )
    with pytest.raises(FileExistsError):
        job(video, keep)
    assert media.probe(video)["duration"] == 10000000


@pytest.mark.parametrize(
    "ext", ["wav", "flac", "mp3", "aac", "ass", "vtt", "srt", "txt"]
)
def test_audio_and_text(video, ext):
    p = job(video, [dict(a=1000000, b=6000000)], ext)
    if ext in render.TEXT:
        assert "声隙" in Path(p).read_text()
    else:
        data = sp.check_output(
            [media.FF, "-v", "error", "-i", p, "-f", "f32le", "-ar", "16000", "-"]
        )
        s = np.frombuffer(data, np.float32)
        assert abs(len(s) - 80000) < 1500
        assert np.max(abs(s[19000:29000])) < 0.001
        assert np.max(abs(s[:13000])) > 0.08


def test_vad_protects_voice(tmp_path):
    p = tmp_path / "in.wav"
    sf.write(p, np.zeros(16000 * 5), 16000)
    r = media.pauses(p, -40, 1500000, 80000, [(0, 2010000), (4360000, 4800000)])
    assert r == [dict(a=2090000, b=4280000, text="停顿")]


def test_punctuation():
    out = list(
        recognize.bind("你好，API。", [{"text": c} for c in ("你", "好", "API")])
    )
    assert [x[1] for x in out] == ["你", "好，", "API。"]


def test_long_chunks(tmp_path):
    p = tmp_path / "long.wav"
    sf.write(p, np.zeros(16000 * 3600, np.int16), 16000)
    with sf.SoundFile(p) as f:
        chunks = list(recognize.chunks(f))
        assert chunks[0][0] == 0 and chunks[-1][1] == len(f)
        assert max(b - a for _, _, a, b in chunks) < 28 * 16000
        assert all(a[1] == b[0] and a[3] > b[2] for a, b in zip(chunks, chunks[1:]))


def test_translation_context_and_nonempty_result(monkeypatch):
    import translation

    def request(path, data):
        prompt = data["messages"][0]["content"]
        assert "前文：昨天" in prompt and "后文：明天" in prompt
        assert prompt.endswith("今天")
        return {"choices": [{"finish_reason": "stop", "message": {"content": "Today"}}]}

    monkeypatch.setattr(translation, "request", request)
    assert translation.translate_one("今天", "英语", "昨天", "明天") == "Today"
    monkeypatch.setattr(
        translation,
        "request",
        lambda *_: {
            "choices": [{"finish_reason": "length", "message": {"content": "trunc"}}]
        },
    )
    with pytest.raises(ValueError, match="截断"):
        translation.translate_one("今天", "英语", "", "")
    with pytest.raises(ValueError, match="目标语言"):
        translation.translate([], "unknown", print)


@pytest.mark.parametrize("mode", ["srt", "ass", "vtt", "txt"])
def test_bilingual_lines(mode):
    data = [{"a": 100000, "b": 2000000, "text": "早上好\nGood morning"}]
    text = render.subtitle(data, mode, {})
    assert ("早上好" + (r"\N" if mode == "ass" else "\n") + "Good morning") in text


def test_soft_caption_language():
    assert render.subtitle_language({"view": "双语", "targetLang": "en"}) == "mul"
    assert render.subtitle_language({"view": "译文", "targetLang": "ja"}) == "jpn"
    assert render.subtitle_language({"view": "原文"}) == "und"


def test_background_and_glossary_prompt(monkeypatch):
    import translation

    def fake(path, data):
        prompt = data["messages"][0]["content"]
        assert "前文：before" in prompt and "后文：after" in prompt
        assert "机器人" in prompt and "arm 翻译成 机械臂" in prompt
        assert prompt.endswith("Move the arm.")
        return {
            "choices": [
                {"finish_reason": "stop", "message": {"content": "移动机械臂。"}}
            ]
        }

    monkeypatch.setattr(translation, "request", fake)
    terms = translation.line_terms({"terms": [{"source": "arm", "target": "机械臂"}]})
    assert (
        translation.translate_one(
            "Move the arm.", "简体中文", "before", "after", "机器人", terms
        )
        == "移动机械臂。"
    )
    assert translation.line_terms({}) == ()
    with pytest.raises(ValueError, match="单行"):
        translation.line_terms({"terms": [{"source": "a\nb", "target": "c"}]})
    with pytest.raises(ValueError, match="500"):
        translation.translate([{"text": "hello"}], "zh", print, "字" * 501)
