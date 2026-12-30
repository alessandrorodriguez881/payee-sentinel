"""The relative links of the README and of docs/: each file they name is in the repository, and each #anchor is a
heading of that file (as GitHub writes it) or an <a id>. The README is one page since 25 Dec, and what it
said besides moved to docs/DETAILS.md with its headings, so a link that still pointed at the README would break."""
import re
import unicodedata
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r"\]\(([^)\s]+)\)|<img[^>]*\bsrc=\"([^\"]+)\"|\bhref=\"([^\"]+)\"")


def _slug(heading: str) -> str:
    """GitHub's anchor for a heading: lower case, punctuation dropped, spaces as hyphens."""
    heading = re.sub(r"[`*_]", "", re.sub(r"<[^>]+>", "", heading)).strip().lower()
    kept = (ch for ch in heading if ch in "- " or unicodedata.category(ch)[0] in "LN")
    return "".join(kept).replace(" ", "-")


def _anchors(path: Path) -> set[str]:
    text = re.sub(r"(?ms)^```.*?^```", "", path.read_text(encoding="utf-8"))
    seen: dict[str, int] = {}
    found = set(re.findall(r'<a\s+(?:id|name)="([^"]+)"', text))
    for heading in re.findall(r"(?m)^#{1,6}\s+(.+)$", text):
        s = _slug(heading)
        found.add(s if s not in seen else f"{s}-{seen[s]}")
        seen[s] = seen.get(s, 0) + 1
    return found


def test_every_relative_link_of_the_readme_and_docs_leads_somewhere():
    pages = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]
    broken, checked = [], 0
    for page in pages:
        text = re.sub(r"(?ms)^```.*?^```", "", page.read_text(encoding="utf-8"))
        for m in LINK.finditer(text):
            target = next(g for g in m.groups() if g)
            if re.match(r"^[a-z]+:", target) or target.startswith("//"):
                continue                                  # web links are not checked here
            path, _, anchor = target.partition("#")
            dest = (page.parent / unquote(path)).resolve() if path else page
            checked += 1
            if not dest.exists():
                broken.append(f"{page.relative_to(ROOT)}: {target} (no such file)")
            elif anchor and dest.suffix == ".md" and unquote(anchor) not in _anchors(dest):
                broken.append(f"{page.relative_to(ROOT)}: {target} (no such heading)")
    assert checked >= 60 and not broken, broken


def test_the_readme_is_one_page():
    """At most 105 lines (it holds four tables since 30 Dec), the rest in docs/DETAILS.md."""
    assert len((ROOT / "README.md").read_text(encoding="utf-8").splitlines()) <= 105
