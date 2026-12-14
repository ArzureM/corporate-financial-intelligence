"""Local Markdown references must work in the packaged checkout."""
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]


def test_local_document_links():
    docs = [*ROOT.glob("*.md"), *ROOT.glob("docs/**/*.md"), *ROOT.glob("research/*.md")]
    for document in docs:
        for raw in re.findall(r"\]\(([^ )\n]+)", document.read_text(encoding="utf8")):
            url = urlsplit(raw)
            if url.scheme or url.netloc:
                continue
            target = (document.parent / unquote(url.path)).resolve() if url.path else document
            context = f"{document.relative_to(ROOT)} -> {raw}"
            assert target.is_relative_to(ROOT) and target.exists(), context
            if url.fragment and target.suffix == ".md":
                headings = re.findall(r"^#+ (.+)$", target.read_text(encoding="utf8"), re.M)
                anchors = {re.sub(r"[^\w -]", "", line.lower()).replace(" ", "-") for line in headings}
                assert unquote(url.fragment) in anchors, context
