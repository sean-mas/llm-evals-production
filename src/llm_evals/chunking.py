"""Split docs pages into chunks by heading, keeping where each chunk came from."""

import re
from dataclasses import asdict, dataclass

import yaml

from llm_evals.config import DOCS

HEADING = re.compile(r"^(#{1,3})\s+(.+?)\s*#*\s*$")
HEADER = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)


@dataclass(frozen=True)
class Chunk:
    id: str
    text: str
    title: str
    section: str
    url: str
    path: str
    snapshot: str

    def to_dict(self) -> dict:
        return asdict(self)


def load_pages(snapshot: str) -> list[tuple[dict, str]]:
    """(header, body) for every page of a snapshot, in a stable order."""
    pages = []
    for file in sorted((DOCS / snapshot).rglob("*.md")):
        raw = file.read_text()
        match = HEADER.match(raw)
        header = yaml.safe_load(match.group(1)) if match else {}
        header["path"] = file.relative_to(DOCS / snapshot).as_posix()
        pages.append((header, raw[match.end() :] if match else raw))
    return pages


def _sections(body: str) -> list[tuple[str, list[str]]]:
    """Split a page body into (heading path, lines), tracking H1 > H2 > H3."""
    trail: list[str] = []
    sections: list[tuple[str, list[str]]] = [("", [])]
    in_code = False
    for line in body.splitlines():
        if line.lstrip().startswith("```"):
            in_code = not in_code
        match = None if in_code else HEADING.match(line)
        if match:
            level = len(match.group(1))
            trail = trail[: level - 1] + [match.group(2)]
            sections.append((" > ".join(trail), []))
        else:
            sections[-1][1].append(line)
    return [(h, lines) for h, lines in sections if "\n".join(lines).strip()]


def _windows(text: str, max_words: int) -> list[str]:
    """Split long text on paragraph breaks into pieces of at most about max_words."""
    pieces, current = [], []
    for para in re.split(r"\n\s*\n", text):
        words = len(para.split())
        if current and sum(len(p.split()) for p in current) + words > max_words:
            pieces.append("\n\n".join(current))
            current = []
        current.append(para)
    if current:
        pieces.append("\n\n".join(current))
    return pieces


def chunk_page(header: dict, body: str, snapshot: str, max_words: int, min_words: int) -> list[Chunk]:
    chunks: list[Chunk] = []
    pending = ""
    for heading, lines in _sections(body):
        text = (pending + "\n\n" + "\n".join(lines)).strip() if pending else "\n".join(lines).strip()
        if len(text.split()) < min_words:
            pending = text  # too short alone: carry into the next section
            continue
        pending = ""
        for piece in _windows(text, max_words):
            chunks.append(
                Chunk(
                    id=f"{snapshot}:{header['path']}#{len(chunks)}",
                    text=piece,
                    title=header.get("title", ""),
                    section=heading,
                    url=header.get("url", ""),
                    path=header["path"],
                    snapshot=snapshot,
                )
            )
    if pending and chunks:
        last = chunks[-1]
        chunks[-1] = Chunk(**{**last.to_dict(), "text": last.text + "\n\n" + pending})
    return chunks


def chunk_snapshot(snapshot: str, max_words: int = 300, min_words: int = 25) -> list[Chunk]:
    return [
        chunk
        for header, body in load_pages(snapshot)
        for chunk in chunk_page(header, body, snapshot, max_words, min_words)
    ]
