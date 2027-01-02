# Development server

Save a Scheme file to restart the server and refresh the page. Keep the
development server local.

```sh
uv run roadrunner dev app.scm
```

Open [127.0.0.1:8000](http://127.0.0.1:8000/). Use `--port 8011` to
override a loopback app’s port. If a restart fails, the browser shows
the error over the last working page. Fix the source and save again.

## What triggers a restart?

Roadrunner watches `.scm`, `.sld`, `.ss` and `pyproject.toml` files in the
entry directory, project and editable package library roots, and additional
client and server library directories. It skips hidden directories, build
outputs, Python caches and `node_modules`. Static files are read on request.
Restarting clears in-memory server state.

On loopback, Roadrunner reserves `/_rr/dev.js` and `/_rr/dev.json` for
reloads and diagnostics. For startup errors, the overlay shows Ocotillo's
Scheme error message, arguments and available source locations. The terminal
keeps the Python traceback. Errors in browser handlers and setup code point to
the corresponding Scheme form when possible. Repeated forms can share a
location. Library errors may point to generated JavaScript. Packaged builds
and ordinary `ocotillo` runs omit this tooling.

Pass `--library-path DIR` repeatedly to both `dev` and `build` for additional
server and browser libraries. Relative paths, including static directories,
are resolved from the working directory. Run both commands from the same
project directory.

## State-preserving reload

Run `uv run --extra reactive roadrunner dev examples/components.scm`. Rename North, increment it, then reverse the list. Change the
button's increment from 1 to 2 and save. The rows keep their order, names
and counts. The next click adds two. Edit the initial count instead and
only the counts reset.

Roadrunner fetches fresh HTML and waits for the new module to load before
disposing the old components. It remounts the page and restores compatible
`define-reactive` values before the first render.
Computed expressions, handlers and mount hooks run with the new code.
A changed initializer or a changed initial value from the server resets
that binding. Removing a binding for a successful reload discards its value.

Each tab keeps its own snapshot in memory for one swap. Repeated top-level
mounts of a component match by position. Use `keyed` for children that move.
Only declarations in staged page code with [wire-compatible values](rpc.md)
can be restored. Ordinary variables, undo history, in-flight requests and
unbound DOM edits start fresh. Pages without mounted components or with
additional scripts use a regular navigation. Refresh manually for a clean start.
