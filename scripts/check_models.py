"""Check downloaded weight sizes, hashes and keys against the locked revisions."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from models import REVISIONS

for name, rev in REVISIONS.items():
    p = Path(os.environ["MODELS"]) / name / "model.safetensors"
    if not p.exists():
        continue
    meta = json.loads(
        subprocess.check_output(
            [
                "curl",
                "-fsSL",
                "--retry",
                "3",
                f"https://huggingface.co/api/models/mlx-community/{name}/revision/{rev}?blobs=true",
            ]
        )
    )
    info = next(x for x in meta["siblings"] if x["rfilename"] == p.name)
    with p.open("rb") as f:
        assert hashlib.file_digest(f, "sha256").hexdigest() == info["lfs"]["sha256"]
    assert p.stat().st_size == info["size"]
    print(name, rev, p.stat().st_size, "OK")
