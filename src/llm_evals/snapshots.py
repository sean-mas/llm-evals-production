"""Extract a dated snapshot of the Azure landing zone docs into a clean, committed corpus.

The source repo is large (images), so it is cloned without file contents and only the Markdown
pages under `docs/ready` are read at the pinned commit. Each page is cleaned of Docs-only markup
and written with a small header that records where it came from.
"""

import hashlib
import json
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from tempfile import mkdtemp

import yaml

from llm_evals.config import DOCS, RAW, snapshots

CLONE_DIR = RAW / "cloud-adoption-framework"
LEARN_BASE = "https://learn.microsoft.com/azure/cloud-adoption-framework/"
SKIP_PARTS = {"includes", "media", "_images", "images"}

FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
INCLUDE = re.compile(r"^\s*\[!INCLUDE.*\]\s*$", re.MULTILINE)
IMAGE_BLOCK = re.compile(r"^\s*(:::image.*|>\s*\[!VIDEO[^\]]*\])\s*$", re.MULTILINE)
CHROMELESS = re.compile(r'^:::\s*zone target="chromeless".*?^:::\s*zone-end\s*$', re.MULTILINE | re.DOTALL)
DOCS_FENCE = re.compile(r"^:::\s*(row|column|row-end|column-end|zone|zone-end)[^\n]*$", re.MULTILINE)
DIV = re.compile(r"^\s*>\s*\[!div[^\]]*\]\s*$", re.MULTILINE)
IMAGE = re.compile(r"\[?!\[[^\]]*\](\([^)]*\)|\[[^\]]*\])\]?(\[[^\]]*\])?")
LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
REF_LINK = re.compile(r"\[([^\]]+)\]\[[^\]]*\]")
REF_DEF = re.compile(r"^\s*\[[^\]]+\]:\s*\S+.*$", re.MULTILINE)
BREAK = re.compile(r"</?br\s*/?>", re.IGNORECASE)
COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
ALERT = re.compile(r"^(\s*)>\s*\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]\s*$", re.MULTILINE)
BLANK_RUNS = re.compile(r"\n{3,}")


@dataclass(frozen=True)
class Page:
    path: str  # relative to docs/, e.g. ready/landing-zone/index.md
    title: str
    description: str
    ms_date: str
    text: str

    @property
    def url(self) -> str:
        return LEARN_BASE + self.path.removesuffix(".md").removesuffix("/index")


def _git(*args: str, cwd: Path = CLONE_DIR) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def ensure_clone(repo: str) -> None:
    if (CLONE_DIR / ".git").exists():
        return
    CLONE_DIR.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["git", "clone", "-q", "--filter=blob:none", "--no-checkout", repo, str(CLONE_DIR)], check=True
    )


def clean_markdown(body: str) -> str:
    """Strip Docs-only markup; keep headings, lists, tables, code and link text."""
    body = COMMENT.sub("", body)
    body = INCLUDE.sub("", body)
    body = IMAGE_BLOCK.sub("", body)
    body = CHROMELESS.sub("", body)
    body = DOCS_FENCE.sub("", body)
    body = DIV.sub("", body)
    body = IMAGE.sub("", body)
    body = LINK.sub(r"\1", body)
    body = REF_LINK.sub(r"\1", body)
    body = REF_DEF.sub("", body)
    body = BREAK.sub(" ", body)
    body = ALERT.sub(lambda m: f"{m.group(1)}> {m.group(2).title()}:", body)
    return BLANK_RUNS.sub("\n\n", body).strip() + "\n"


def parse_page(path: str, raw: str) -> Page | None:
    match = FRONT_MATTER.match(raw)
    meta = yaml.safe_load(match.group(1)) if match else {}
    meta = meta if isinstance(meta, dict) else {}
    body = raw[match.end() :] if match else raw
    text = clean_markdown(body)
    if len(text.split()) < 40:  # hub and redirect stubs carry no answerable content
        return None
    return Page(
        path=path.removeprefix("docs/"),
        title=str(meta.get("title", "")).strip(),
        description=str(meta.get("description", "")).strip(),
        ms_date=str(meta.get("ms.date", "")).strip(),
        text=text,
    )


def list_pages(commit: str, roots: list[str]) -> list[str]:
    files = _git("ls-tree", "-r", "--name-only", commit, *roots).splitlines()
    return sorted(f for f in files if f.endswith(".md") and not SKIP_PARTS & set(Path(f).parts))


def extract(name: str) -> dict:
    """Write snapshot `name` (A or B) to data/docs/<name>/ and return its manifest."""
    config = snapshots()
    source, snap = config["source"], config["snapshots"][name]
    ensure_clone(source["repo"])
    out = DOCS / name
    if out.is_symlink() or any(
        path.is_symlink() or (path.is_file() and path.suffix != ".md" and path != out / "manifest.json")
        for path in out.rglob("*")
    ):
        raise ValueError(f"Snapshot {name} contains unmanaged files or links")
    extracted = {}
    pages = []
    for path in list_pages(snap["commit"], source["paths"]):
        page = parse_page(path, _git("show", f"{snap['commit']}:{path}"))
        if page is None:
            continue
        header = {
            "title": page.title,
            "url": page.url,
            "ms_date": page.ms_date,
            "snapshot": name,
            "commit": snap["commit"],
        }
        target = Path(page.path)
        extracted[target] = "---\n" + yaml.safe_dump(header, sort_keys=False) + "---\n\n" + page.text
        pages.append(
            {
                "path": page.path,
                "title": page.title,
                "words": len(page.text.split()),
                "sha256": hashlib.sha256(page.text.encode()).hexdigest(),
            }
        )
    if not extracted:
        raise ValueError(f"No eligible source pages found for snapshot {name}")
    manifest = {
        "snapshot": name,
        "commit": snap["commit"],
        "date": snap["date"],
        "source": source["repo"],
        "license": source["license"],
        "pages": pages,
    }
    extracted[Path("manifest.json")] = json.dumps(manifest, indent=2) + "\n"
    DOCS.mkdir(parents=True, exist_ok=True)
    stage = Path(mkdtemp(prefix=f".snapshot-{name}-", dir=DOCS))
    incoming = stage / "incoming"
    backup = stage / "previous"
    published = False
    try:
        for relative, text in extracted.items():
            target = incoming / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text)
        if out.exists():
            out.rename(backup)
        try:
            incoming.rename(out)
            published = True
        except OSError:
            if backup.exists() or backup.is_symlink():
                backup.rename(out)
            raise
    finally:
        # Leave the backup available for recovery if the final swap and rollback both failed.
        if published or not (backup.exists() or backup.is_symlink()):
            shutil.rmtree(stage)
    return manifest


def diff(a: dict, b: dict) -> dict:
    """Pages added, removed and changed between two manifests."""
    pa = {p["path"]: p["sha256"] for p in a["pages"]}
    pb = {p["path"]: p["sha256"] for p in b["pages"]}
    return {
        "removed": sorted(pa.keys() - pb.keys()),
        "added": sorted(pb.keys() - pa.keys()),
        "changed": sorted(p for p in pa.keys() & pb.keys() if pa[p] != pb[p]),
        "unchanged": sorted(p for p in pa.keys() & pb.keys() if pa[p] == pb[p]),
    }


def load_manifest(name: str) -> dict:
    return json.loads((DOCS / name / "manifest.json").read_text())
