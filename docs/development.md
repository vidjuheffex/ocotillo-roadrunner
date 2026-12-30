# Testing and releases

Use uv, Make and Python 3.12–3.14. From a checkout run
`uv sync --locked`. The library is discovered through the
`ocotillo.library_sources` entry point; no extra search path is required
in a consumer project.

| Command | Result |
| --- | --- |
| `make test` | Ruff and HTTP integration tests |
| `make reactive-dev` | Install the sibling Reactive checkout in editable mode |
| `make demo` | Start the Scheme example on loopback |
| `make reference` | Generate the API from Scheme exports and Scribble comments |
| `make docs` | Strict MkDocs build in `web/dist` |
| `make docs-serve` | Preview the manual locally |
| `make dist` | Build the source archive and wheel |
| `make check-wheel` | Install the wheel outside the checkout and run HTTP tests |
| `make check` | Run tests, docs build and installed-wheel checks |

Document public Scheme bindings in `;;>` Scribble comments immediately
before definitions. The reference is regenerated with `ocotillo docs`,
not edited by hand. Use manual guides for examples and architectural
boundaries.

## Configure publishing once

Select GitHub Actions as the repository's Pages source in
[Settings → Pages](https://github.com/vidjuheffex/ocotillo-roadrunner/settings/pages).
The CI workflow builds the site on pull requests and deploys only after
successful checks on main. No PyPI release is needed for documentation changes.

Create the repository's `pypi` environment with appropriate protections.
Before the first tag, register a pending trusted publisher in
[PyPI publishing settings](https://pypi.org/manage/account/publishing/).

| Field | Value |
| --- | --- |
| PyPI project | `ocotillo-roadrunner` |
| Owner | `vidjuheffex` |
| Repository | `ocotillo-roadrunner` |
| Workflow | `release.yml` |
| Environment | `pypi` |

No long-lived PyPI token is needed. Configure these settings before pushing a release tag.

## Preview and release

Keep a nonempty `## Unreleased` section in
[CHANGELOG.md](https://github.com/vidjuheffex/ocotillo-roadrunner/blob/main/CHANGELOG.md).
The unpublished version is 0.0.0, so the first minor release will be 0.1.0.

From a clean, synchronized main branch with passing CI:

```sh
git switch main
git pull --ff-only
make release-minor ARGS=--dry-run
make release-minor
```

The preview does not change files or refs. The release command updates the
version and lockfile, moves the Unreleased notes into a dated version
section, commits, creates an annotated tag and pushes both refs atomically.
`ARGS=--no-push` creates local refs only. Later releases use
`make release-patch`, `make release-minor` or `make release-major`.

The tag workflow checks the tag and notes, runs tests and the strict docs
build, builds and tests the installed wheel, creates a GitHub Release with
the artifacts, then publishes those same artifacts to PyPI using trusted
publishing. Retry a failed publish job to reuse the built distributions.

## Browser checks

Install Node for the module tests in `make test`. CI also runs the following
against a real loopback server. The script reports cold application startup,
module size and elapsed time for 100 in-process GETs. It also builds the
greeting example, measures launch through the first HTTP response and
exercises the packaged RPC client in Chromium. These measurements
are informational.

```sh
uv run --locked --with playwright playwright install chromium
uv run --locked --with playwright python tests/browser.py
```

## Reactive compatibility probe

With Node installed, run the same Reactive program on Python and JavaScript.

```sh
uv run --locked --extra reactive python tools/check-reactive.py
```

Ocotillo 0.16.6 supports the identifier macros and mutable library variables
used by Reactive. The probe checks reads, assignments, computed values,
watch notifications, undo and watcher disposal. The optional
`reactive` extra pins `ocotillo-reactive==0.7.0`.

For the [reactive greeting](rpc.md#reactive-dom-bindings), install Chromium
as above. Run the browser tests with the published package.

```sh
uv run --locked --extra reactive --with playwright python tests/browser.py --reactive
```

To test changes in a sibling Reactive checkout, run `make reactive-dev` and
use `uv run --no-sync --with playwright python tests/browser.py --reactive`.

The browser check includes Flight’s scoped styles and CSS variable cleanup.
It also covers text escaping, two-way form state, undo,
service replies, conditional SXML, keyed reordering, focus, text selection, detached node
cleanup, [component lifetimes](rpc.md#reusable-client-components), tab isolation,
[resource cancellation](rpc.md#reactive-service-calls) and optimistic
[task board](rpc.md#task-board) writes against a temporary database.

## Component architecture audit

The lifecycle demo exercises the division of responsibilities across the
three local projects. Run the Chromium checks above. The published extra alone lacks the DOM changes.

| Owner | Responsibility | Implementation |
| --- | --- | --- |
| Ocotillo | Compile both targets and implement Scheme control flow | The JavaScript target supplies `guard`, parameters, macros and the browser FFI. No compiler changes were needed. |
| Reactive core | Track dependencies, history and cleanup registration | The existing `on-dispose` parameter owns each subscription. |
| Reactive DOM | Own live nodes and nested effect lifetimes | `dom.sld` adopts nodes, reconciles keys, schedules mount callbacks and replaces failed subtrees. |
| Roadrunner | Stage page inputs, choose rendering targets and serve the first HTML | `roadrunner.sld` connects page calls to component scopes. `snapshot.sld` omits effects during the server render. |
| Roadrunner development server | Explain differences using application sources | `development.py` associates a generated mount with its declaration. `dev.js` compares the DOM around hydration. |

### Development reload

Each compiled module has its own Scheme runtime. The development server
wraps staged declarations with the macro in `reload.sld`. It combines a
fingerprint of the declaration, the enclosing procedure, Reactive DOM's
`component-path` and the encoded initial value to identify compatible state.
Each live binding registers a getter and unregisters it on disposal.

The new module calls `__rrBegin` before looking up page elements. At that
point `dev.js` reads the old getters, runs cleanup and replaces the document
contents. The new cells decode values through the wire codec. Unclaimed
snapshots expire when the module finishes. Production skips instrumentation.

### Decisions and remaining coupling

- Keep one cleanup registry. Roadrunner lowers the component setup form
  `(on-dispose body ...)` to Reactive's existing registration API. The
  zero-argument parameter accessor still works for lower-level callers.
- The browser owns the lifetime of a component. Only the DOM renderer
  knows whether reconciliation moved, removed or replaced a keyed instance.
  A failed render must release pending effects before installing the fallback.
- Keep service execution and subscriptions out of initial HTML generation.
  Server bindings use ordinary Scheme and the same compiler. They do not
  implement a second reactive graph.
- The server and browser currently maintain separate SXML allowlists.
  Changes to supported tags or attributes need tests on both paths.
  Sharing that vocabulary is a candidate for a small portable Reactive
  library once the DOM package is released.
- The hydration marker format and the dev inspector's knowledge of generated
  calls couple the two renderers to Roadrunner. Exercise `tests/hydration.scm`
  and `tests/lifecycle.scm` when changing those interfaces. If Ocotillo
  exposes richer source locations, prefer them to locating generated forms
  by their syntax.
