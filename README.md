# Roadrunner

A Scheme-native HTTP application framework for [Ocotillo](https://github.com/vidjuheffex/ocotillo).
Roadrunner renders SXML on the server and leaves browser JavaScript optional.
It uses Starlette for HTTP routing and static files and Uvicorn for serving ASGI.

## Quick start

From this checkout:

```sh
uv sync
uv run ocotillo examples/hello.scm
```

Open http://127.0.0.1:8000 or try `curl http://127.0.0.1:8000/hello/Scheme`.

```scheme
(import (scheme base) (roadrunner))

(define app
  (make-app
    (list
      (get "/"
        (lambda (request)
          (sxml-response
            '(html (head (title "Roadrunner"))
                   (body (h1 "Hello from Scheme"))))))
      (get "/hello/{name}"
        (lambda (request)
          (sxml-response
            `(html (body (h1 "Hello, " ,(request-path-param request "name")))))))
      (post "/echo"
        (lambda (request)
          (text-response (request-body-text request)))))))

(serve app)
```

The package advertises `(roadrunner)` through Ocotillo's installed library
discovery mechanism; consumers do not need to configure library paths.
Until the package is published, install the checkout with `uv add /path/to/ocotillo-roadrunner`.

## API

### Applications and routes

- `(make-app routes [max-body-bytes])`: creates an independent application
  from a proper list of routes. The request body limit defaults to 1 MiB.
- `(route method path handler)`: an uppercase HTTP method string, a URL path
  pattern, and an ordinary one-argument Scheme procedure returning a response.
  `get`, `post`, `put`, `patch` and `delete` take just the path and handler.
- `(static-route "/assets" "public")`: serve a local directory under a literal
  URL prefix. The directory must exist; relative paths resolve against the
  process's working directory. Directory listings and symlinks escaping the
  root are not served.
- `(serve app [host port])`: starts Uvicorn, blocking until shut down.
  Defaults to loopback (`127.0.0.1`) and port 8000.

Routes match in declaration order. Identical patterns are grouped at their
first occurrence so multiple methods share an Allow header. Duplicate
method/pattern declarations are errors. Use `{name}` for a single path
segment or `{name:path}` for a remaining path; parameters are strings.
Put specific paths before general patterns. Automatic HEAD falls back to GET
unless an explicit HEAD route exists. OPTIONS is not automatically synthesized;
declare it when required. Starlette handles trailing-slash redirects, 404 and
405 responses.

### Requests

| Procedure | Result |
|---|---|
| `(request-method request)` | HTTP method string |
| `(request-path request)` | Decoded URL path |
| `(request-path-param request name)` | String or `#f` if missing |
| `(request-query-param request name)` | First value or `#f` |
| `(request-query-values request name)` | List of all values, in order |
| `(request-header request name)` | First header value or `#f` |
| `(request-header-values request name)` | List of all matching header values |
| `(request-body request)` | Fresh Scheme bytevector |
| `(request-body-text request)` | Strict UTF-8 decoded string |

Names are strings; header lookup is case-insensitive. Empty values are
distinct from missing values. Bodies are buffered up to the configured limit,
then rejected with HTTP 413. Invalid UTF-8 raises an error; handlers can use
`guard` to return a 400 response or decode explicitly.

### Responses

- `(text-response text [status])`: UTF-8 plain text, status 200 by default.
- `(sxml-response tree [status])`: UTF-8 HTML via Ocotillo's existing
  `(sxml serializer)` / `srl:sxml->html-noindent`. An explicit `html` root
  receives an HTML5 doctype; fragments remain fragments.
- `(make-response status headers body)`: explicit final status, association
  list of string header-name/value pairs, and a string or bytevector body.
  Strings are UTF-8 encoded. Repeated headers such as Set-Cookie are retained.
  Uvicorn/Starlette manage transport headers and content length.

```scheme
(make-response 302
  '(("Location" . "/") ("Cache-Control" . "no-store"))
  "")
```

An ordinary handler returns a response; exceptions and non-response results
produce HTTP 500 without exposing the exception to clients. Invalid response
statuses, header injection, transport-controlled headers and bodies on
body-forbidden statuses are rejected explicitly. Use SXML as structured
markup, not as an HTML sanitizer: do not construct tag/attribute names,
script contents or URLs from untrusted data without context-specific checks.

## Deployment and scope

Phase 4.1 is a server-side Python-target library. The ASGI application can
also be hosted by Python ASGI tooling; the built-in server runs one worker.
Handlers run synchronously on the server event-loop thread. Blocking operations
block other requests in that process; cooperative Scheme suspension, streaming
request/response APIs, worker management, WebSockets, client compilation,
RPC, reactive DOM and unified builds are intentionally not implemented here.
Use an external reverse proxy for TLS/public deployment, configure proxy
trust explicitly, and supervise/restart server processes as appropriate.
No Ocotillo compiler, runtime or performance targets are changed.

## Development

```sh
uv sync --locked
uv run --locked ruff check src tests
uv run --locked python -m unittest discover -s tests -v
uv build
```
