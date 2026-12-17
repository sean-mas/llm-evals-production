"""Paths and settings. Secrets come from .env and are never printed."""

import json
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
DOCS = DATA / "docs"
RAW = DATA / "raw"
REPORTS = ROOT / "reports"
SNAPSHOTS_FILE = DATA / "snapshots.json"

load_dotenv(ROOT / ".env")

SECRET_NAMES = ("GEMINI_API_KEY", "GROQ_API_KEY", "CLOUDFLARE_API_TOKEN", "LANGFUSE_SECRET_KEY")


def snapshots() -> dict:
    return json.loads(SNAPSHOTS_FILE.read_text())


def secret_status() -> dict[str, bool]:
    """Which secrets are set, without revealing them."""
    return {name: bool(os.getenv(name)) for name in SECRET_NAMES}
