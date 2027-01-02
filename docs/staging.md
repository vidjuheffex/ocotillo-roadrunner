# Browser modules

For a button inside a page, start with [a click handler](events.md).
Use `client-module` when the browser program needs its own URL and imports.

Run `uv run ocotillo examples/counter.scm` and open
[the counter](http://127.0.0.1:8000/?label=Total). Each click updates the
button in the browser. Reloading starts a new count.

## Declare a program at startup

Import `(scheme base)` and `(roadrunner)` on the server. The following
declaration creates a module value you can use both in a route list and
in SXML.

```scheme
(define welcome
  (client-module "/welcome.mjs"
    (import (scheme base) (ocotillo javascript))
    (define doc (js-global "document"))
    ;; The build fingerprints the script URL. Select it by its data instead.
    (define script (.querySelector doc "script[data-initial]"))
    (define target (.getElementById doc "message"))
    (set! target.textContent (.getAttribute script "data-initial"))))

(serve
  (make-app
    (client-route welcome)
    (get "/" (lambda (request)
      (sxml-response
        `(html (body
           (p (@ (id "message")))
           ,(client-script welcome
              (or (request-query-param request "name") "Welcome")))))))))
```

The path expression runs on the server. The macro quotes the remaining
forms, writes them as Scheme source and passes the independent program to
Ocotillo's public JavaScript compiler. Define modules outside handlers.
When running from source, each declaration compiles once at startup,
even if several pages use it. A [production build](deployment.md) compiles
the module ahead of time. The GET route reuses the resulting UTF-8 JavaScript response.
Use literal root-relative paths such as `/client/counter.mjs` with simple
ASCII segments. Keep document base URLs same-origin.

Server lexical bindings are unavailable in the browser. An unresolved
name fails at startup with the URL and compiler diagnostic. A name imported
by the browser resolves there independently. Never put secrets in browser
forms or shared code. Anyone can download the module.

## Transfer initial text

The optional second argument to `client-script` is a string. The SXML
serializer quotes it in a data attribute. Read it with `getAttribute`
and use a text sink such as `textContent`. Avoid evaluating the value or
assigning it to `innerHTML`. For structured data, pass serialized JSON
text and parse it explicitly. HTML parsing normalizes line endings.
Module scripts run after parsing and a given module URL executes once per
document. Use distinct selectors when loading several modules.

## Share a library

Save this as `lib/shared.sld`.

```scheme
(define-library (shared)
  (export greeting)
  (import (scheme base))
  (begin
    (define (greeting name)
      (string-append
        (cond-expand (python "server ") (javascript "browser "))
        name))))
```

Run the server with `ocotillo --library-path lib app.scm` and add
`(shared)` to its imports. For the browser, use the procedure underlying
the macro to supply search roots after the list of program datums.

```scheme
(define hello
  (compile-client-module "/hello.mjs"
    '((import (scheme base) (shared) (ocotillo javascript))
      (define console (js-global "console"))
      (.log console (greeting "world")))
    "lib"))
```

Only supply trusted forms and library paths. The targets initialize their
own library state. Use portable Scheme or select target-specific code
with `cond-expand`. The counter uses the standard Scheme procedure
`(number->string count)` to render the count in the browser.

## How page dependencies are discovered

Roadrunner scans browser expressions before Ocotillo expands macros. It uses
these references to select component helpers, service proxies, element IDs
and named styles. For example, a quoted `'save` and the parameter in
`(lambda (save) save)` do not require a service named `save`. An unquoted
call to `(save)` inside an SXML template does.

The scan understands common Scheme bindings such as `lambda`, `define` and
the `let` family. Custom macros can introduce bindings or references that
are invisible until expansion. Keep those dependencies explicit in the
source. Full macro-aware discovery would require binding information from
Ocotillo after expansion.

## Deploy

Install Roadrunner with Ocotillo 0.17.3 or later. Use a
[production build](deployment.md) or supply the Scheme libraries needed
when starting from source. Allow external module
scripts from your origin and serve any explicit native imports separately.
Ocotillo includes the runtime features used by the program. Browsers need
ES module support. No Node server, Python browser runtime or interpreter
is required. See [Calling Scheme services](rpc.md) for browser-to-server calls.
