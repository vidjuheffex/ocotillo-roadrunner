# Calling Scheme services

Run `uv run ocotillo examples/greeting.scm`, open
[the greeting page](http://127.0.0.1:8000/) and enter a name.
The click handler awaits a Scheme procedure. Roadrunner sends the arguments
to the server and returns the result to the browser.

## Declare and expose a service

In a server program importing `(scheme base)` and `(roadrunner)`, define a
fixed-arity service. Its body can use ordinary server bindings.

```scheme
(define-service (greet name)
  (unless (string? name) (error "Expected a name"))
  (string-append "Hello, " name "!"))
```

Add `(service-route greet)` to the application's routes to enable
`POST /_rpc/greet`. Only registered routes accept calls. Names begin with
an ASCII letter or underscore and continue with those characters, digits
or hyphens. Each route invokes one procedure directly. There is no global
registry or evaluation of names from the request.

## Call it from a browser module

`service-module` takes a script path, a list of service identifiers, one
browser import form and the browser program. It binds a local procedure
for each listed identifier. Only service names cross the staging boundary.
The following module expects a button and an output element on its page.

```scheme
(define greeting
  (service-module "/greeting.mjs" (greet)
    (import (scheme base) (ocotillo javascript) (ocotillo futures))
    (define document (js-global "document"))
    (define button (.getElementById document "send"))
    (define output (.getElementById document "reply"))
    (.addEventListener button "click"
      (lambda (event)
        (guard (e (else (set! output.textContent "Call failed")))
          (set! output.textContent (await (greet "Ada"))))))))
```

Register `(client-route greeting)` and include `(client-script greeting)`
in SXML as in [Server and browser Scheme](staging.md). For a separately
compiled browser program, import `(roadrunner rpc)` and use
`(define greet (remote-service "greet"))` directly.

The browser procedure checks and serializes arguments immediately and
returns an Ocotillo future. Put both the call and `await` inside `guard`
to handle invalid arguments, network failures, unsuccessful HTTP status
or invalid responses. The browser can keep processing events during Fetch.
The server procedure runs synchronously.

## Data and errors

The wire format is UTF-8 JSON. A request has exactly one
`Content-Type: application/json` header and a positional array such as
`["Ada"]`. A successful response contains one value such as `"Hello, Ada!"`.
Each argument and result must be a string, boolean or exact integer from
−9007199254740991 through 9007199254740991. This keeps integers exact across
the browser's native JSON conversion. Nested containers, null and inexact
numbers are unsupported. Treat returned strings as text when displaying them.

| HTTP status | Meaning |
| --- | --- |
| 400 | Malformed JSON, unsupported argument or wrong argument count |
| 404 / 405 | Unknown route or unsupported method |
| 413 | Request exceeds the application's body limit |
| 415 | Missing, repeated or unsupported content type |
| 500 | Service exception or unsupported result. Server details stay private. |

Roadrunner uses the page origin and rejects redirects. **Every registered
service is a public HTTP endpoint** unless the deployment restricts access.
The list in `service-module` only selects which procedures the browser can
call by name in that module. Clients can send POST requests independently.
Validate application inputs on the server. Apply authentication, authorization
and CSRF protections appropriate to your deployment before exposing sensitive
operations. Roadrunner supplies no session or access policy.
