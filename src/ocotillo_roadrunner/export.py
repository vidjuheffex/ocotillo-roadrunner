"""Render public GET routes to a standalone tree without starting a server."""

import asyncio
import hashlib
import json
import shutil
import tempfile
from functools import partial
from pathlib import Path

import ocotillo
from starlette.requests import Request
from starlette.routing import Match, Mount

from .cli import compile_entry, install_directory
from .deployment import Deployment, current, digest
from .urls import SiteURLs, local_path

_MARKER = ".roadrunner-export"


class StaticDeployment(Deployment):
    """Run snapshot programs during the build and keep server code private."""

    exporting = True

    def renderer(self, page, source):
        """Return a live renderer instead of packaging a future server entry."""
        if source not in self.renderers:
            self.renderers[source] = ocotillo.load(
                source=source, library_path=self.library_path
            )["render"]
        return self.renderers[source]


def _match(app, path):
    """Honor Starlette's actual route order and parameter decoding."""
    scope = dict(
        type="http",
        method="GET",
        path=path,
        root_path="",
        scheme="https",
        query_string=b"",
        headers=[],
        app=app,
        server=("localhost", 443),
    )
    for route in app.routes:
        match, child = route.matches(scope)
        if match == Match.FULL:
            return route, {**scope, **child}
    raise ValueError(f"no GET route for export path {path}")


def _plan(app, paths, modules):
    """Validate all routes before evaluating any page handlers."""
    pages = {}
    dynamic = set()
    for route in app.routes:
        if isinstance(route, Mount):
            continue
        if route.methods != {"GET", "HEAD"}:
            raise ValueError(
                f"static export requires GET only: {route.path} {sorted(route.methods)}"
            )
        if route.param_convertors:
            dynamic.add(route.path)
        elif route.path not in modules:
            path = local_path(route.path)
            selected, scope = _match(app, path)
            if selected is not route:
                raise ValueError(f"shadowed export route: {path}")
            pages[path] = route, scope
    for url in paths:
        path = local_path(url)
        route, scope = _match(app, path)
        if isinstance(route, Mount) or not route.param_convertors:
            raise ValueError(f"expected a parameterized page for {url}")
        dynamic.discard(route.path)
        pages[path] = route, scope
    if dynamic:
        raise ValueError(
            f"provide static-paths or --path for {', '.join(sorted(dynamic))}"
        )
    return pages


async def _render(deployment, paths):
    """Run each page with an empty GET request and no listening socket."""
    app = deployment.server[0]
    plan = _plan(app.app, [*app.static_paths, *paths], deployment.modules)
    files = {}
    html = set()
    directories = set()

    def add(path, data):
        name = path[1:]
        if not name or name.endswith("/") or name in files or name == _MARKER:
            raise ValueError(f"invalid or conflicting export output: {path}")
        files[name] = data
        return name

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    # A static-route expression can be evaluated without ever being mounted.
    # Publish only mounts belonging to the application passed to serve.
    for mount in app.app.routes:
        if not isinstance(mount, Mount):
            continue
        root = Path(mount.app.directory)
        prefix = local_path(mount.path)
        for file in sorted(root.rglob("*")):
            if file.is_file():
                add(prefix + "/" + file.relative_to(root).as_posix(), file)

    for path, (route, scope) in plan.items():
        try:
            response = await route.endpoint(Request(scope, receive))
        except Exception as exc:
            raise ValueError(f"rendering {path}: {exc}") from exc
        cache = response.headers.get("cache-control", "").lower()
        if (
            "set-cookie" in response.headers
            or "private" in cache
            or "no-store" in cache
        ):
            raise ValueError(f"refusing to export private response: {path}")
        if response.status_code != 200:
            raise ValueError(f"export GET {path} returned HTTP {response.status_code}")
        if (
            response.headers.get("content-type", "").split(";")[0].lower()
            == "text/html"
        ):
            if not path.lower().endswith((".html", ".htm")):
                path = path.rstrip("/")
                directories.add(path)
                path += "/index.html"
            html.add(path[1:])
        add(path, response.body)
    return files, html, directories


def _marker(root, name=_MARKER):
    """Fingerprint all public files so a rebuild preserves hand-edited outputs."""
    entries = {}
    for path in root.rglob("*"):
        if path.is_symlink():
            raise ValueError(f"unexpected symlink in export: {path}")
        if path.is_file() and path != root / name:
            with path.open("rb") as stream:
                entries[path.relative_to(root).as_posix()] = hashlib.file_digest(
                    stream, "sha256"
                ).hexdigest()
    return (
        "roadrunner-export "
        + digest(json.dumps(entries, sort_keys=True).encode())
        + "\n"
    )


def export_site(entry, output, libraries, base_path, paths):
    """Stage the complete site and replace only an unchanged earlier export."""
    urls = SiteURLs(base_path)
    entry = entry.resolve(strict=True)
    if output.is_symlink():
        raise ValueError("output must not be a symbolic link")
    output = output.resolve()
    if entry.is_relative_to(output) or Path.cwd().is_relative_to(output):
        raise ValueError("output must not contain the entry file or working directory")
    if output.exists() and any(output.iterdir()):
        marker = output / _MARKER
        # Accept a fingerprint from the earlier development builds once.
        if not marker.exists():
            marker = output / ".nojekyll"
        if (
            not marker.is_file()
            or marker.is_symlink()
            or marker.read_text() != _marker(output, marker.name)
        ):
            raise ValueError(
                f"refusing to replace unrelated or modified directory {output}, use -o"
            )
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        bundle = Path(temp) / "bundle"
        bundle.mkdir()
        deployment = compile_entry(
            entry, bundle, libraries, partial(StaticDeployment, urls=urls)
        )
        token = current.set(deployment)
        try:
            files, html, directories = asyncio.run(_render(deployment, paths))
        finally:
            current.reset(token)
        root = Path(temp) / "site"
        root.mkdir()
        for name, data in files.items():
            file = root / name
            file.parent.mkdir(parents=True, exist_ok=True)
            with file.open("xb") as stream:
                if isinstance(data, Path):
                    with data.open("rb") as asset:
                        shutil.copyfileobj(asset, stream)
                else:
                    stream.write(urls.html(data, directories) if name in html else data)
        (root / _MARKER).write_text(_marker(root))
        install_directory(root, output)
    print(f"Exported {len(files)} files to {output}")
