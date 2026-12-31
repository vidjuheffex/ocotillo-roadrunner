# Call a server procedure

Write `(await (greet name.value))` in a click handler. The browser sends the name to `POST /_rpc/greet`. The server runs `greet` and sends back a string.

```scheme
(import (scheme base) (roadrunner))

(define-app app
  ;; Expose this server procedure to the page. Validate browser input here.
  (define-service (greet name)
    (unless (string? name) (error "Expected a name"))
    (string-append "Hello, " name "!"))

  ;; index serves /. Literal IDs become browser bindings inside the event lambda.
  (define-page (index)
    `(html
       (head (title "Greeting"))
       (body
         (label "Name " (input (@ (id "name"))))
         (button
           (@ (onclick
                ;; Await the generated service call and display its result as text.
                ,(lambda (event)
                   (set! reply.textContent
                     (guard (e (else "Could not greet you."))
                       (await (greet name.value)))))))
           "Greet")
         (output (@ (id "reply")) " ")))))

(serve app)
```

Run the [greeting example](https://github.com/vidjuheffex/ocotillo-roadrunner/blob/main/examples/greeting.scm) with `uv run roadrunner dev examples/greeting.scm` from a checkout.

`define-app` creates a new application with its own lexical scope and routes.
Here `define-service` registers `POST /_rpc/greet` and `define-page` registers
`GET /`. Ordinary `define` bindings remain private. Two applications can use
the same service name and URL independently. Include ordinary route expressions
such as `(get "/health" handler)` in the same body. Routes retain declaration
order, so put catch-all routes last. Starting the server remains explicit.

**Declaring a service inside an application makes it public.** Service names
begin with an ASCII letter or underscore and continue with those characters,
digits or hyphens. The server dispatches only registered procedures.

[Submit a form](forms.md) or [handle overlapping requests](resources.md).

## Data and errors

The wire format is UTF-8 JSON. A request has exactly one
`Content-Type: application/json` header and a positional array such as
`["Ada"]`. A successful response contains one value such as `"Hello, Ada!"`.
Arguments and results can be nested proper lists, vectors, registered
records, strings, booleans and exact integers from −9007199254740991
through 9007199254740991. Strings must be valid UTF-8. Null, inexact
numbers, symbols and improper lists are unsupported. Treat strings as text.

The outer request array contains positional arguments. Inside it, and
in the result, each container starts with a type tag. For example,
`(list "Ada" (vector 2 #t))` becomes `["list","Ada",["vector",2,true]]`.
Nesting is bounded at 32 levels. The application request body limit still
applies.

For records, import `(roadrunner wire)` and register an explicit codec
in a library shared by the server and browser.

```scheme
(define-record-type point (point-at x y) point? (x point-x) (y point-y))
(register-rpc-record! "point-v1" point?
  (lambda (p) (list (point-x p) (point-y p)))
  point-at)
```

A point travels as `["record","point-v1",3,7]`. The decoder only invokes
registered constructors. Use pure constructors and validate field values
before relying on them in a service.

| HTTP status | Meaning |
| --- | --- |
| 400 | Malformed JSON, unsupported argument or wrong argument count |
| 404 / 405 | Unknown route or unsupported method |
| 413 | Request exceeds the application's body limit |
| 415 | Missing, repeated or unsupported content type |
| 422 | An explicit field validation error from `invalid` |
| 500 | Service exception or unsupported result. Server details stay private. |

Roadrunner uses the page origin and rejects redirects. **Every registered
service is a public HTTP endpoint** unless the deployment restricts access.
The list in `service-module` only selects which procedures the browser can
call by name in that module. Clients can send POST requests independently.
Validate application inputs on the server. Apply authentication, authorization
and CSRF protections appropriate to your deployment before exposing sensitive
operations. Roadrunner supplies no session or access policy.

## Explicit registration

Outside `define-app`, a top-level `define-service` creates a service value.
Add `(service-route greet)` to a `make-app` route list to expose it. This
lets you choose exactly which applications serve it. The following lower-level
example assumes a top-level `greet` service.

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
