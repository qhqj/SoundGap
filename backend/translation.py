"""One private local inference process per subtitle translation job."""

import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import time

LANGUAGES = {
    "en": "英语",
    "zh": "简体中文",
    "zh-Hant": "繁体中文",
    "ja": "日语",
    "ko": "韩语",
    "fr": "法语",
    "es": "西班牙语",
    "de": "德语",
}
SOCKET = "./mt.sock"  # relative to the worker's unique task directory


class LocalConnection(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(SOCKET)


def request(path, data=None, timeout=60):
    conn = LocalConnection("localhost", timeout=timeout)
    try:
        conn.request(
            "GET" if data is None else "POST",
            path,
            None if data is None else json.dumps(data).encode(),
            {"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"本地翻译引擎响应异常 ({response.status})")
        return json.loads(response.read())
    finally:
        conn.close()


def translate_one(text, language, previous, following, background="", terms=()):

    # Keep the background outside the text to translate.
    context = f"前文：{previous}\n后文：{following}"
    if background:
        context = background + "\n" + context
    references = ""
    if terms:
        references = "参考下面的翻译：\n" + "".join(
            f"{src} 翻译成 {dest}\n" for src, dest in terms
        )
    prefix = (
        f"【背景信息】\n{context}\n请结合背景信息，"
        if background or previous or following
        else ""
    )
    prompt = (
        references
        + prefix
        + f"将以下文本翻译为{language}，注意只需要输出翻译后的结果，不要额外解释：\n\n{text}"
    )
    result = request(
        "/v1/chat/completions",
        {
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0,
            "repeat_penalty": 1.05,
            "max_tokens": 512,
        },
    )
    choice = result["choices"][0]
    value = choice["message"]["content"].strip()
    if choice["finish_reason"] != "stop" or not value:
        raise ValueError("译文为空或被截断，请先拆分过长字幕再试")
    return " ".join(value.splitlines())


def line_terms(line):
    terms = []
    for term in line.get("terms", []):
        src, dest = term["source"], term["target"]
        if any(
            not isinstance(t, str)
            or not t.strip()
            or len(t) > 80
            or "\n" in t
            or "\r" in t
            for t in (src, dest)
        ):
            raise ValueError("术语应为 1 到 80 个字符的单行文字")
        terms.append((src, dest))
    if sum(len(a) + len(b) + 10 for a, b in terms) > 650:
        raise ValueError("一条字幕命中术语过多，请先拆分字幕")
    return tuple(terms)


def translate(lines, target, report, background=""):
    if not isinstance(background, str) or len(background) > 500:
        raise ValueError("翻译背景最多 500 个字符")
    if target not in LANGUAGES or not isinstance(lines, list) or not lines:
        raise ValueError("请选择目标语言和待翻译字幕")
    texts = [line["text"] for line in lines]
    if any(not isinstance(t, str) or not t.strip() or len(t) > 800 for t in texts):
        raise ValueError("请检查空字幕或拆分超过 800 字的字幕")
    server = Path(os.environ["SG_MT_SERVER"])
    model = Path(os.environ["SG_MT_MODEL"])
    if not server.is_file() or not model.is_file():
        raise ValueError("请按 README 配置 llama-server 和 Hy-MT3 翻译模型")
    report("加载本地翻译模型")
    proc = subprocess.Popen(
        [
            server,
            "-m",
            model,
            "--host",
            SOCKET,
            "--offline",
            "--no-webui",
            "--no-warmup",
            "-np",
            "1",
            "-c",
            "4096",
            "--log-disable",
        ],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env={k: v for k, v in os.environ.items() if not k.startswith("LLAMA_ARG_")},
    )
    try:
        deadline = time.monotonic() + 60
        while True:
            if proc.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError("翻译模型启动失败，请检查 GGUF 和 llama-server 版本")
            try:
                if request("/health", timeout=2).get("status") == "ok":
                    break
            except (OSError, RuntimeError, http.client.HTTPException):
                pass
            time.sleep(0.1)
        cache = {}
        results = []
        for i, line in enumerate(lines, 1):
            report(f"翻译字幕 · {i}/{len(texts)}", (i - 1) / len(texts))
            key = (
                line["text"],
                LANGUAGES[target],
                line["previous"][-150:],
                line["following"][:150],
                background.strip(),
                line_terms(line),
            )
            if key not in cache:
                cache[key] = translate_one(*key)
            results.append(cache[key])
        return results
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        Path(SOCKET).unlink(missing_ok=True)
