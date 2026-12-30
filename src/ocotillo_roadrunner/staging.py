"""Bridge Scheme declarations to Ocotillo's public ES module compiler."""

import re

import ocotillo

from .deployment import current


def client_url(path):
    """Resolve a script reference while the application is being initialized."""
    deployment = current.get()
    return deployment.modules[str(path)]["url"] if deployment else str(path)


def compile_client(path, source, roots):
    """Compile a standalone program or use its packaged ES module."""
    path, source = str(path), str(source)
    if not re.fullmatch(r"(/[A-Za-z0-9_~-][A-Za-z0-9_.~-]*)+", path):
        raise ValueError("client-module: expected a literal root-relative path")
    deployment = current.get()

    def compile_js():
        search = [str(root) for root in roots]
        if deployment:
            search.extend(deployment.library_path)
        try:
            return ocotillo.compile_javascript(source, library_path=search)
        except ocotillo.JavaScriptCompileError as exc:
            raise ValueError(
                f"client-module {path}: browser code cannot capture server bindings. "
                f"Import or define client names explicitly. Compiler diagnostic: {exc}"
            ) from exc

    return deployment.module(path, source, compile_js) if deployment else compile_js()
