"""Shared line-ending-normalized SHA-256 and output-manifest helpers for SkillLens."""

import hashlib
import json
from pathlib import Path

EXPECTED_SOURCE_SHA256 = {
    "job-descriptions-tagged.csv": "9ca7b9560cd12d372a61197807cf2f553dfdd10b691a426bc9429dea6c9e4753",
    "skill-list.csv": "e4d7c48930ca2c361ebf7adf0220b16f50dcf2d41914ac56eda18e7c578c0767",
}


def normalized_bytes(path: Path) -> bytes:
    """Read raw file bytes and normalize CRLF (`\\r\\n`) line endings to LF (`\\n`)."""
    return path.read_bytes().replace(b"\r\n", b"\n")


def sha256_normalized(path: Path) -> str:
    """Compute SHA-256 hex digest after normalizing `\\r\\n` line endings to `\\n`."""
    return hashlib.sha256(normalized_bytes(path)).hexdigest()


def update_output_manifest(manifest_path: Path, repo_root: Path, output_paths: list[Path]) -> dict[str, str]:
    """Update `results/manifest.json` with line-ending-normalized SHA-256 digests of generated outputs."""
    existing: dict = {}
    if manifest_path.is_file():
        existing = json.loads(manifest_path.read_text(encoding="utf-8"))

    outputs_map: dict[str, str] = dict(existing.get("generated_outputs_sha256", {}))
    for path in output_paths:
        if path.is_file():
            rel = path.relative_to(repo_root).as_posix()
            outputs_map[rel] = sha256_normalized(path)

    payload = {
        "hash_basis": "sha256_lf_normalized (\\r\\n -> \\n)",
        "generated_outputs_sha256": dict(sorted(outputs_map.items())),
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return payload["generated_outputs_sha256"]


def verify_outputs_against_manifest(
    manifest_path: Path, repo_root: Path, required_rel_paths: list[str]
) -> dict[str, str]:
    """Verify that generated upstream output files match the digests recorded in `results/manifest.json`."""
    if not manifest_path.is_file():
        rel_manifest = manifest_path.relative_to(repo_root).as_posix()
        raise FileNotFoundError(
            f"Missing {rel_manifest}. Run src/evaluate_model.py first to generate baseline outputs and manifest."
        )
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    recorded = payload.get("generated_outputs_sha256", {})
    verified: dict[str, str] = {}
    for rel in required_rel_paths:
        target = repo_root / rel
        if not target.is_file():
            raise FileNotFoundError(f"Missing required baseline output file: {rel}")
        expected = recorded.get(rel)
        if not expected:
            raise RuntimeError(f"Manifest {manifest_path.name} has no recorded hash for {rel}")
        observed = sha256_normalized(target)
        if observed != expected:
            raise RuntimeError(f"Manifest hash mismatch on {rel}: expected {expected}, got {observed}")
        verified[rel] = observed
    return verified
