"""Loopback-only development diagnostics, error recovery and live reload."""

import hashlib
import json
import os
import sys
import traceback
from pathlib import Path

import uvicorn
from ocotillo.lang.read import LocatedSourceReader
from starlette.applications import Starlette
from starlette.responses import HTMLResponse, JSONResponse, Response
from starlette.routing import Route


def _walk(nodes):
    """Visit written expressions, retaining the original character offsets."""
    for node in nodes:
        yield node
        yield from _walk(node.children)


def _head(node):
    return node.items[0].symbol if node.items else None


def instrument(source, path):
    """Map staged event bodies and setup expressions to their Scheme forms."""
    # Bare client modules need not import the browser FFI. Instrumenting
    # them must not introduce a dependency their compiler cannot resolve.
    if "(ocotillo javascript)" not in source or "(scheme base)" not in source:
        return source
    entry = Path(os.environ["RR_DEV_ENTRY"])
    text = entry.read_text(encoding="utf-8")
    forms = list(_walk(LocatedSourceReader(text)))
    page = Path(path).stem
    for form in forms:
        if (
            _head(form) == "define-page"
            and len(form.items) > 1
            and form.items[1].items
            and form.items[1].items[0].symbol == page
        ):
            components = [node for node in forms if _head(node) == "define-client"]
            forms = list(_walk([form, *components]))
            break
    components = {}
    locations = {}
    for form in forms:
        if form.items:
            line = text.count("\n", 0, form.start) + 1
            location = f"{entry.name}:{line}"
            locations.setdefault(str(form.datum), location)
            if _head(form) in ("define-page", "define-client") and form.items[1].items:
                components[form.items[1].items[0].symbol] = location
    edits = []

    def protect(first, last):
        location = locations.get(str(first.datum))
        if not location:
            return
        prefix = (
            '(guard (rr:reason (else ((js-global "__rrReport") '
            + json.dumps(location, ensure_ascii=False)
            + " (if (error-object? rr:reason) (error-object-message rr:reason) "
            + '"Raised Scheme value")) (raise rr:reason))) '
        )
        edits.append((first.start, prefix))
        edits.append((last.end, ")"))

    def retain(node, owner, depth=0):
        """Identify declarations by lexical owner and normalized initializer."""
        head = _head(node)
        if head in ("quote", "define-syntax") or node.opening == "'":
            return
        if head == "quasiquote" or node.opening == "`":
            depth += 1
        elif head in ("unquote", "unquote-splicing") or node.opening in (",", ",@"):
            depth -= 1
        if (
            not depth
            and head == "define"
            and len(node.items) > 1
            and node.items[1].items
        ):
            owner += "/" + str(node.items[1].items[0].symbol)
        if (
            not depth
            and head in ("define-reactive", "define-transient")
            and len(node.items) == 3
        ):
            digest = hashlib.sha256(str(node.datum).encode()).hexdigest()
            site = json.dumps(owner + "/" + digest, ensure_ascii=False)
            edits.extend([(node.start, f"(rrdev:retained {site} "), (node.end, ")")])
        for child in node.children:
            retain(child, owner, depth)

    mounted = "(rr:hydrate-sxml!" in source
    retain_state = mounted and (
        "(define-reactive " in source or "(define-transient " in source
    )
    for form in LocatedSourceReader(source):
        visit = _head(form) == "define" and _head(form.items[1]) == "rr:visit"
        if mounted and _head(form) == "import":
            # Run before the new module looks up any nodes. A slow download
            # leaves the previous page live, including edits made meanwhile.
            version = json.dumps(os.environ.get("RR_DEV_GENERATION", ""))
            edits.append((form.end, f' ((js-global "__rrBegin") {version})'))
        if retain_state:
            if _head(form) == "import":
                edits.append((form.end - 1, " (prefix (roadrunner reload) rrdev:)"))
            else:
                # Shared factories can outlive the page that first mounted them.
                retain(form, "" if visit else page)
        # Client SXML can contain nested actions inside unquoted attributes.
        for node in _walk([form]):
            if node.opening == "," and node.children:
                action = node.children[0]
            elif _head(node) == "unquote" and len(node.items) == 2:
                action = node.items[1]
            else:
                continue
            if _head(action) == "action" and len(action.items) > 1:
                protect(action.items[1], action.items[-1])
            elif _head(action) == "lambda" and len(action.items) > 2:
                protect(action.items[2], action.items[-1])
        if visit or _head(form) == ".forEach":
            for node in _walk([form]):
                if _head(node) == "rr:hydrate-sxml!":
                    # Associate the generated root handler with its declaration.
                    call = next(
                        (n for n in _walk([node]) if _head(n) == "rr:unhandled"), None
                    )
                    if call is not None:
                        name = str(call.items[1].datum)
                        root = next(
                            n for n in _walk([node]) if _head(n) == "rr:component"
                        )
                        key = root.items[1]
                        identity = json.dumps(name, ensure_ascii=False)
                        edits.extend(
                            [
                                (key.start, "(begin "),
                                (
                                    key.end,
                                    f' ((js-global "__rrRoot") rr:node {identity}))',
                                ),
                            ]
                        )
                        label = json.dumps(
                            f"{name} · {components.get(name, entry.name)}",
                            ensure_ascii=False,
                        )
                        edits.append(
                            (
                                node.start,
                                f'((js-global "__rrInspect") rr:node {label} (lambda () ',
                            )
                        )
                        edits.append((node.end, "))"))
                        edits.append(
                            (
                                call.start,
                                f'(begin ((js-global "__rrReport") {label} '
                                "(if (error-object? reason) (error-object-message reason) "
                                '"Component failed")) ',
                            )
                        )
                        edits.append((call.end, ")"))
                    if visit:
                        continue
                    break
                if _head(node) == ".addEventListener":
                    callback = node.items[-1]
                    if _head(callback) == "lambda" and len(callback.items) > 2:
                        # A literal page lambda is applied to the native event.
                        body = callback.items[2]
                        if body.items and _head(body.items[0]) == "lambda":
                            callback = body.items[0]
                        if len(callback.items) > 2:
                            protect(callback.items[2], callback.items[-1])
                    break
        elif _head(form) == "define" and len(form.items) == 3 and form.items[1].symbol:
            protect(form.items[2], form.items[2])
        elif _head(form) not in (
            "import",
            "define",
            "define-syntax",
            "define-reactive",
            "define-resource",
            "define-computed",
            "define-mutation",
            "define-transient",
            "define-record-type",
        ):
            protect(form, form)
    for offset, addition in sorted(edits, reverse=True):
        source = source[:offset] + addition + source[offset:]
    return source


