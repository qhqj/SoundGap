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

- 12 个 Node 测试、22 个 pytest 用例通过。覆盖区间合并、相邻、重叠、首尾删减、双向映射、规范化搜索、字幕重算、批量导出分组、VAD 保护、波形、真实 PTS、长音频分块、四种音频与四种字幕格式。VFR 实际编码并解码 1、100、1000 段，检查时长和重名保护。
- Electron 集成测试使用合成素材和真实模型，仅替代系统文件对话框与确认操作。覆盖搜索、定位后续播、批量处理、撤销重做、停顿检测、生成字幕、保存重开、悬停不移动播放头、离开或拖动后隐藏、软硬字幕导出、成片回放。纯音频另测实际取消、重试和静音。
- 本机安装包从访达打开，恢复暂存，定位“嗯”第 2 / 7 项。发现初版媒体协议可跳转范围为零，已改为显式支持字节区间。更新包再次由访达打开，从剪辑时间 4.720 秒处续播正常，暂停后回到该命中。校验临时签名及应用实际加载路径。
- 视频流验证使用 FFprobe 和 FFmpeg 的完整解码。样片实测有中文字幕画面，软字幕封装检出独立 SubRip 轨。未对所有播放器测试字幕切换，也未逐切点进行听感评审。

## 双语字幕复验

1. 配好 README 中的本地翻译组件，生成字幕，切换英语并翻译。检查 C1 悬停显示双语、播放头不移动，切换译文预览时只显示英语。
2. 手工改一条译文，修改另一条的原文，确认只补译一条。切到日语再切回英语，确认两组数据隔离。保存并重开项目。
3. 分别导出 SRT、双语硬字幕和双语软字幕。检查原文在上，英文在下，两行共用同一时间段。用 FFprobe 检查双语 MP4 的 mov_text 轨，语言标签应为 mul。分别试听剪辑点两侧。

## 翻译背景和英文断句

用具备剪辑许可的英文采访做本机复验，媒体和测试工程不入库。先固定同一模型、转写记录和字幕上限，再分别测试默认输出、主题背景与术语、添加短语后的增量翻译。检查以下行为。

- 术语 TSV 导入、导出和重新打开工程后内容一致。译法冲突不写入。
- 改一条术语只补译命中有变化的字幕。另改一条译文再更新背景，手改项应保留。撤销、切换目标语言并检查隔离。
- 比较短于 1 秒的条目数量、术语是否被拆开以及说话人边界。导出双语 SRT 和视频，检查解码、时间码、字幕有无重叠。术语命中只表示译词出现，仍需结合原声检查句意。
