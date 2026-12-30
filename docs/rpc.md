# Calling Scheme services

Run `uv run ocotillo examples/greeting.scm`, open
[the greeting page](http://127.0.0.1:8000/) and enter a name.
The click handler awaits a Scheme procedure. Roadrunner sends the arguments
to the server and returns the result to the browser.

## Declare an application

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

`define-app` creates a new application with its own lexical scope and routes.
Here `define-service` registers `POST /_rpc/greet` and `define-page` registers
`GET /`. Ordinary `define` bindings remain private. Two applications can use
the same service name and URL independently. Include ordinary route expressions
such as `(get "/health" handler)` in the same body. Routes retain declaration
order, so put catch-all routes last. Starting the server remains explicit.

**Declaring a service inside an application makes it public.** Service names
begin with an ASCII letter or underscore and continue with those characters,
digits or hyphens. The server dispatches only registered procedures.

## Service forms

Run `uv run roadrunner dev examples/forms.scm` and open
[the newsletter demo](http://127.0.0.1:8000/). Try submitting a name
without an @ sign. Correct the address, then submit twice. Try the same
steps with JavaScript disabled.

```scheme
(define-app app
  (define-service (subscribe email)
    (if (and (string? email) (memv #\@ (string->list email)))
        (string-append "Thanks, " email "!")
        (invalid 'email "Include an @ sign.")))

  (define-page (index)
    `(html
       (body
         (form (@ (action ,subscribe))
           (label "Email " (input (@ (name "email") (required "required"))))
           (button "Subscribe"))))))
