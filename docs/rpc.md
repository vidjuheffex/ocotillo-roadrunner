# Calling Scheme services

Run `uv run ocotillo examples/greeting.scm`, open
[the greeting page](http://127.0.0.1:8000/) and enter a name.
The click handler awaits a Scheme procedure. Roadrunner sends the arguments
to the server and returns the result to the browser.

## Declare an application

```scheme
(import (scheme base) (roadrunner))

(define-app app
  (define-service (greet name)
    (unless (string? name) (error "Expected a name"))
    (string-append "Hello, " name "!"))

  (define-page (index)
    `(html
       (head (title "Greeting"))
       (body
         (label "Name " (input (@ (id "name"))))
         (button
           (@ (onclick
                ,(client
                   (set! reply.textContent
                     (guard (e (else "Could not greet you."))
                       (await (greet name.value)))))))
           "Greet")
         (output (@ (id "reply")) " ")))))

(serve app)
```

`define-app` creates a new application with its own lexical scope and routes.
Here `define-service` registers `POST /_rpc/greet` and `define-page` registers
`GET /`. Ordinary `define` bindings remain private. Two applications can use
the same service name and URL independently. Include ordinary route expressions
such as `(get "/health" handler)` in the same body. Routes retain declaration
order, so put catch-all routes last. Starting the server remains explicit.

**Declaring a service inside an application makes it public.** Service names
begin with an ASCII letter or underscore and continue with those characters,
digits or hyphens. The server dispatches only registered procedures.

## Page paths and links

`index` maps to `/`. Other names keep their spelling, so `home` maps to
`/home` and `user-profile` maps to `/user-profile`. Supply a path before
the template to override either convention. Include a request binding
only when the page needs it.

```scheme
(define-app site
  (define-page (index)
    `(html (body
       (a (@ (href ,(url-for about))) "About")
       (a (@ (href ,(url-for profile "Ada Lovelace"))) "Profile"))))

  (define-page (about) "/company"
    `(html (body (a (@ (href ,(url-for index))) "Home"))))

  (define-page (profile request) "/users/{id}"
    `(html (body (h1 ,(request-path-param request "id"))))))
```

`url-for` uses the page binding, so the first link points to `/company`.
The second points to `/users/Ada%20Lovelace`. Pass one unencoded string per
parameter in path order. A regular parameter requires one nonempty segment.
A `{rest:path}` parameter can include slashes. Roadrunner rejects dot
segments, ambiguous parameter splits and paths starting with two slashes.
The result is a root-relative path suitable for an SXML attribute.

## Stage an event handler

Use `(onclick ,(client ...))` inside the attribute list of a quasiquoted
page. The comma creates a handler marker on the server. Only the browser
executes the expressions inside `client`. Other unquoted expressions, such
as `,(request-query-param request "name")` in a text node, run per request.

- The handler receives `event` and can use `document`. A literal ID such as
  `(id "name")` makes the element available as `name`, including `name.value`.
  Choose unique Scheme identifiers distinct from services, imported
  procedures and the reserved `document` and `event` names.
- A referenced service such as `greet` has a browser procedure in scope.
  Await its result with `await`. Private server bindings stay on the server.
- Roadrunner discovers literal event attributes and IDs at application
  startup. Keep them directly in the template. Dynamically constructed
  event attributes and inline JavaScript strings are unsupported.
- Each interactive page gets one external module, here `/_rr/index.mjs`.
  Use simple URL-safe page names. The module binds listeners to generated
  `data-rr-*` attributes. Reserve that prefix for Roadrunner. Pages without
  handlers or browser setup generate no browser module.

## Share browser state across handlers

Place a `(client ...)` clause immediately before the SXML template to run
setup once when the module loads. This happens in each browser document.
It runs after the generated DOM and service bindings are available and
before Roadrunner attaches the event listeners. A page with only setup
also gets a module.

Run `uv run roadrunner dev examples/score.scm`. Each tab starts at zero.
Both buttons use the same local variable and rendering procedure.

```scheme
(import (scheme base) (roadrunner))

(define-app app
  (define-page (index)
    (client
      (import (scheme char))
      (define points 0)
      (define (render!)
        (set! score.textContent
              (string-append (string-upcase "score") " " (number->string points))))
      (render!))
    `(html
       (head (title "Score"))
       (body
         (output (@ (id "score")) "0")
         (button (@ (onclick ,(client (set! points (+ points 1)) (render!)))) "Add")
         (button (@ (onclick ,(client (set! points 0) (render!)))) "Reset")))))

(serve app)
```

The optional first `import` form adds browser-compatible Scheme libraries
to the module's existing imports of `(scheme base)`, `(ocotillo javascript)`
and `(ocotillo futures)`. It is independent of the server imports. Use
distinct names for local definitions, services and element IDs. Keep
request-specific values in SXML text or data attributes.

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
