# Changelog

## Unreleased

## 0.3.1 - 2027-01-02

- Require Ocotillo Scheme 0.17.3 or later to show Scheme source locations
  and error arguments in the development overlay on startup failures.

## 0.3.0 - 2026-12-31

### Breaking changes

- The reactive extra now requires Ocotillo Reactive 0.9.0. Replace
  `define-transient` with `define-reactive`. Wrap edits in `undoable`
  to record history. Use `batch` to defer watchers.

### Changed

- The greeting, search and task board examples now record undo steps
  explicitly. Editing a task draft or changing filters preserves redo.
- The manual opens with a complete client, page and service example.
  Guides are organized by task, with highlighted code and a grouped
  public API reference.

## 0.2.0 - 2026-12-30

### Added

- Read Markdown strings and local collections with the optional
  `(roadrunner content)` library. Export highlighted code as SXML.

- Render public GET routes with `roadrunner export`. Enumerate parameterized
  pages with `static-paths` and set a project prefix with `--base-path`.

## 0.1.0 - 2026-12-30

### Added

- Use Ocotillo CSS styles directly in class attributes, combine conditional
  classes and update custom properties with `css-vars`. Roadrunner bundles
  app-level styles automatically.

- Preserve shared reactive components during navigation and dispose views
  inside `main` on departure. Try `examples/navigation.scm`.

- Try a SQLite issue tracker with shared layouts, enhanced navigation,
  local service redirects and optional field feedback in `examples/issues/`.

- Submit HTML forms directly to Scheme services with native POST, optional
  asynchronous submission and field validation through `invalid`.

- Keep compatible reactive and transient values across development reloads,
  including keyed children. Reset individual bindings when initializers change.

- Recover failed components with `boundary`, register `on-mount` and
  `on-dispose` hooks, and inspect hydration mismatches in development.

- Compile component bodies with Ocotillo on both targets. Packaged builds
  include precompiled Python renderers for the initial HTML.
- Render supported client views in the initial HTML. Hydrate nested and
  keyed controls in place, including edits made before the module loads.
  Use `(browser-only)` to defer a view explicitly.

- Exchange lists, vectors and registered records directly through Scheme services.
- Use `action` in both SXML contexts, `keyed` for component calls and reactive
  mutations for the task board's serialized snapshot saves.
- Reload development pages after shared library changes and display browser
  and startup errors with Scheme form locations when available.
- Abort superseded service reads for Reactive resources. Try city search
  in `examples/search.scm` and a persistent task board in `examples/tasks.scm`.
- Compose independent client components with ordinary Scheme procedures.
  Try nested bindings and keyed counters in `examples/components.scm`.
- Support two-way form bindings, reactive SXML regions and cleanup of
  listeners and watchers when a region changes. Try keyed replies that
  preserve local notes on reorder, batched undo and server calls in
  `examples/reactive.scm` using the Reactive development checkout.
- Run a development server with source reload using `roadrunner dev`.
- Package precompiled Python, fingerprinted ES modules, declared static
  directories and a manifest with `roadrunner build`. Launch a relocated
  build with `roadrunner serve`.
- Accept routes directly in `make-app` while preserving list and body limit calls.
- Compile browser Scheme at startup with `client-module` and `compile-client-module`,
  serve ES modules with `client-route` and pass initial text via `client-script`.
- Expose fixed-arity Scheme services with `define-service` and `service-route`.
  Browser procedures from `service-module` or `(roadrunner rpc)` return futures.
- Register services and pages inside `define-app`. Stage SXML event handlers
  with `client` and bind literal element IDs and service references automatically.
- Infer page paths from names, make request bindings optional and generate
  links from page bindings with `url-for`.
- Add optional browser imports and per-document initialization with a
  page-level `client` clause. Event handlers share its definitions.
- Require ocotillo-scheme 0.16.6 or newer and encode browser RPC arguments
  with the JavaScript target's SRFI 180 JSON writer.
- Add `(roadrunner)` for Scheme-native HTTP routing, request accessors,
  response constructors and static files.
- Render SXML responses with the existing Ocotillo serializer.
- Serve ASGI applications using Uvicorn, with bounded request bodies and
  explicit HTTP boundary validation.
- Add installed-library discovery, examples and HTTP integration tests.
- Add a searchable Ocotillo-themed manual and generated Scribble API reference.
- Add standard Make targets, GitHub Pages deployment, and tag-driven GitHub
  Release and PyPI trusted publishing workflows.
