"""Rule-based checks (the cheapest rung of the eval ladder). Each has a unit test on hand-made answers."""

import re
import unicodedata

# Models write non-breaking hyphens (U+2011), en dashes and narrow spaces. Found in the M1 bake-off:
# without this, "application‑centric" did not match "application-centric".
DASHES = re.compile(r"[\u2010-\u2015\u2212\uFE63\uFF0D]")
SPACES = re.compile(r"[\u00A0\u2007\u202F\u2009]")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = DASHES.sub("-", text)
    text = SPACES.sub(" ", text)
    return text.replace("**", "")


def _term(term: str) -> re.Pattern:
    words = [re.escape(t.strip()) for t in term.split("|") if t.strip()]
    return re.compile(r"(?<![\w-])(" + "|".join(words) + r")(?![\w-])", re.IGNORECASE)


def fact_hits(text: str, facts: list[str]) -> list[bool]:
    """For each key fact ('a|b' = either), whether the text contains it as whole words."""
    text = normalize(text)
    return [bool(_term(normalize(f)).search(text)) for f in facts]


def fact_coverage(text: str, facts: list[str]) -> float | None:
    if not facts:
        return None
    hits = fact_hits(text, facts)
    return sum(hits) / len(hits)


def decision_correct(status: str, answerable: bool) -> bool:
    """Answered when it should answer; abstained when it should refuse. Rejected counts as wrong."""
    return status == "answered" if answerable else status == "abstained"