def inject(body):
    """Install the development script before any deferred ES modules run."""
    version = os.environ["RR_DEV_GENERATION"]
    script = f'<script src="/_rr/dev.js?v={version}"></script>'.encode()
    index = body.lower().find(b"</head>")
    return body + script if index < 0 else body[:index] + script + body[index:]


def install(app, error=None):
    """Reserve development routes only on the supervised loopback server."""
    headers = {"cache-control": "no-store"}
    script = Path(__file__).with_name("dev.js").read_bytes()

    async def state(request):
        return JSONResponse(
            {"generation": os.environ["RR_DEV_GENERATION"], "error": error},
            headers=headers,
        )

    async def runtime(request):
        return Response(script, media_type="text/javascript", headers=headers)

    app.routes[:0] = [Route("/_rr/dev.json", state), Route("/_rr/dev.js", runtime)]


def run():
    """Run Ocotillo and keep the previous development port usable after errors."""
    import ocotillo

    try:
        ocotillo.run(os.environ["RR_DEV_ENTRY"], [], library_path=sys.argv[1:])
    except Exception as exc:
        traceback.print_exc()
        message = "".join(traceback.format_exception_only(exc))[-4000:]
        address = Path(os.environ["RR_DEV_ADDRESS"])
        port = (
            int(address.read_text())
            if address.exists()
            else int(os.getenv("RR_DEV_PORT", 8000))
        )

        async def failure(request):
            return HTMLResponse(
                inject(b"<!doctype html><title>Roadrunner</title>"),
                status_code=500,
                headers={"cache-control": "no-store"},
            )

        app = Starlette(routes=[Route("/{path:path}", failure)])
        install(app, message)
        uvicorn.run(
            app, host="127.0.0.1", port=port, proxy_headers=False, access_log=False
        )
    return 0


def source_location(entry, symbol):
    """Find a written reference in a staged form for an unbound name."""
    path = Path(entry)
    text = path.read_text(encoding="utf-8")
    for form in _walk(LocatedSourceReader(text)):
        if _head(form) not in ("action", "client", "reactive", "bind", "client-module"):
            continue
        for reference in _walk(form.items[1:]):
            if reference.symbol == symbol:
                line = text.count("\n", 0, reference.start) + 1
                return f" {path.name}:{line}."
    return ""


if __name__ == "__main__":
    raise SystemExit(run())
