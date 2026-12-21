"""Génère llms-full.txt à la racine du dépôt.
Lancer : python3 tools/build-llms-full.py après toute modification de llms.txt ou d'une des pages."""

import re
from html.parser import HTMLParser
from pathlib import Path

BASE_URL = "https://agent.senhub.io/"
PAGES = [
    "index.html",
    "news.html",
    "articles.html",
    "articles/how-to-name-a-metric.html",
]

SKIP_TAGS = {"script", "style", "noscript", "svg", "template",
             "nav", "footer", "button", "select"}
BLOCK_TAGS = {"p", "li", "pre", "blockquote", "tr", "div",
              "section", "article", "br", "header"}
HEADING_MARKS = {"h1": "##", "h2": "###", "h3": "####",
                 "h4": "####", "h5": "####", "h6": "####"}
VOID_TAGS = {"img", "meta", "link", "input", "br", "hr", "source",
             "wbr", "area", "base", "col", "embed", "param", "track"}
FENCE = "```"


def is_hidden(attrs):
    attrs = dict(attrs)
    if "hidden" in attrs:
        return True
    return attrs.get("aria-hidden") == "true"


def public_url(path):
    if path == "index.html":
        return BASE_URL
    return BASE_URL + path


class TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.in_title = False
        self.depth = 0
        self.main_depth = None
        self.body_depth = None
        self.skip_until = None
        self.pre_depth = 0
        self.chunks = []
        self.main_text = None

    def handle_starttag(self, tag, attrs):
        if tag in VOID_TAGS:
            if self.skip_until is not None or not self.in_scope():
                return
            if tag == "br" and self.pre_depth == 0:
                self.chunks.append("\n")
            elif tag == "img" and self.pre_depth == 0:
                if "logo-dark" in (dict(attrs).get("class") or "").split():
                    return
                alt = dict(attrs).get("alt") or ""
                alt = re.sub(r"\s+", " ", alt).strip()
                if alt:
                    self.chunks.append(" " + alt + " ")
            return
        self.depth += 1
        if tag == "title":
            self.in_title = True
        if self.skip_until is not None:
            return
        if tag in SKIP_TAGS or is_hidden(attrs):
            self.skip_until = self.depth
            return
        if tag == "main" and self.main_depth is None:
            self.main_depth = self.depth
        elif tag == "body" and self.body_depth is None:
            self.body_depth = self.depth
        if not self.in_scope():
            return
        if tag == "pre":
            self.pre_depth += 1
            self.chunks.append("\n" + FENCE + "\n")
        elif self.pre_depth > 0:
            pass
        elif tag == "li":
            self.chunks.append("\n- ")
        elif tag in HEADING_MARKS:
            self.chunks.append("\n\n" + HEADING_MARKS[tag] + " ")
        elif tag in BLOCK_TAGS:
            self.chunks.append("\n")

    def handle_startendtag(self, tag, attrs):
        if tag in VOID_TAGS:
            self.handle_starttag(tag, attrs)
        else:
            self.handle_starttag(tag, attrs)
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in VOID_TAGS:
            return
        if tag == "title":
            self.in_title = False
        if self.skip_until is not None:
            if self.depth == self.skip_until:
                self.skip_until = None
            self.depth -= 1
            return
        self.depth -= 1
        if not self.in_scope() and tag != "main" and tag != "body":
            return
        if tag == "pre" and self.pre_depth > 0:
            self.pre_depth -= 1
            self.chunks.append("\n" + FENCE + "\n")
        elif self.pre_depth == 0 and tag in BLOCK_TAGS:
            self.chunks.append("\n")
        if tag == "main" and self.main_depth == self.depth + 1:
            self.main_text = "".join(self.chunks)
            self.chunks = []
        elif tag == "body" and self.body_depth == self.depth + 1:
            if self.main_text is None:
                self.main_text = "".join(self.chunks)
            self.chunks = []

    def in_scope(self):
        if self.main_depth is not None:
            return self.depth > self.main_depth
        if self.body_depth is not None:
            return self.depth > self.body_depth
        return False

    def handle_data(self, data):
        if self.in_title:
            self.title += data
            return
        if self.skip_until is not None or not self.in_scope():
            return
        self.chunks.append(data)


def normalize(text):
    out = []
    blank = False
    in_code = False
    for line in text.split("\n"):
        if line.strip() == FENCE:
            if in_code:
                out.append(FENCE)
                in_code = False
            else:
                if blank and out:
                    out.append("")
                blank = False
                out.append(FENCE)
                in_code = True
            continue
        if in_code:
            out.append(line.rstrip())
            continue
        line = re.sub(r" +", " ", line).strip()
        if not line or line == "-":
            blank = True
            continue
        if blank and out:
            out.append("")
        blank = False
        out.append(line)
    return "\n".join(out).strip("\n")


def render_page(root, page):
    path = root / page
    extractor = TextExtractor()
    extractor.feed(Path(path).read_text(encoding="utf-8"))
    extractor.close()
    body = extractor.main_text or ""
    if not body.strip():
        raise SystemExit("no text extracted from {}".format(page))
    title = re.sub(r"\s+", " ", extractor.title).strip()
    header = "\n# {}\nSource: {}".format(title, public_url(page))
    return header + "\n\n" + normalize(body)


def main():
    root = Path(__file__).resolve().parent.parent
    parts = [(root / "llms.txt").read_text(encoding="utf-8").rstrip("\n")]
    for page in PAGES:
        parts.append(render_page(root, page))
    content = "\n\n".join(parts) + "\n"
    out_path = root / "llms-full.txt"
    out_path.write_text(content, encoding="utf-8")
    print(len(content))


if __name__ == "__main__":
    main()