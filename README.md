# 声隙 SoundGap

面向 Apple Silicon 的本地音视频文字剪辑器，当前版本为 0.1.0 预览版。导入一个文件，在转写里找到想处理的字词，试听后再决定删减、静音或提取。保留原片和原始识别记录。

## 第一次剪辑

1. 拖入素材或使用「导入媒体」。有多条音轨时先在设置里选好音轨，切换音轨会重置工作文本和剪辑。
2. 点「语音识别」。设置里可以切换 0.6B 和 1.7B，或另行开启说话人区分。识别结束后，点字词跳转，拖过文字选区。橙色虚线标记需要核对，可能多个字共用一个边界。
3. 用 ⌘F 搜索，回车前进，Shift + 回车后退。筛选菜单支持多关键词，每行一项。用「全选命中」批量选择。若需逐个排除，先排除再全选。黄色显示所有命中，蓝色显示操作范围。也可到「智能清理」逐条试听语气词和停顿。请重点复核“好啊”“这个方案”等可能影响语义的表达。
4. 在时间轴拖动选区边界，按 Option 暂停吸附。「微调」支持毫秒和相邻视频帧。I / O 定入出点。剪刀添加分割点，点「选片段」选择播放头所在段。删除会缩短剪辑，静音保留时长。可选中已删区再「恢复」或用 ⌘Z、⇧⌘Z。试听带上下文的源音频，剪辑预览会跳过删除区。
5. 点「生成字幕」，在字幕页修文、拆分、合并、调整时间。鼠标在 C1 紫色字幕块上停留约 0.2 秒可看整条内容、成片起止时间与时长。按 Shift 拖动 C1 字幕可平移。自动字幕跟随剪辑，手改字幕请再次检查。导出 MP4 时选「压制硬字幕」即可保留样式，软字幕可切换，SRT/VTT/TXT 不带 ASS 样式。
6. ⌘S 保存 .soundgap，⇧⌘S 另存，⌘O 打开。项目保存文本、源路径、时间戳、样式与最近的编辑历史。移动原片后可重新关联同一份文件。暂存只有一个槽位，新素材会替换它，重要项目请手动保存。

空格播放或暂停，左右键逐帧，J/K/L 为步进倒放、停、播放，+ / - 缩放。播放窗上方显示剪辑时钟，下方滑杆和底部多轨视图均使用源时间，便于找回删除区间。

## 离线翻译与双语字幕

在「字幕」页选择目标语言并点「翻译」。默认译成英语，完成后显示上方原文、下方译文。可切换到原文或译文预览，时间轴 C1 的悬停内容随之切换。双语访谈可在「样式与断句」中选「双语访谈」，勾选「合并短句」后重新生成。重新生成会替换已有字幕和译文，建议先完成断句再校对。

译文可直接修改，并按语言随项目保存。剪辑或改字改变了当前字幕原文时，该条旧译文会被隐藏。再点翻译只补缺失或已失效的条目，手工修订的其他译文会保留。导出面板可独立选择原文、译文或双语。选区只保留半句时，请先检查对应译文。软字幕把双语放在同一个可切换的轨道里。

本地翻译是可选组件。将支持 Unix 套接字及离线模式的 [llama-server](https://github.com/ggml-org/llama.cpp) 安装到项目的 `.venv/bin/llama-server`，在设置中选择 [Hy-MT3 1.8B GGUF](https://huggingface.co/tencent/Hy-MT3-1.8B-GGUF) 文件。默认位置为 `.local/translation/Hy-MT3-1.8B-Q4_K_M.gguf`。服务仅在翻译任务期间运行，通过任务目录内的套接字通信。不随源码分发推理引擎或权重。

## 从源码运行

需要 arm64 macOS、Xcode Command Line Tools、独立 Node.js（实测 26）、uv、Python 3.12、FFprobe（Homebrew 默认路径）。测试素材脚本还需要 FFmpeg、系统 Tingting 和 Eddy 中文语音。以下命令在项目根目录执行。

```bash
mkdir -p .local/tmp
export TMPDIR="$PWD/.local/tmp" UV_CACHE_DIR="$PWD/.local/uv"
export HF_HOME="$PWD/.local/hf" npm_config_cache="$PWD/.local/npm"
export electron_config_cache="$PWD/.local/electron"
uv venv --python 3.12
source .venv/bin/activate
uv pip install -r requirements.txt
npm ci
node node_modules/electron/install.js
python backend/models.py "$PWD/models"
npm start
```

默认下载小模型、对齐器和 Silero。使用 --all 可同时获取 1.7B 和说话人模型，全部权重约 5 GB。已有兼容模型可跳过下载，在设置中指定模型父目录。文件夹名和版本见 [模型清单](backend/models.py)。只在主动下载时需要网络。应用默认使用 MLX Metal，每个重任务独立进程，完成后释放。模型、缓存和临时目录可分别选择。

运行 `npm run package` 生成本机用的临时签名应用，命令最后打印路径。可把该 .app 移到应用目录。应用保存构建时的工作目录地址，依赖该目录的 .venv 和本机 FFprobe。移动项目后需重新打包。没有开发者公证，未提供通用二进制分发包。

## 文档

[结构与时间映射](docs/architecture.md) · [模型选择](docs/model-evaluation.md) · [实测](docs/benchmark.md) · [复验步骤](docs/testing.md) · [已知限制](docs/known-issues.md)

## 许可

项目自有代码采用 [MITNC-1.0（MIT + NO CLAUDE）](LICENSE)，Copyright (c) 2026 qhqj。使用[指定的 1.0 原文](https://github.com/the-shop/mitnc/blob/main/versions/MITNC-1.0/LICENSE)，不自动升级。第三方依赖、模型和素材各自遵循其原有许可证。
