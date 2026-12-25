# 复验

用 README 中的开发环境，先激活 .venv，并将 MODELS 设为模型父目录。完整复验需全部 5 个模型。测试在 .local 下创建合成素材，测试脚本可重写该目录的同名测试文件。

```bash
export MODELS="$PWD/models"
bash scripts/sample.sh
bash scripts/check_media.sh
python scripts/check_models.py
python scripts/probe.py Qwen3-ASR-0.6B-8bit
python scripts/probe.py Qwen3-ASR-1.7B-8bit
python scripts/probe.py Qwen3-ForcedAligner-0.6B-8bit
python scripts/probe.py diar_streaming_sortformer_4spk-v2.1-fp16
python scripts/fillers.py
python scripts/alignment_reference.py
for n in 1 10 30 60; do python scripts/benchmark.py "$n"; done
python scripts/long_video.py
npm run build
npm test
node tests/desktop.mjs
node tests/recovery.mjs
npm run package
```

## 本机结果

- 5 个 Node 测试、15 个 pytest 用例通过。覆盖区间合并、相邻、重叠、首尾删减、双向映射、规范化搜索、字幕重算、批量导出分组、VAD 保护、波形、真实 PTS、长音频分块、四种音频与四种字幕格式。VFR 实际编码并解码 1、100、1000 段，检查时长和重名保护。
- Electron 集成测试使用合成素材和真实模型，仅替代系统文件对话框与确认操作。覆盖搜索、定位后续播、批量处理、撤销重做、停顿检测、生成字幕、保存重开、悬停不移动播放头、离开或拖动后隐藏、软硬字幕导出、成片回放。纯音频另测实际取消、重试和静音。
- 本机安装包从访达打开，恢复暂存，定位“嗯”第 2 / 7 项。发现初版媒体协议可跳转范围为零，已改为显式支持字节区间。更新包再次由访达打开，从剪辑时间 4.720 秒处续播正常，暂停后回到该命中。校验临时签名及应用实际加载路径。
- 视频流验证使用 FFprobe 和 FFmpeg 的完整解码。样片实测有中文字幕画面，软字幕封装检出独立 SubRip 轨。未对所有播放器测试字幕切换，也未逐切点进行听感评审。
