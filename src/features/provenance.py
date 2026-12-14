"""Registro de procedencia de cada archivo crudo.

Cada archivo en data/raw/ tiene al lado un <archivo>.meta.json con la URL de origen,
la fecha de descarga, la licencia y el hash SHA-256. Los datos crudos nunca se modifican.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

USER_AGENT = "cervecera-portfolio/0.1 (proyecto academico)"


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_meta(path: Path, *, url: str, license: str, source: str, notes: str = "") -> Path:
    """Escribe el archivo de procedencia junto a `path` y lo devuelve."""
    meta = {
        "file": path.name,
        "source": source,
        "url": url,
        "license": license,
        "downloaded_at_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sha256": sha256_of(path),
        "bytes": path.stat().st_size,
        "notes": notes,
    }
    meta_path = path.with_name(path.name + ".meta.json")
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta_path


def read_meta(path: Path) -> dict:
    return json.loads(path.with_name(path.name + ".meta.json").read_text(encoding="utf-8"))
