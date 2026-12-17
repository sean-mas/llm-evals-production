"""The docs corpus is clean, pinned and diffable. Runs on the committed corpus; no network."""

import json

from llm_evals import snapshots as s
from llm_evals.config import DOCS, snapshots


def test_clean_markdown_strips_docs_markup_and_keeps_content():
    raw = (
        "# Title\n\n> [!NOTE]\n> Keep this.\n\n[!INCLUDE [x](../includes/x.md)]\n"
        ':::image type="content" source="a.png" alt-text="x":::\n'
        "See [the module][tf] and [docs](https://x).\n\n[tf]: https://example.com\n"
        '::: zone target="chromeless"\nDuplicate.\n::: zone-end\n'
        '```hcl\nsource = "Azure/caf-enterprise-scale/azurerm"\n```\n'
    )
    out = s.clean_markdown(raw)
    assert "Keep this." in out and "> Note:" in out
    assert "INCLUDE" not in out and ":::" not in out and "Duplicate" not in out
    assert "See the module and docs." in out
    assert "https://example.com" not in out
    assert 'source = "Azure/caf-enterprise-scale/azurerm"' in out


def test_stub_pages_are_skipped():
    assert s.parse_page("docs/ready/x.md", "---\ntitle: X\n---\nShort hub page.\n") is None


def test_page_url_points_to_learn():
    page = s.parse_page("docs/ready/landing-zone/index.md", "---\ntitle: X\n---\n" + "word " * 50)
    assert page.url == "https://learn.microsoft.com/azure/cloud-adoption-framework/ready/landing-zone"


def test_committed_snapshots_match_their_manifests():
    for name, snap in snapshots()["snapshots"].items():
        manifest = json.loads((DOCS / name / "manifest.json").read_text())
        assert manifest["commit"] == snap["commit"]
        files = {p.relative_to(DOCS / name).as_posix() for p in (DOCS / name).rglob("*.md")}
        assert files == {p["path"] for p in manifest["pages"]}
        assert len(files) > 80


def test_the_real_drift_is_in_the_corpus():
    changes = s.diff(s.load_manifest("A"), s.load_manifest("B"))
    assert "ready/landing-zone/deploy-landing-zones-with-terraform.md" in changes["removed"]
    assert "ready/landing-zone/design-area/azure-billing-microsoft-entra-tenant.md" in changes["added"]
