"""Helpers for loading YAML/JSON documents from disk."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from .models import SpecError


def load_document(path: str) -> Any:
    """Load a YAML or JSON document from ``path``."""
    p = Path(path)
    if not p.exists():
        raise SpecError(f"File not found: {path}")
    text = p.read_text(encoding="utf-8")
    suffix = p.suffix.lower()
    try:
        if suffix == ".json":
            return json.loads(text)
        # YAML is a superset of JSON, so this also handles .yaml/.yml/.json.
        return yaml.safe_load(text)
    except (yaml.YAMLError, json.JSONDecodeError) as exc:
        raise SpecError(f"Failed to parse {path}: {exc}") from exc
