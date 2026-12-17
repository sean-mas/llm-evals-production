"""The system's configuration: one base file plus small, named overrides.

Weeks of the scenario, injected faults and release candidates are all overrides, so every change
to the system is a readable diff, e.g. {"reranker": {"enabled": False}}.
"""

import copy
import hashlib
import json
from pathlib import Path

import yaml

from llm_evals.config import ROOT

BASE_FILE = ROOT / "config" / "system.yaml"


def deep_merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def load(override: dict | None = None, path: Path = BASE_FILE) -> dict:
    base = yaml.safe_load(path.read_text())
    return deep_merge(base, override or {})


def fingerprint(config: dict) -> str:
    """Short stable hash of a config, stored with every run and trace."""
    return hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()[:12]
