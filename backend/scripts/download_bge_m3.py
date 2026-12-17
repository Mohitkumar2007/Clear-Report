"""Fetch the pinned public BGE-M3 snapshot for local-only inference."""

import argparse
import hashlib
import json
from pathlib import Path

from huggingface_hub import snapshot_download

MODEL_ID = "BAAI/bge-m3"
REVISION = "5617a9f61b028005a4858fdac845db406aefb181"
ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DESTINATION = ROOT / ".models" / f"bge-m3-{REVISION}"
ALLOW_PATTERNS = [
    "config.json", "config_sentence_transformers.json", "modules.json",
    "sentence_bert_config.json", "1_Pooling/**", "pytorch_model.bin",
    "model.safetensors", "tokenizer.json", "tokenizer_config.json",
    "special_tokens_map.json", "sentencepiece.bpe.model", "vocab.txt",
    "added_tokens.json",
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", type=Path, default=DEFAULT_DESTINATION)
    args = parser.parse_args()
    destination = args.destination.expanduser().resolve()
    destination.mkdir(parents=True, exist_ok=True)
    snapshot_download(
        repo_id=MODEL_ID, revision=REVISION, local_dir=destination,
        allow_patterns=ALLOW_PATTERNS,
    )
    required = ["modules.json", "config.json", "pytorch_model.bin"]
    missing = [name for name in required if not (destination / name).is_file()]
    if missing:
        raise SystemExit(f"Pinned BGE-M3 snapshot is missing required files: {missing}")
    hashes = {}
    for path in sorted(destination.rglob("*")):
        if path.is_file() and ".cache" not in path.parts and path.name != "manifest.json":
            digest = hashlib.sha256()
            with path.open("rb") as handle:
                for block in iter(lambda: handle.read(1024 * 1024), b""):
                    digest.update(block)
            hashes[path.relative_to(destination).as_posix()] = digest.hexdigest()
    manifest = {"model_id": MODEL_ID, "revision": REVISION, "files_sha256": hashes}
    (destination / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8",
    )
    print(f"Downloaded {MODEL_ID}@{REVISION} to {destination}")
    print(f"Verified {len(hashes)} local files; set BGE_M3_MODEL_PATH to this path if needed.")


if __name__ == "__main__":
    main()
