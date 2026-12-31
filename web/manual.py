"""Build the manual from the runnable counter and Ocotillo's library docs."""

import re
from pathlib import Path

from mkdocs.structure.files import File

ROOT = Path(__file__).resolve().parents[1]
GROUPS = [
    ("Pages", "pages", "define-app define-page url-for serve static-paths"),
    (
        "Browser views",
        "components",
        "define-client client bind reactive action boundary",
    ),
    (
        "Services and forms",
        "forms",
        "define-service service-route invalid feedback redirect",
    ),
    ("CSS", "styling", "styles define-styles style-link style-class"),
    ("Routing", "http", "make-app route get post put patch delete static-route"),
    (
        "Requests",
        "http",
        "request-method request-path request-path-param request-query-param "
        "request-query-values request-header request-header-values request-body request-body-text",
    ),
    ("Responses", "http", "make-response text-response sxml-response"),
    (
        "Modules",
        "staging",
        "client-module compile-client-module client-route client-script service-module",
    ),
]


def reference(source):
    """Group public bindings by task, preserving Ocotillo's deep links."""
    sections = source.split("\n## ")[1:]
    public = next(s for s in sections if s.startswith("<code>(roadrunner)</code>"))
    sections.remove(public)
    header, *entries = public.split("\n### ")
    bindings = {
        entry.split("</code>")[0].removeprefix("<code>"): entry for entry in entries
    }
    anchor = header.splitlines()[0].split("{#")[1].rstrip("}")
    parts = [
        "# API reference",
        f'<a id="{anchor}"></a>',
        "Import `(roadrunner)` for the bindings below. See [Scheme libraries](libraries.md) "
        "for Markdown, collections and lower-level modules.",
        "~~~scheme\n(import (scheme base) (roadrunner))\n~~~",
    ]
    parts.append(
        " · ".join(
            f"[{title}](#{title.lower().replace(' ', '-')})" for title, _, _ in GROUPS
        )
    )
    for title, guide, names in GROUPS:
        parts.extend([f"## {title}", f"[Read the guide →]({guide}.md)"])
        if title == "Browser views":
            parts.append(
                "For `define-reactive`, `keyed` and lifecycle hooks, see "
                "[component forms](reactive.md#component-forms)."
            )
        for name in names.split():
            entry = bindings.pop(name).strip()
            if name == "client":
                entry = entry.replace(
                    "\n", "\n\n~~~scheme\n(client (input ...) body ...)\n~~~\n", 1
                )
            parts.append("### " + re.sub(r"~~~\s+~~~scheme\n", "", entry))
    if bindings:
        raise ValueError(
            f"Assign new Roadrunner bindings to a reference group: {list(bindings)}"
        )
    libraries = "# Scheme libraries\n\nFor applications, start with [the public API](api-reference.md)."
    for section in sorted(
        sections, key=lambda s: "roadrunner content)" not in s.splitlines()[0]
    ):
        libraries += "\n\n## " + section.strip()
    return "\n\n".join(parts), libraries


def on_files(files, *, config):
    """Serve the exported example at a relative URL under any manual root."""
    api = files.get_file_from_path("api-reference.md")
    api.content_string, libraries = reference(api.content_string)
    files.append(File.generated(config, "libraries.md", content=libraries))
    preview = ROOT / "build/preview"
    html = (preview / "index.html").read_text().replace('src="/_rr/', 'src="./_rr/')
    files.append(File.generated(config, "preview/index.html", content=html))
    for module in (preview / "_rr").glob("*.mjs"):
        files.append(
            File.generated(
                config, "preview/_rr/" + module.name, content=module.read_bytes()
            )
        )


def on_page_markdown(markdown, *, page, **kwargs):
    """Include the runnable Scheme examples in the guides."""
    if page.file.name in {"rpc", "deployment", "static-sites", "api-reference"}:
        markdown += '\n\n<script defer src="../assets/bookmarks.js"></script>'
    for name in ("overview", "quickstart"):
        marker = f"<!-- {name} -->"
        if marker in markdown:
            example = (ROOT / f"examples/{name}.scm").read_text()
            markdown = markdown.replace(marker, f"~~~scheme\n{example}~~~")
    return markdown
