"""Read local posts and turn CommonMark into plain, portable element trees."""

import re
from datetime import date
from pathlib import Path

import yaml
from markdown_it import MarkdownIt
from pygments.lexers import get_lexer_by_name
from pygments.token import STANDARD_TYPES
from pygments.util import ClassNotFound

_parser = MarkdownIt("commonmark", {"html": False})


def _element(tag, attrs, *children):
    """Represent names as strings until the Scheme boundary."""
    node = [tag]
    if attrs:
        node.append(["@", *([name, str(value)] for name, value in attrs.items())])
    node.extend(children)
    return node


def _code(source, info):
    """Highlight fenced code with Pygments while preserving the original text."""
    lang = info.strip().split(maxsplit=1)[0] if info.strip() else ""
    if not re.fullmatch(r"[a-zA-Z0-9_+#.-]+", lang):
        return ["pre", ["code", source]]
    node = _element("code", {"class": f"language-{lang}"})
    try:
        lexer = get_lexer_by_name(lang, stripnl=False, ensurenl=False)
    except ClassNotFound:
        node.append(source)
    else:
        for _, kind, text in lexer.get_tokens_unprocessed(source):
            while kind not in STANDARD_TYPES:
                kind = kind.parent
            kind_class = STANDARD_TYPES[kind]
            if kind_class:
                node.append(_element("span", {"class": kind_class}, text))
            else:
                node.append(text)
    return ["pre", node]


def _nodes(tokens):
    """Translate parser tokens without evaluating markup or emitting raw HTML."""
    stack = [[]]
    for token in tokens:
        if token.hidden:
            continue
        parent = stack[-1]
        if token.nesting == 1:
            child = _element(token.tag, token.attrs)
            parent.append(child)
            stack.append(child)
        elif token.nesting == -1:
            stack.pop()
        elif token.type == "inline":
            parent.extend(_nodes(token.children))
        elif token.type == "text":
            if token.content:
                parent.append(token.content)
        elif token.type == "softbreak":
            parent.append("\n")
        elif token.type in ("hardbreak", "hr"):
            parent.append([token.tag])
        elif token.type == "image":
            parent.append(_element("img", {**token.attrs, "alt": token.content}))
        elif token.type == "code_inline":
            parent.append(["code", token.content])
        elif token.type in ("fence", "code_block"):
            parent.append(_code(token.content, token.info))
        else:
            raise ValueError(f"unexpected Markdown token: {token.type}")
    return stack[0]


def markdown(source):
    """Parse a Markdown string from any source, including CMS fields."""
    return _nodes(_parser.parse(str(source)))


def _read(path):
    """Read optional YAML front matter followed by a Markdown body."""
    source = path.read_text(encoding="utf-8-sig")
    meta = {}
    if source.startswith("---\n"):
        end = re.search(r"(?m)^---[ \t]*$", source[4:])
        if not end:
            raise ValueError("missing closing ---")
        meta = yaml.safe_load(source[4 : 4 + end.start()])
        source = source[4 + end.end() :].lstrip("\n")
        if not isinstance(meta, dict):
            raise ValueError("expected a YAML mapping")
    if not isinstance(meta.get("draft", False), bool):
        raise ValueError("draft must be true or false")
    if meta.get("draft"):
        return None
    slug = meta.get("slug", path.stem)
    if not isinstance(slug, str) or not re.fullmatch(r"[\w-]+", slug):
        raise ValueError("expected a single slug with letters, numbers, _ or -")
    title = meta.get("title", path.stem.replace("-", " "))
    if not isinstance(title, str) or not title.strip():
        raise ValueError("expected a nonempty title")
    published = meta.get("date")
    if published is not None:
        published = date.fromisoformat(str(published)).isoformat()
    tags = meta.get("tags", [])
    if not isinstance(tags, list) or not all(isinstance(tag, str) for tag in tags):
        raise ValueError("tags must be a list of strings")
    return slug, title, published or False, tags, markdown(source)


def collection(directory):
    """Read published posts newest first with stable slug ordering for ties."""
    root = Path(str(directory))
    if not root.is_dir():
        raise ValueError(f"missing content directory: {root}")
    posts = {}
    for path in sorted(root.iterdir()):
        if path.name.startswith(".") or path.suffix.lower() not in {".md", ".markdown"}:
            continue
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"expected a regular post file: {path}")
        try:
            post = _read(path)
            if post is None:
                continue
            if post[0] in posts:
                raise ValueError(f"duplicate slug: {post[0]}")
            posts[post[0]] = post
        except (ValueError, yaml.YAMLError) as exc:
            raise ValueError(f"{path}: {exc}") from exc
    return sorted(
        (posts[key] for key in sorted(posts)), key=lambda p: p[2] or "", reverse=True
    )
