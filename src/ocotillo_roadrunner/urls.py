"""Resolve public site paths independently of the host and output filesystem."""

import re
from html.parser import HTMLParser
from urllib.parse import unquote


def local_path(url):
    """Decode once and reject ambiguous or nonlocal output paths."""
    path = unquote(url, errors="strict")
    if (
        not path.startswith("/")
        or "//" in path
        or re.search(r"[\\?#\x00-\x1f]", path)
        or any(part in (".", "..") for part in path.split("/"))
    ):
        raise ValueError(f"unsafe export path: {url!r}")
    return path


# Leave CSS strings, comments, protocol-relative and data URLs untouched.
_CSS_LINK = re.compile(
    r"""\/\*.*?\*\/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|(?P<url>\burl\(\s*['"]?)(?P<path>/(?!/)[^)]*\))""",
    re.I | re.S,
)


# Match complete attributes so quoted text and script contents stay intact.
_ATTRIBUTE = re.compile(
    r"""(?P<name>[^\s=/>]+)\s*=\s*(?P<value>"[^"]*"|'[^']*'|[^\s>]+)"""
)
_URLS = {"href", "src", "poster", "action", "formaction", "cite", "xlink:href"}


class SiteURLs:
    """Apply the same deployment prefix to document and asset references."""

    def __init__(self, base_path="/"):
        if not re.fullmatch(r"/(?:[A-Za-z0-9_.~-]+/)*[A-Za-z0-9_.~-]*", base_path):
            raise ValueError("expected a root-relative --base-path")
        self.prefix = local_path(base_path).rstrip("/")

    def resolve(self, value, directories=()):
        """Keep external and relative addresses intact, including fragments."""
        if not value.startswith("/") or value.startswith("//"):
            return value
        path = re.split("[?#]", value, maxsplit=1)[0]
        slash = "/" if not path.endswith("/") and unquote(path) in directories else ""
        return self.prefix + path + slash + value[len(path) :]

    def css(self, source):
        """Prefix local url() references before hashing generated stylesheets."""
        if not self.prefix:
            return source
        return _CSS_LINK.sub(
            lambda m: m[0] if not m["url"] else m["url"] + self.resolve(m["path"]),
            source,
        )

    def html(self, data, directories):
        """Resolve links after all GET response media types are known."""
        source = data.decode("utf-8")
        chunks = []
        pos = 0
        for start, end, url in _Links(source, self, directories).edits:
            chunks.extend((source[pos:start], url))
            pos = end
        chunks.append(source[pos:])
        return "".join(chunks).encode()


class _Links(HTMLParser):
    """Edit only root-relative URLs in original start tags, preserving raw HTML."""

    def __init__(self, source, urls, directories):
        super().__init__(convert_charrefs=False)
        self.urls = urls
        self.directories = directories
        self.starts = [0, *(m.end() for m in re.finditer("\n", source))]
        self.edits = []
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        """Apply changes by source offsets, including for self-closing tags."""
        line, column = self.getpos()
        start = self.starts[line - 1] + column
        for match in _ATTRIBUTE.finditer(self.get_starttag_text()):
            name = match["name"].lower()
            raw = match["value"]
            quoted = int(raw.startswith(("'", '"')))
            value = raw[quoted : len(raw) - quoted]
            if name in _URLS:
                updated = self.urls.resolve(value, self.directories)
            elif name in ("srcset", "imagesrcset"):
                updated = re.sub(
                    r"(?<!\S)/[^\s,]*",
                    lambda m: self.urls.resolve(m[0], self.directories),
                    value,
                )
            else:
                continue
            if updated != value:
                self.edits.append(
                    (
                        start + match.start("value") + quoted,
                        start + match.end("value") - quoted,
                        updated,
                    )
                )
