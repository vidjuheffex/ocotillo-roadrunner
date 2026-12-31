# Testing and releases

Use uv, Make and Python 3.12–3.15. From a checkout run
`uv sync --locked`. The library is discovered through the
`ocotillo.library_sources` entry point. No extra search path is required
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
Run the preview on a clean, synchronized main branch after CI passes.
Check the proposed version and notes before running the final command.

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
`reactive` extra pins `ocotillo-reactive==0.9.0`.

For the [reactive greeting](reactive.md), install Chromium
as above. Run the browser tests with the published package.

```sh
uv run --locked --extra reactive --with playwright python tests/browser.py --reactive
```

To test changes in a sibling Reactive checkout, run `make reactive-dev` and
use `uv run --no-sync --with playwright python tests/browser.py --reactive`.

The browser check includes Flight’s scoped styles and CSS variable cleanup.
It also covers text escaping, two-way form state, undo,
service replies, conditional SXML, keyed reordering, focus, text selection, detached node
cleanup, [component lifetimes](components.md), tab isolation,
[resource cancellation](resources.md) and optimistic
[task board](resources.md#task-board) writes against a temporary database.

## Changing the renderer

Roadrunner renders the initial HTML in `snapshot.sld`. Reactive DOM takes
over the nodes, keyed children and cleanup callbacks in the browser.
When adding a tag or attribute, check both renderers' allowlists. Changes
to hydration markers also affect the development inspector in `dev.js`.
Run `tests/hydration.scm` and `tests/lifecycle.scm` through the browser checks above.

## Changing the manual

Edit `examples/overview.scm` for the overview. Edit `examples/quickstart.scm` to change both the running demo and the
printed example. Keep the README snippet in sync. Run `make docs` to
export the demo, regenerate signatures and check links. Assign new
`(roadrunner)` exports to a group in `web/manual.py`.
