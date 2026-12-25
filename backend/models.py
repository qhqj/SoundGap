"""Pinned MLX checkpoints. Network access is limited to explicit installation."""

from pathlib import Path

SMALL = "Qwen3-ASR-0.6B-8bit"
LARGE = "Qwen3-ASR-1.7B-8bit"
ALIGN = "Qwen3-ForcedAligner-0.6B-8bit"
SPEAKER = "diar_streaming_sortformer_4spk-v2.1-fp16"
VAD = "silero-vad-v6"
REVISIONS = {
    SMALL: "89e96d92ba34aca20b3e29fb10cc284097d1219f",
    LARGE: "a8379a2e2f9e313c9292cdf1af4055ab56d50d55",
    ALIGN: "0e1a68e91d815300c7c9754b2a7639378b23db15",
    SPEAKER: "e23e6404bd9859e93edbf94a740eb1c7fc58f12e",
    VAD: "2ebf4a5e10726a2e78ddd4d70eedfb6f1c33eb06",
}


def install(root, name):
    from huggingface_hub import snapshot_download

    snapshot_download(
        "mlx-community/" + name,
        revision=REVISIONS[name],
        local_dir=Path(root) / name,
        token=False,
        allow_patterns=["*.json", "*.txt", "*.safetensors", "README.md", "LICENSE*"],
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args()
    for name in REVISIONS if args.all else [SMALL, ALIGN, VAD]:
        install(args.root, name)
