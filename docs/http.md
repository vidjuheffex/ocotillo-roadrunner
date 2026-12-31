# HTTP routes

Use `define-page` for [HTML pages](pages.md). Use a route handler when you need control over the method, status, headers or response body.

## Applications and routes

Save this as `app.scm` and run `uv run roadrunner dev app.scm`. Visit
[/hello/Ada](http://127.0.0.1:8000/hello/Ada) to see the path parameter.

```scheme
(import (scheme base) (roadrunner))

;; The parameter name comes from the route pattern below.
(define (hello request)
  (text-response
    (string-append "Hello, " (request-path-param request "name"))))

(define app
  (make-app
    (get "/" (lambda (request) (text-response "Home")))
    (get "/hello/{name}" hello)
    (post "/echo" (lambda (request)
                    (text-response (request-body-text request))))))

(serve app)
```

An empty `(make-app)` has no routes. For a computed list or a custom
request body limit, use `(make-app routes)` or `(make-app routes max-body-bytes)`.
The default limit is 1 MiB.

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

## Requests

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

## Responses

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

Roadrunner runs server handlers on the Python target. The ASGI application can
also be hosted by Python ASGI tooling; the built-in server runs one worker.
Handlers run synchronously on the server event-loop thread. Blocking operations
block other requests in that process; cooperative Scheme suspension, streaming
request/response APIs, worker management, WebSockets and
reactive DOM remain outside this API. See [Build and deploy](deployment.md)
for precompiled applications.
Use an external reverse proxy for TLS/public deployment, configure proxy
trust explicitly, and supervise/restart server processes as appropriate.
No Ocotillo compiler, runtime or performance targets are changed.


See the generated [API reference](api-reference.md) for the exported procedures.
