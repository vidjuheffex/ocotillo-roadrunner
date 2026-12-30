"""Bridge Scheme declarations to Ocotillo's public ES module compiler."""

import os
import re
from pathlib import Path

import ocotillo

from .deployment import current, digest


def inline_identity(source):
    """Compare inline views across layouts without embedding browser source in HTML."""
    return ":" + digest(str(source).encode())


def client_url(path):
    """Resolve a script reference while the application is being initialized."""
    deployment = current.get()
    return deployment.modules[str(path)]["url"] if deployment else str(path)


def compile_client(path, source, roots, forms=False):
    """Compile a standalone program or use its packaged ES module."""
    path, source = str(path), str(source)
    if not re.fullmatch(r"(/[A-Za-z0-9_~-][A-Za-z0-9_.~-]*)+", path):
        raise ValueError("client-module: expected a literal root-relative path")
    deployment = current.get()

    enhancement = (
        Path(__file__).with_name("forms.js").read_text(encoding="utf-8")
        if forms
        else ""
    )

    def compile_js():
        if forms and not source:
            return enhancement
        search = [str(root) for root in roots]
        if deployment:
            search.extend(deployment.library_path)
        program = source
        entry = os.environ.get("RR_DEV_ENTRY")
        if entry and not deployment:
            from .development import instrument

            if search:
                with Path(os.environ["RR_DEV_ROOTS"]).open("a") as extra:
                    for root in search:
                        print(Path(root).resolve(), file=extra)
            program = instrument(source, path)
        try:
            return (
                ocotillo.compile_javascript(program, library_path=search) + enhancement
            )
        except ocotillo.JavaScriptCompileError as exc:
            diagnostic = str(exc)
            missing = re.search(r"binding not supported: ([^\s]+)", diagnostic)
            hint = ""
            if missing:
                name = missing.group(1)
                hint = (
                    f" browser code cannot capture server bindings such as {name} implicitly. "
                    "In a page, pass a component argument or declare inputs with (client (name) ...). "
                    "Define it in (client ...), import its library or expose a define-service."
                )
                if entry:
                    from .development import source_location

                    hint += source_location(entry, name)
            elif "library" in diagnostic.lower():
                hint = " Check the browser import and --library-path."
            raise ValueError(f"client-module {path}:{hint} {diagnostic}") from exc

    return (
        deployment.module(path, source + enhancement, compile_js)
        if deployment
        else compile_js()
    )


def compile_renderer(page, source):
    """Compile a private Scheme program once, outside the server's lexical scope."""
    deployment = current.get()
    if deployment:
        return deployment.renderer(str(page), str(source))
    return ocotillo.load(source=str(source))["render"]
