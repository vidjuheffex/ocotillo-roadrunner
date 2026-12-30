# Changelog

## Unreleased

### Added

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
- Require ocotillo-scheme 0.16.5 or newer and encode browser RPC arguments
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
