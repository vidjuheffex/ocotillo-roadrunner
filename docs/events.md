# Handle a click

Write `(onclick ,(lambda (event) ...))` in a quasiquoted page. Roadrunner
compiles the lambda for the browser. Other unquotes such as
`,(request-query-param request "name")` in a text node run per request.
Use [client inputs](components.md#passing-server-values-to-the-browser) for server values.

```scheme
(define-page (index)
  `(html
     (body
       (button (@ (onclick ,(lambda (event)
                              (set! reply.textContent "Hello!"))))
         "Say hello")
       (output (@ (id "reply")) " "))))
```

## What the handler can see

- The lambda receives the native event. A literal ID such as `(id "name")`
  makes the element available as `name`, including `name.value`. Choose
  unique Scheme identifiers distinct from services, imported procedures
  and the reserved `document` and `event` names.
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
    ;; Each tab runs this setup once. Both buttons share its points variable.
    (client
      (import (scheme char))
      (define points 0)
      (define (render!)
        (set! score.textContent
              (string-append (string-upcase "score") " " (number->string points))))
      ;; Draw the initial value before the user clicks either button.
      (render!))
    `(html
       (head (title "Score"))
       (body
         ;; The literal ID gives render! its browser reference to this element.
         (output (@ (id "score")) "0")
         (button (@ (onclick ,(lambda (event) (set! points (+ points 1)) (render!)))) "Add")
         (button (@ (onclick ,(lambda (event) (set! points 0) (render!)))) "Reset")))))

(serve app)
```

The optional first `import` form adds browser-compatible Scheme libraries
to the module's existing imports of `(scheme base)`, `(ocotillo javascript)`
and `(ocotillo futures)`. It is independent of the server imports. Use
distinct names for local definitions, services and element IDs. Keep
request-specific values in SXML text or data attributes.

[Let the label update itself with reactive state](reactive.md).
