# Search and save

A search box can have several requests in flight. Use `define-resource` to keep the results in sync with what the reader typed.

Run `uv run --extra reactive roadrunner dev examples/search.scm` and type a city prefix.
The page starts a search on the first render and after every edit.

```scheme
(define-client (city-search)
  (import (reactive resource))
  (define-reactive query "")
  ;; Editing query starts a new request and cancels the previous one.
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
Oldest first, Undo and Redo. Only changes to the task list use
[`undoable`](reactive.md#undo-and-redo). Typing a draft or changing a
filter leaves both undo and redo available.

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
