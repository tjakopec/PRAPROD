"""Raščlamba HTML-a standardnom bibliotekom (bez vanjskih ovisnosti)."""
import re
from html.parser import HTMLParser

_PRESKOCI_TEKST = {"script", "style", "noscript", "svg", "template"}
_RESURSI = {  # oznaka -> atribut s URL-om resursa
    "img": "src", "script": "src", "link": "href", "source": "src",
    "video": "src", "audio": "src", "embed": "src", "track": "src",
    "input": "src",
}


class _Parser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.meta_description = ""
        self.lang = ""
        self.canonical = ""
        self.links = []       # (href, tekst)
        self.resources = []   # (url, oznaka)
        self.dom_count = 0
        self.inline_js_bytes = 0
        self.inline_css_bytes = 0
        self._tekst = []
        self._preskoci = 0
        self._u_title = False
        self._title_dijelovi = []
        self._trenutna_poveznica = None
        self._inline = None   # 'script' | 'style' | None

    def handle_starttag(self, tag, attrs):
        self.dom_count += 1
        a = dict(attrs)
        if tag == "html" and a.get("lang"):
            self.lang = a["lang"].strip()[:20]
        elif tag == "title":
            self._u_title = True
        elif tag == "meta":
            ime = (a.get("name") or a.get("property") or "").lower()
            if ime == "description" and a.get("content"):
                self.meta_description = a["content"].strip()
        elif tag == "link":
            rel = (a.get("rel") or "").lower()
            if "canonical" in rel and a.get("href"):
                self.canonical = a["href"]
            elif a.get("href") and ("stylesheet" in rel or "icon" in rel or
                                    "preload" in rel or "manifest" in rel):
                self.resources.append((a["href"], "link"))
        elif tag == "a" and a.get("href"):
            self._trenutna_poveznica = [a["href"], []]
        elif tag in _RESURSI and a.get(_RESURSI[tag]):
            self.resources.append((a[_RESURSI[tag]], tag))
        if tag in ("img", "source") and a.get("srcset"):
            prvi = a["srcset"].split(",")[0].strip().split(" ")[0]
            if prvi:
                self.resources.append((prvi, tag))
        if tag in _PRESKOCI_TEKST:
            self._preskoci += 1
            if tag in ("script", "style") and not a.get("src"):
                self._inline = tag

    def handle_endtag(self, tag):
        if tag == "title":
            self._u_title = False
            self.title = " ".join("".join(self._title_dijelovi).split())
        elif tag == "a" and self._trenutna_poveznica is not None:
            href, dijelovi = self._trenutna_poveznica
            self.links.append((href, " ".join("".join(dijelovi).split())[:500]))
            self._trenutna_poveznica = None
        if tag in _PRESKOCI_TEKST and self._preskoci > 0:
            self._preskoci -= 1
            if tag == self._inline:
                self._inline = None

    def handle_data(self, data):
        if self._u_title:
            self._title_dijelovi.append(data)
        if self._inline == "script":
            self.inline_js_bytes += len(data.encode("utf-8", "ignore"))
        elif self._inline == "style":
            self.inline_css_bytes += len(data.encode("utf-8", "ignore"))
        if self._preskoci == 0 and data.strip():
            self._tekst.append(data.strip())
            if self._trenutna_poveznica is not None:
                self._trenutna_poveznica[1].append(data)

    @property
    def text(self):
        return re.sub(r"\s+", " ", " ".join(self._tekst)).strip()


def parse_html(html: str) -> _Parser:
    parser = _Parser()
    try:
        parser.feed(html)
        parser.close()
    except Exception:
        pass  # djelomična raščlamba je bolja od nikakve
    if parser._trenutna_poveznica is not None:
        href, dijelovi = parser._trenutna_poveznica
        parser.links.append((href, " ".join("".join(dijelovi).split())[:500]))
    return parser


def clean_html_text(soup_or_html):
    """Zadržano radi sukladnosti: prima HTML tekst i vraća čisti tekst."""
    if isinstance(soup_or_html, str):
        return parse_html(soup_or_html).text
    return re.sub(r"\s+", " ", soup_or_html.get_text()).strip()
