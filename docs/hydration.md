# Server rendering and hydration

Try `uv run --extra reactive roadrunner dev examples/components.scm`. Disable JavaScript
and reload. The counters and their initial values are already in the HTML.
Enable JavaScript and reload to edit, lock and reorder them.

For each named or inline view, Roadrunner uses the request's inputs to
compute an initial snapshot. The browser runs the component setup once,
attaches listeners and watches, and reuses matching elements in document
order. Keys take over for subsequent moves. If you type before the module
arrives, `bind` copies those edits into state after the watches are ready.
The browser keeps focus and selection on matching controls. Early button
clicks are not replayed.

Ocotillo compiles each view for Python and JavaScript. The server program
has its own scope. Only the declared inputs cross into it from the page.
Local macros, helper procedures and imports shared by both targets work
in the initial render. A local variable holds each initial reactive value.
Computed expressions run when read. The browser owns subscriptions, event
handlers, DOM refs and undo history.

Keep rendering and initialization pure. They can run on both targets.
A browser-only dependency discovered during rendering defers the enclosing
mount, including its nested views, to the browser. If a library is only
available on JavaScript, mark its component `(browser-only)` immediately
after the import. Standalone browser modules and page setup stay in the browser.

A resource initially renders its loading branch. The browser starts the
request once it takes over. To show fetched data immediately, read it in
the page and pass it as an argument, as in `examples/tasks.scm`.
Put DOM effects in a `ref` callback. Mark a view explicitly with
`(browser-only)` when even a partial first render would be misleading.

```scheme
(define-client (location-label)
  (browser-only)
  (define location (js-global "location"))
  `(p ,location.host))
```

For an inline view, write `(client () (browser-only) ...)`. Keep the
generated `rr:start` comments and template markers intact when serving
HTML through a minifier. They delimit each view's siblings.

## Diagnosing hydration

In `roadrunner dev`, a panel shows the first difference between the
initial HTML and the browser render. It identifies the enclosing page
mount and the Scheme declaration when available. Nested differences
are attributed to that mount. The comparison ignores comment anchors,
adjacent text-node splits and value attributes. A region containing
early form edits skips comparison because replaying them can legitimately
change the view. Production modules omit the inspector.
