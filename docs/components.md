# Client components

Each call to a `define-client` view creates a fresh instance. Two counters can share the same code and keep separate scores.

Try `uv run --extra reactive roadrunner dev examples/clicks.scm`. Open
[the page](http://localhost:8000) and click each counter independently.

```scheme
(import (scheme base) (roadrunner))

(define-app app
  (define-client (counter)
    (define-reactive count 0)
    `(button (@ (onclick ,(lambda (e) (set! count (+ count 1)))))
       ,count))

  (define-page (index)
    `(html
       (head (title "Clicks"))
       (body
         (h1 "Independent counters")
         ,(counter)
         ,(counter)
         ;; A one-off view can live directly in the page.
         ,(client
            (define-reactive visible? #f)
            `(button (@ (onclick ,(lambda (e) (set! visible? (not visible?)))))
               ,(if visible? "Hide" "Show")))))))

(serve app)
```

Use `define-client` inside `define-app` for a named view or put
`,(client ...)` directly in the page for a one-off view. Both forms
load `(reactive)` and `(reactive dom)` automatically. Setup runs once
per mount. The last expression runs again when a reactive value it
reads changes. Keep side effects in setup or event callbacks. A lambda
receives the browser event. Use `bind` for two-way input synchronization.

## Passing server values to the browser

Run `uv run roadrunner dev examples/props.scm` and open
[the greeting](http://localhost:8000/?name=Jason).

```scheme
(define-client (greeting who)
  `(p "Hello, " ,who))

(define-page (index request)
  (let ((name (or (request-query-param request "name") "Visitor")))
    `(html
       (body
         ,(greeting name)
         ,(client (name)
            (define-reactive who name)
            `(input (@ (value ,(bind who)))))))))
```

The server evaluates the arguments to `greeting` and the inputs listed
after `client` while rendering the page. The browser runs the body.
Use `let` or `let*` around a template to share a value between views.

- `(client (name age) ...)` keeps both server names in the browser.
- `(client ((who name) (age (+ years 1))) ...)` binds the server values
  to the browser names `who` and `age`. Like `let`, each expression uses
  the surrounding server scope.
- `(client () (start!) (render!))` takes no inputs. Use `()` when a
  leading call could look like an input list. A single expression such
  as `(client (start!))` always runs in the browser. Bodies starting with
  an import or definition can still omit the empty list.

The same input syntax works for page setup and event handlers written
with `client`. A named view
receives inputs through its parameters.

Inputs are snapshots. Clicking a button reuses the values from page
rendering. Use a service to fetch fresh data. Inputs use the service
value codec and travel in HTML attributes visible to the recipient.
Pass only data the viewer may read. The compiled module is shared across
requests.

## Preserving state in lists

For a changing list, run `uv run --extra reactive roadrunner dev examples/components.scm`.
Rename North, click + and toggle Lock. Reverse the counters and the edited
name, lock and count follow that instance.

A direct call runs again whenever its enclosing expression reevaluates.
For a changing list, give each instance a stable string or integer key.

```scheme
(define-reactive names '("North" "South"))
(define (row name) (keyed name (counter name)))
```

Use `,@(map row names)` inside the client view. The first argument
to `keyed` identifies the instance among siblings. The second is an ordinary
procedure call. Its arguments initialize the instance on insertion.
`(component name counter name)` remains available as the lower-level form. Use a
getter inside the component's reactive expressions for changing inputs.
Changing the key or procedure creates a fresh instance. Removal stops
registered watchers and listeners, including those for nested children.

## Component lifetimes and error boundaries

Run `uv run --extra reactive roadrunner dev examples/lifecycle.scm`. Click Count, then
Fail. Retry starts a new panel. The counter keeps its value. The activity
log records one start and one stop for each completed lifetime.

```scheme
(define-client (panel title)
  (define-reactive broken? #f)
  (on-mount (set! activity.textContent "Running"))
  (on-dispose (set! activity.textContent "Stopped"))
  (if broken?
      (error "Panel unavailable")
      `(button (@ (onclick ,(lambda (e) (set! broken? #t)))) ,title)))

(define-page (index)
  `(html (body
           (output (@ (id "activity")) "")
           ,(boundary (lambda (reason) '(p "Panel unavailable"))
                      (panel "Fail")))))
```

Put the hooks in component setup, before the final view expression.
`on-mount` queues its body for the next browser microtask, after the nodes
are in place and early form edits have been applied. It skips a view
removed before that point. Use `on-dispose` to release timers or other
resources. Cleanup can also run for an abandoned render, so check that
the resource was created first. A keyed move preserves the lifetime.
Removing a component or replacing it with a fallback ends it. Closing a
tab does not guarantee disposal. Neither hook runs on the server.

In a page template, wrap a named component call in `boundary`. Inside
a client view the protected expression can also be a keyed call or SXML.
The fallback receives the raised condition. Return a safe message to
visitors. A failed fallback passes the error to the enclosing boundary.
Each page mount also gets a default browser fallback. The server omits
the initial HTML for a mount that fails without an explicit fallback.

A boundary catches setup, rendering and synchronous mount-hook failures.
Event callbacks and asynchronous work run separately. Use `guard` around
`await`, or use the failure state of a resource or mutation. To retry a
failed view, change parent state to create a fresh boundary as in the demo.

[See how the browser takes over the initial HTML](hydration.md).
