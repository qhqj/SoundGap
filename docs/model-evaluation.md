# 模型实验

测试素材由 scripts/sample.sh 用 macOS 本地语音合成，第一段 22.134 秒，第二段从 24.134 秒开始。没有使用私人录音。运行 scripts/probe.py 时设置 MODELS 为模型根目录，参数为目录名。先跑小模型，再跑对齐，后者使用前者的原始输出。

## 候选和来源

固定快照见 backend/models.py。权重与第三方代码不适用项目许可证。

- [Qwen3-ASR 0.6B](https://huggingface.co/mlx-community/Qwen3-ASR-0.6B-8bit)、[1.7B](https://huggingface.co/mlx-community/Qwen3-ASR-1.7B-8bit) 和 [ForcedAligner 0.6B](https://huggingface.co/mlx-community/Qwen3-ForcedAligner-0.6B-8bit) 均用 8-bit MLX 版，Apache-2.0。[上游说明](https://github.com/QwenLM/Qwen3-ASR) 给出按字或词的对齐能力。这里将每次处理限制到约 28 秒以内，避免把模型的长上下文上限当成剪辑定位精度。Whisper Turbo、Paraformer 作为后续不同口音和噪声条件的对照，未实测。
- [Silero VAD v6](https://huggingface.co/mlx-community/silero-vad-v6) 为 MIT，限定在 16 kHz 上运行，MLX 对缺少 8 kHz 权重的提示不影响这一分支。用于保护静音候选中的人声。能量法开销小，环境音下不可靠。[FunASR](https://github.com/modelscope/FunASR) 的 FSMN-VAD 和 CAM++ 可作后续对照，后者还需要分段和聚类。
- [Sortformer MLX](https://huggingface.co/mlx-community/diar_streaming_sortformer_4spk-v2.1-fp16) 的转换页未另列授权，使用前参阅 [NVIDIA 原模型及其 NVIDIA Open Model License](https://huggingface.co/nvidia/diar_streaming_sortformer_4spk-v2.1)。最多四个输出槽。测试时按首次出现重排编号。可选的 [pyannote Community-1](https://huggingface.co/pyannote/speaker-diarization-community-1) 需要用户同意访问条款和提供令牌，本项目没有请求访问。

## 观察

0.6B 在首段保留了“嗯嗯”“我我我”“这个这个”和半句话重述，将“额”写成“呃”，并把“啊啊”缩成了一个字。日期、金额、Python 正确，API 写成 A P I。强制对齐无法补回遗漏，任何未对齐片段都不能自动视为可删。

Sortformer 在两段中分别输出槽 0 和 3，首段最早命中 3.48 秒，第二段最早命中 24.84 秒。Silero 在开头已于 0.514 秒处标出语音。未分配说话人允许保留为空。没有据此计算真实会议 DER。
