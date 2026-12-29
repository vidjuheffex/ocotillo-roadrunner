"""Bridge Scheme declarations to Ocotillo's public ES module compiler."""

import re

import ocotillo


def compile_client(path, source, roots):
    """Compile a standalone program for a literal same-origin route."""
    path = str(path)
    if not re.fullmatch(r"(/[A-Za-z0-9_~-][A-Za-z0-9_.~-]*)+", path):
        raise ValueError("client-module: expected a literal root-relative path")
    try:
        return ocotillo.compile_javascript(
            str(source), library_path=[str(root) for root in roots]
        )
    except ocotillo.JavaScriptCompileError as exc:
        raise ValueError(
            f"client-module {path}: browser code cannot capture server bindings. "
            f"Import or define client names explicitly. Compiler diagnostic: {exc}"
        ) from exc
