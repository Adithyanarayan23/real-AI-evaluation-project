"""Shared line-ending-normalized SHA-256 integrity helpers for SkillLens.

GitHub archive downloads and cross-platform Git checkouts may convert CRLF
(`\\r\\n`) to LF (`\\n`). Normalizing `\\r\\n` -> `\\n` before hashing keeps
dataset integrity verification strict on content while remaining identical
across CRLF and LF checkouts.
"""

import hashlib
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
