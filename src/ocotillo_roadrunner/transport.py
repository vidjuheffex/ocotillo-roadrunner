"""Private ASGI transport for the (roadrunner) Scheme library."""

import os
from dataclasses import dataclass
from pathlib import Path
from re import fullmatch
from urllib.parse import quote

import uvicorn
from starlette.applications import Starlette
from starlette.convertors import PathConvertor, StringConvertor
from starlette.exceptions import HTTPException
from starlette.requests import ClientDisconnect, Request
from starlette.responses import Response
from starlette.routing import Mount, Route, compile_path, replace_params
from starlette.staticfiles import StaticFiles

from .deployment import current, digest


def _token(value):
    return fullmatch(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+", value) is not None


@dataclass(frozen=True)
class Incoming:
    request: Request
    body: bytes


@dataclass(frozen=True)
class Outgoing:
    status: int
    headers: tuple
    body: bytes


@dataclass(frozen=True)
class Handler:
    method: str
    path: str
    procedure: object


@dataclass(frozen=True)
class ModuleRoute:
    path: str
    url: str
    response: Outgoing


@dataclass(frozen=True)
class Static:
    prefix: str
    directory: Path


@dataclass(frozen=True)
class StaticPaths:
    paths: tuple


def static_paths(paths):
    """Keep enumeration local to the application that declares it."""
    return StaticPaths(tuple(map(str, paths)))


def static_export_p():
    """Let staged pages omit server navigation during a static export."""
    deployment = current.get()
    return bool(deployment and deployment.exporting)


def make_route(method, path, procedure):
    method, path = str(method), str(path)
    if not _token(method) or method != method.upper():
        raise ValueError("route: expected an uppercase HTTP method")
    if not path.startswith("/") or "?" in path or "#" in path:
        raise ValueError("route: expected an absolute URL path pattern")
    try:
        _, _, converters = compile_path(path)
    except (AssertionError, ValueError) as exc:
        raise ValueError(f"route: invalid path pattern {path!r}") from exc
    if any(not isinstance(c, (StringConvertor, PathConvertor))
           for c in converters.values()):
        raise ValueError("route: only string and path parameters are supported")
    return Handler(method, path, procedure)


def page_url(path, values):
    """Build a local URL using the same parameter rules as the HTTP route."""
    pattern, template, converters = compile_path(str(path))
    if len(values) != len(converters):
        raise ValueError(f"url-for: expected {len(converters)} path parameters")
    params = dict(zip(converters, map(str, values), strict=True))
    for name, value in params.items():
        if isinstance(converters[name], StringConvertor) and (not value or "/" in value):
            raise ValueError(f"url-for: expected a single segment for {name}")
    result, _ = replace_params(template, converters, params.copy())
    if not result.startswith("/") or result.startswith("//") or any(
        part in (".", "..") for part in result.split("/")
    ):
        raise ValueError("url-for: expected a local path without dot segments")
    match = pattern.fullmatch(result)
    if not match or match.groupdict() != params:
        raise ValueError("url-for: ambiguous path parameters")
    return quote(result, safe="/")


def inline_css(source):
    """Prevent a CSS string or comment from ending an HTML raw text element."""
    deployment = current.get()
    text = deployment.urls.css(str(source)) if deployment else str(source)
    return text.replace("</", "<\\/")


def style_class(source):
    """Name a component by its serialized declarations, independent of import order."""
    return "rr-" + digest(str(source).encode())[:20]


@dataclass(frozen=True)
class Stylesheet:
    url: str
    response: Outgoing


def style_route(parts):
    """Combine trusted CSS fragments once per application in first-use order."""
    source = "".join(dict.fromkeys(map(str, parts)))
    deployment = current.get()
    if deployment:
        source = deployment.urls.css(source)
    data = source.encode()
    url = f"/_rr/{digest(data)}.css"
    if deployment:
        deployment.stylesheet(url, data)
    headers = (
        (b"content-type", b"text/css; charset=utf-8"),
        (b"cache-control", b"public, max-age=31536000, immutable"),
    )
    return Stylesheet(url, Outgoing(200, headers, data))


def style_url(sheet):
    """Return the same public URL at build time and on a running server."""
    return sheet.url


def module_route(path, url, response):
    """Preserve the declared URL alongside its cacheable build URL."""
    return ModuleRoute(str(path), str(url), response)


def static_route(prefix, directory):
    prefix, directory = str(prefix), Path(str(directory))
    if (not prefix.startswith("/") or prefix == "/" or prefix.endswith("/")
            or any(c in prefix for c in "{}?#")):
        raise ValueError("static-route: expected a non-root literal URL prefix without trailing slash")
    deployment = current.get()
    directory = (deployment.static_directory(prefix, directory) if deployment
                 else directory.resolve(strict=True))
    if not directory.is_dir():
        raise ValueError("static-route: expected an existing directory")
    return Static(prefix, directory)


def response_p(value):
    """Allow a page to return an explicit response, such as a 404."""
    return isinstance(value, Outgoing)


def make_response(status, headers, body):
    if type(status) is not int or not 200 <= status <= 599:
        raise ValueError("make-response: expected a final HTTP status (200–599)")
    body = bytes(body) if isinstance(body, bytearray) else str(body).encode("utf-8")
    if status in (204, 205, 304) and body:
        raise ValueError("make-response: this status does not allow a response body")
    fields = []
    for name, value in headers:
        name, value = str(name).lower(), str(value)
        if not _token(name):
            raise ValueError("make-response: invalid HTTP header name")
        if name in {"content-length", "transfer-encoding", "connection", "keep-alive",
                    "upgrade", "trailer", "te", "proxy-connection"}:
            raise ValueError(f"make-response: transport controls {name}")
        if any(ord(c) < 32 and c != "\t" or ord(c) == 127 for c in value):
            raise ValueError("make-response: invalid HTTP header value")
        try:
            fields.append((name.encode("ascii"), value.encode("latin-1")))
        except UnicodeEncodeError as exc:
            raise ValueError("make-response: headers must be Latin-1 encodable") from exc
    if sum(name == b"content-type" for name, _ in fields) > 1:
        raise ValueError("make-response: duplicate Content-Type")
    return Outgoing(status, tuple(fields), body)


def request_method(incoming):
    return incoming.request.method


def request_path(incoming):
    return incoming.request.scope["path"]


def request_path_param(incoming, name):
    return incoming.request.path_params.get(str(name), False)


def request_query_values(incoming, name):
    return incoming.request.query_params.getlist(str(name))


def request_header_values(incoming, name):
    return incoming.request.headers.getlist(str(name))


def request_body(incoming):
    return bytearray(incoming.body)


def request_body_text(incoming):
    return incoming.body.decode("utf-8")


async def _read_body(request, limit):
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > limit:
            raise HTTPException(413, "Request body too large")
        body.extend(chunk)
    return bytes(body)


def _endpoint(methods, limit):
    async def dispatch(request):
        method = request.method
        handler = methods.get(method)
        if handler is None and method == "HEAD":
            handler = methods.get("GET")
        if handler is None:
            # Starlette ordinarily catches this before calling the endpoint.
            raise HTTPException(405)
        try:
            body = await _read_body(request, limit)
        except ClientDisconnect:
            return Response(status_code=400)
        result = handler(Incoming(request, body))
        if not isinstance(result, Outgoing):
            raise TypeError("Roadrunner handler must return a response")
        body = result.body
        if getattr(request.app.state, "rr_dev", False) and any(
            key == b"content-type" and value.lower().split(b";")[0] == b"text/html"
            for key, value in result.headers
        ):
            from .development import inject

            body = inject(body)
        response = Response(body, status_code=result.status)
        response.raw_headers.extend(result.headers)
        return response
    return dispatch


class Application:
    """ASGI application; HEAD sends headers but never a response body."""

    def __init__(self, app):
        self.app = app
        self.deployment = current.get()

    @property
    def routes(self):
        """Return the effective route order for build validation."""
        return [
            [route.path, sorted(route.methods) if isinstance(route, Route) else ["STATIC"]]
            for route in self.app.routes
        ]

    async def __call__(self, scope, receive, send):
        async def send_head(message):
            if message["type"] == "http.response.body":
                message = {**message, "body": b""}
            await send(message)
        sender = send_head if scope.get("method") == "HEAD" else send
        if self.deployment is None:
            return await self.app(scope, receive, sender)
        token = current.set(self.deployment)
        try:
            await self.app(scope, receive, sender)
        finally:
            current.reset(token)


def _expand_modules(routes):
    styles = set()
    for route in routes:
        if isinstance(route, Stylesheet):
            if route.url not in styles:
                styles.add(route.url)
                yield Handler("GET", route.url, lambda request, body=route.response: body)
            continue
        if not isinstance(route, ModuleRoute):
            yield route
            continue
        asset = route.response
        yield Handler("GET", route.path, lambda request, body=asset: body)
        if route.url != route.path:
            headers = asset.headers + ((b"cache-control", b"public, max-age=31536000, immutable"),)
            immutable = Outgoing(asset.status, headers, asset.body)
            yield Handler("GET", route.url, lambda request, body=immutable: body)


def make_app(routes, limit):
    if type(limit) is not int or limit < 0:
        raise ValueError("make-app: body limit must be a nonnegative exact integer")
    # Group identical patterns so method rejection has a complete Allow header.
    patterns = {}
    ordered = []
    static_prefixes = set()
    paths = []
    for spec in _expand_modules(routes):
        if isinstance(spec, StaticPaths):
            paths.extend(spec.paths)
        elif isinstance(spec, Handler):
            if spec.path not in patterns:
                patterns[spec.path] = {}
                ordered.append(spec.path)
            methods = patterns[spec.path]
            if spec.method in methods:
                raise ValueError(f"make-app: duplicate route {spec.method} {spec.path}")
            methods[spec.method] = spec.procedure
        elif isinstance(spec, Static):
            if spec.prefix in static_prefixes:
                raise ValueError(f"make-app: duplicate static prefix {spec.prefix}")
            static_prefixes.add(spec.prefix)
            ordered.append(spec)
        else:
            raise TypeError("make-app: expected route or static-route")
    compiled = []
    for spec in ordered:
        if isinstance(spec, Static):
            compiled.append(Mount(spec.prefix, app=StaticFiles(directory=spec.directory)))
        else:
            methods = patterns[spec]
            compiled.append(Route(spec, _endpoint(methods, limit), methods=list(methods)))
    app = Application(Starlette(routes=compiled, debug=False))
    app.static_paths = paths
    return app


def serve(app, host, port):
    if not isinstance(app, Application):
        raise TypeError("serve: expected an application")
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("serve: expected port in 1–65535")
    deployment = current.get()
    if deployment:
        if deployment.server is not None:
            raise ValueError("application entry must call serve exactly once")
        deployment.server = (app, str(host), port)
        return
    dev = "RR_DEV_GENERATION" in os.environ and str(host) in ("localhost", "127.0.0.1", "::1")
    if dev:
        from .development import install

        port = int(os.getenv("RR_DEV_PORT", port))
        Path(os.environ["RR_DEV_ADDRESS"]).write_text(str(port))
        app.app.state.rr_dev = True
        install(app.app)
    uvicorn.run(app, host=str(host), port=port, workers=1, proxy_headers=False, access_log=not dev)
