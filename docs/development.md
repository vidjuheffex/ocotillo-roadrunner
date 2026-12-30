# Testing and releases

Use uv, Make and Python 3.12–3.14. From a checkout run
`uv sync --locked`. The library is discovered through the
`ocotillo.library_sources` entry point; no extra search path is required
in a consumer project.

| Command | Result |
| --- | --- |
| `make test` | Ruff and HTTP integration tests |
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

To check whether the JavaScript target can import the same public Reactive
library as Python, run this optional probe with Node installed.

```sh
uv run --locked --with ocotillo-reactive==0.6.13 python tools/check-reactive.py
```

With Ocotillo 0.16.5 the Python test passes. JavaScript compilation stops
while importing `(srfi 211 identifier-syntax)` from `(reactive core)`.
The probe exercises variable reads and assignments, a computed binding,
watch notifications, undo and watcher disposal. It is separate from
`make check` because Reactive browser support is pending upstream.
Roadrunner has no runtime dependency on Reactive.
