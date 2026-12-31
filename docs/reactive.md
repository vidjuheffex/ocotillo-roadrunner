# Reactive state

Read a variable in a view and Roadrunner tracks it. Write to it with `set!` and the browser updates the parts that read it.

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
| `(value ,name)` | Show changes to name without writing edits back to it |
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

## Keyed rows

Run the greeting with the Reactive extra.

```sh
uv run --extra reactive roadrunner dev examples/reactive.scm
```

Open [the greeting](http://localhost:8000). Edit the name, toggle Exclaim,
then try Reset and Undo. Send calls a Scheme service and adds its response
to the list. Add a note, send another greeting and click Reverse. The note
follows its reply, even when both greetings have the same text. Each tab
keeps its own history.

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

## Handlers and cleanup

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

[Give each copy of a view its own state](components.md).

## Undo and redo

Reactive 0.9 records only the changes you wrap in `undoable`. Ordinary
assignments and two-way input bindings leave both history stacks alone.

In the greeting example, Reset changes two fields. Wrap both assignments
in `undoable` so one click on Undo restores both. The inner `batch` delays
watchers until both values have changed.

```scheme
(define (reset! event)
  (undoable
    (batch
      (set! name "Visitor")
      (set! excited? #f))))
```

Call `(undo)` or `(redo)` in a click handler. For an asynchronous action,
wait for the reply first, then wrap the local change in `undoable`.
Undoing a local change cannot retract a request the server already received.

## Component forms

Use these inside a client view. Install the `reactive` extra for live state.

| Form | When to use it |
| --- | --- |
| `(define-reactive count 0)` | Update the label when a handler calls `(set! count …)`. |
| `(undoable (set! count 0))` | Record a reset as one undo step. |
| `(keyed id (row item))` | Keep [row state](components.md#preserving-state-in-lists) when the order changes. |
| `(on-mount body ...)` | Start an effect after the browser attaches the view. |
| `(on-dispose body ...)` | Stop it when the browser [removes the view](components.md#component-lifetimes-and-error-boundaries). |

For `define-resource` and `define-mutation`, see [Search and save](resources.md).