```

In SXML, `@` groups HTML attributes. The surrounding backquote lets
`,subscribe` insert the service value into the HTML `action` attribute.
Roadrunner adds the POST method and a status output. The service receives
the field named `email` as a string. With multiple arguments the names
determine the order. A string result becomes the confirmation message.
Other results display “Submitted.” Return `(invalid 'email message)` to
mark the field and show a public error. Unexpected exceptions stay private.

The page accepts a URL-encoded POST at its own URL. With JavaScript off,
the server renders the page again, including feedback and submitted text
fields. Passwords are never restored automatically. This is a POST response,
so a manual refresh can prompt for resubmission. With JavaScript on, the
browser sends the same POST in the background. It disables submit buttons,
announces progress and ignores stale feedback if the user types during a
request. A failed connection never triggers an automatic retry.

Style the form using `[aria-busy=true]`, its fields using `[aria-invalid=true]`
and its status using `form[data-rr-state=invalid] output`. The states are
`idle`, `pending`, `invalid`, `success` and `error`. No Reactive dependency
or separate client code is required.

Use a direct service reference in a literal page form. Leave `method`,
`enctype` and `onsubmit` to Roadrunner. Each parameter requires exactly
one submitted string. Blank strings are valid. Missing, extra or repeated
fields are rejected. File uploads and multi-select values are unsupported.
The hidden field `__rr_action` is reserved. Conventional forms with URL
strings keep their ordinary behavior.

The server requires a matching Origin header for form submissions and only
accepts actions declared on that page. The service also has its normal
public JSON endpoint. Apply application authorization inside the service.

## Issue tracker

From the repository root, run `uv run --extra reactive roadrunner dev examples/issues/app.scm`
and open [Flight](http://127.0.0.1:8000/). Switch between active and closed counts to see [reactive styling](styling.md#live-custom-properties).
Create an issue, change its priority, then filter the list. The filters live
in the URL. Try opening an issue in two tabs. After one tab saves, a write
with the older revision fails. Reload the older tab to see the new version.

The tracker creates `roadrunner-issues.sqlite3` in the server's working
directory. A build includes the stylesheet and browser modules. The database
stays separate. This is a shared local demo with no accounts or permissions.

### Layouts and navigation

A layout is an ordinary Scheme procedure. Pass the changing template as
its last argument so Roadrunner can discover forms and event handlers.

```scheme
(define (layout name content)
  `(html (head (title ,name))
         (body (header (a (@ (href ,(url-for index))) "Flight"))
               ,content)))

(define-page (create) "/new"
  (layout "New issue"
    `(main
       (h1 "New issue")
       (form (@ (action ,create-issue))
         (label "Title" (input (@ (name "title"))))
         ,(feedback 'title)
         (button "Create issue")))))
```

A literal `main` on a server-rendered page enables enhanced navigation.
For ordinary same-origin links between compatible pages, Roadrunner replaces
the main region, updates the document title, moves focus and supports Back
and Forward. The header and other shared elements stay mounted. The browser
loads a fresh document if the surrounding markup differs or either page
includes additional scripts. Modified clicks,
fragment links and downloads retain browser behavior. All routes also work
as direct requests. A page may return an explicit response such as
`(sxml-response missing-page 404)`.

### Reactive layouts

Run `uv run --extra reactive roadrunner dev examples/navigation.scm`. Click both counters, open Notes, type a draft and use
Back and Forward. The shared counter keeps its value. Each page visit gets
a fresh counter and the draft starts empty.

```scheme
;; Inside define-app, with counter declared by define-client.
(define (layout title content)
  `(html
     (head (title ,title))
     (body
       (header ,(counter "Shared")
               (a (@ (href ,(url-for index))) "Home")
               (a (@ (href ,(url-for notes))) "Notes"))
       ,content)))

(define-page (index)
  (layout "Home" `(main (h1 "Home") ,(counter "Home"))))

(define-page (notes)
  (layout "Notes" `(main (h1 "Notes") ,(counter "Notes"))))
```

Put shared components outside `main` and page-specific components inside.
Define the layout procedure inside `define-app` so the compiler can discover
its literal component calls. A retained component keeps its DOM nodes,
subscriptions and local state. Its mount hook runs only on the first visit.
Keep references to page-specific elements inside page-specific components.

Roadrunner compares the original server markup outside `main` with the
destination, including component identities and inputs. Changes made in
the browser to a shared counter do not affect that comparison. On a match,
Roadrunner loads the destination module, runs outgoing component cleanup,
replaces `main` and hydrates the new views. A different layout or changed
shared inputs cause a regular page load. Page-level client setup, event
handlers or reactive bindings outside component lifetimes also use a full
load. Handlers inside components are supported.

### Redirects and field feedback

A service can return `(invalid 'title "Please enter a title.")`. Place
`,(feedback 'title)` next to the input to show the message there. Other
messages use the default form output. Native validation responses restore
text fields and single selects whose options have explicit values.

After inserting a row, return `(redirect (url-for issue id))` with the
new ID as a string. A native POST gets a 303 followed by a GET. An enhanced
submission visits the same destination without repeating the write. A direct
JSON service call receives the URL as a string. Destinations must be
root-relative local URLs, such as `/issues/12`.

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

Write `(onclick ,(lambda (event) ...))` in a quasiquoted page. Roadrunner
compiles the lambda for the browser. Other unquotes such as
`,(request-query-param request "name")` in a text node run per request.
Use `client` with an input list when a handler needs server values.
Existing `action` handlers still work.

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

## Reactive DOM bindings

Run the greeting with the Reactive extra.

```sh
uv run --extra reactive roadrunner dev examples/reactive.scm
```

Open [the greeting](http://localhost:8000). Edit the name, toggle Exclaim,
then try Reset and Undo. Send calls a Scheme service and adds its response
to the list. Add a note, send another greeting and click Reverse. The note
follows its reply, even when both greetings have the same text. Each tab
keeps its own history.

Put state and the view that reads it in the same component.

```scheme
(define-client (greeting)
  (define-reactive name "Visitor")
  `(div
     (label "Name " (input (@ (value ,(bind name)))))
     (p "Hello, " ,name ".")))

(define-page (index)
  `(html (body ,(greeting))))
```

| Client view | Browser behavior |
| --- | --- |
| `(value ,(bind name))` | Send edits back to the variable and reflect changes in the field |
| `(checked ,(bind selected?))` | Synchronize a checkbox in both directions |
| `,message` | Render text, a number, an SXML element or a list of siblings |
| `(disabled ,busy?)` | Update a property when its value changes |

The final expression runs again when reactive values it reads change.
Use ordinary Scheme to decide which nodes to render.

```scheme
,(if (pair? replies)
     `(section
        (h2 "Server replies")
        (ul ,@(map reply-row replies)))
     '())
```

An empty list clears the region. A direct `map` result renders siblings.
Strings become text nodes, even if they contain markup. A template element
marks the insertion point. Elements with the same tag match by position
unless you give them a key.

### Keyed rows

Each reply pairs a permanent ID with the returned string. In the client
setup, `reply-row` uses that ID to keep an input attached to its reply.

```scheme
(define (reply-row reply)
  `(li (@ (key ,(car reply)))
     ,(car (cdr reply))
     (input (@ (aria-label "Note") (placeholder "Local note")))))
```

Use a string or exact integer unique among siblings. Duplicate keys raise
an error. The renderer consumes the key without adding an HTML attribute.
When a keyed row moves, its controls retain local edits, focus and selection.
Changing a node's key or tag replaces it. Removing a row discards its local
note. Use reactive state for data that should survive removal and undo.

### Handlers and cleanup

Dynamic SXML uses the subset of HTML supported by `(reactive dom)`.
For example, a button can take a browser procedure as its click handler.

```scheme
(button (@ (onclick ,(lambda (event) (set! replies '()))))
  "Clear replies")
```

Use a named procedure such as `(onclick ,send!)` for a longer handler.
A `ref` procedure receives the node during setup. Reusing the same procedure
keeps its registered bindings. Changing the procedure releases its previous
bindings. Removal disposes listeners and registered watchers for that
subtree. Unsupported tags and attributes raise an error.

These forms require a literal page template. The compiler imports the DOM
helpers only for pages that use them. The browser tracks reactive reads in the final expression. Never send private data to a client based on a display condition.

## Reusable client components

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

### Server rendering and hydration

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

### Component lifetimes and error boundaries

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

### Diagnosing hydration

In `roadrunner dev`, a panel shows the first difference between the
initial HTML and the browser render. It identifies the enclosing page
mount and the Scheme declaration when available. Nested differences
are attributed to that mount. The comparison ignores comment anchors,
adjacent text-node splits and value attributes. A region containing
early form edits skips comparison because replaying them can legitimately
change the view. Production modules omit the inspector.

### Passing server values to the browser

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
with `client`. Inputs replace inline `(server ...)` escapes. A named view
receives inputs through its parameters.

Inputs are snapshots. Clicking a button reuses the values from page
rendering. Use a service to fetch fresh data. Inputs use the service
value codec and travel in HTML attributes visible to the recipient.
Pass only data the viewer may read. The compiled module is shared across
requests.

### Preserving state in lists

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

## Reactive service calls

Run `uv run --extra reactive roadrunner dev examples/search.scm` and type a city prefix.
The page starts a search on the first render and after every edit.

```scheme
(define-client (city-search)
  (import (reactive resource))
  (define-reactive query "")
  (define-resource results (search query))
  `(div
     (input (@ (value ,(bind query))))
     (output
       ,(cond ((loading? results) "Searching…")
              ((failed? results) "Search failed")
              ((eq? (resource-status results) 'cancelled) "Cancelled")
              (else (resource-value results))))))
```

A resource observes the inputs read while creating the future. Here,
`query` is read before the request starts. Inputs read only inside a
later asynchronous callback are outside that dependency set.

Roadrunner adds each mounted component's leading imports to the shared
page module. Use distinct import names or prefixes to avoid collisions.

Use `refresh!` to retry and `cancel!` to stop the current request. The next
input change starts another. The last successful result stays available
during loading and errors. Read `resource-error` for the failure reason.
Removing a component disposes its resources. `dispose-resource!` does the
same for a manually managed resource.

When the browser imports `(reactive resource)`, Roadrunner's generated
service procedures register a Fetch abort controller with the current
loader. Superseded requests cannot publish late results. Cancelling a
request cannot undo a server action that has already started. Use resources
for reads and explicit event handlers for writes.

## Reactive mutations

Import `(reactive resource)` in the component. Define a callable write
around a service procedure and optionally refresh a resource on success.

```scheme
(define-resource tasks (load-tasks))
(define-mutation add-task create-task (invalidate tasks))
```

```scheme
(button (@ (disabled ,(pending? add-task))
           (onclick ,(lambda (event) (add-task title))))
  "Add")
```

Use `failed?`, `mutation-error` and `mutation-value` to inspect the result.
`retry!` repeats the failed call. Ordinary writes reject concurrent
submissions. For optimistic changes, supply `(optimistic preview!)` before
`(invalidate tasks)`. The preview receives the same arguments as the write
and returns a procedure to roll back the change if the write fails.
Retry only when repeating a server action is safe.

The task board uses snapshot mode instead. Its UI already shows local edits.

```scheme
(define-mutation save save-board (snapshot initial))
(watch tasks save)
```

The mutation submits the last acknowledged value and the latest local
value together. The service returns true on success and false on conflict.
Observe `(mutation-status save)` for pending, ready, failed or conflict.
A conflict stops further saves until the board is reloaded.

## Task board

Run `uv run --extra reactive roadrunner dev examples/tasks.scm` in a writable directory.
Open [the board](http://localhost:8000) and add two tasks. Try Open only,
Oldest first, Undo and Redo. Edits to tasks enter undo history. The draft,
filters and save status use `define-transient` and stay out of history.

The page reads SQLite once and passes the rows to `(board initial)`.
Retry loading requests the page again if the initial read fails.
Edits appear immediately. While one
write is pending the browser keeps the latest local snapshot for the next
save. Wait for Saved before closing the tab. Retry save resends local edits
after a transport error. The server compares the previously loaded snapshot
with the current one in SQLite. If another tab has changed it, a conflict
message asks you to reload. Reloading discards unsaved local changes.

This local demo shares one board across all visitors without authentication.
It creates `roadrunner-tasks.sqlite3` in the server's working directory on
the first request. The server accepts up to 200 tasks with titles of 1 to
120 characters. Each task is a vector of ID, title and completion flag.
The service receives a Scheme list of task vectors. JSON encoding for
SQLite stays on the server.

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
