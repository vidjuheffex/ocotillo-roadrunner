<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/vidjuheffex/ocotillo-roadrunner/main/docs/assets/logo-dark.png">
    <img alt="Ocotillo" width="160" src="https://raw.githubusercontent.com/vidjuheffex/ocotillo-roadrunner/main/docs/assets/logo.png">
  </picture>
</p>

# Ocotillo Roadrunner

Roadrunner is a Scheme-native HTTP application framework for
[Ocotillo](https://github.com/vidjuheffex/ocotillo). It renders SXML on
the server and leaves browser JavaScript optional. Starlette handles HTTP
routing and static files; Uvicorn serves the application.

[Documentation](https://vidjuheffex.github.io/ocotillo-roadrunner/) ·
[Getting started](docs/getting-started.md) · [HTTP applications](docs/http.md) ·
[Scheme services](docs/rpc.md) · [Testing and releases](docs/development.md) · [Changelog](CHANGELOG.md) · [MIT](LICENSE)

## Run the demo

From this checkout with uv and Python 3.12–3.14:

```sh
make demo
```

Open http://127.0.0.1:8000. For a [browser Scheme example](docs/staging.md),
run `uv run ocotillo examples/counter.scm` instead. Try
`uv run ocotillo examples/greeting.scm` for an [application with a page,
a service and a browser event handler](docs/rpc.md).
Run `uv run roadrunner dev examples/forms.scm` to try a
[service form](docs/rpc.md#service-forms) with JavaScript on or off.

```scheme
(import (scheme base) (roadrunner))

(define app
  (make-app
    (get "/"
      (lambda (request)
        (sxml-response
          '(html (head (title "Roadrunner"))
                 (body (h1 "Hello from Scheme"))))))
    (get "/hello/{name}"
      (lambda (request)
        (sxml-response
          `(html (body (h1 "Hello, " ,(request-path-param request "name")))))))
    (post "/echo"
      (lambda (request)
        (text-response (request-body-text request))))))

(serve app)
```

## Try reactive pages

See [clicks.scm](examples/clicks.scm) for the smallest example of
`define-client` and inline `client` views with ordinary event lambdas.
[props.scm](examples/props.scm) passes request values to both kinds of views.
[Server rendering and hydration](docs/rpc.md#server-rendering-and-hydration)
let the browser reuse initial HTML and keep edits made while scripts load.
[lifecycle.scm](examples/lifecycle.scm) shows mount hooks, cleanup and
recovery from a failed component.

Start the task board with the Reactive extra.

```sh
uv run --extra reactive roadrunner dev examples/tasks.scm
```

Open [the local board](http://localhost:8000). The demo shares a SQLite
database across tabs. See [reactive pages](docs/rpc.md#reactive-mutations)
for writes, [components](docs/rpc.md#reusable-client-components) for local
state and [search](docs/rpc.md#reactive-service-calls) for cancellable reads.
Use `--port 8011` to run a second example alongside it.

Try [state-preserving reload](docs/deployment.md#state-preserving-reload)
with `uv run --extra reactive roadrunner dev examples/components.scm`. Increment a counter,
edit the button label and save. The counter keeps its value in that tab.

Try [reactive layouts](docs/rpc.md#reactive-layouts) with
`uv run --extra reactive roadrunner dev examples/navigation.scm`. The header counter keeps
its value while Home and Notes mount their own fresh components.

## Try the issue tracker

Run `uv run --extra reactive roadrunner dev examples/issues/app.scm` from the repository root.
Open [Flight](http://127.0.0.1:8000/) to create, edit, filter and delete
issues with or without JavaScript. [Read the Scheme source](examples/issues/app.scm)
or explore [Scheme stylesheets](docs/styling.md) and [layouts, navigation and redirects](docs/rpc.md#issue-tracker).
The local demo stores issues in `roadrunner-issues.sqlite3`.

## Export a static site

```sh
uv run --locked roadrunner export examples/site.scm -o public
uv run python -m http.server 8080 --bind 127.0.0.1 --directory public
```

Open [Field notes](http://127.0.0.1:8080/). The article pages use zero JavaScript.
See [static sites](docs/static-sites.md) for interactive components and
deployment at the domain root or any subpath. Try the
[Markdown journal](examples/journal/site.scm) with
`uv run --extra content roadrunner dev examples/journal/site.scm`.

## Build and run

```sh
uv run roadrunner dev examples/greeting.scm
# Stop the development server before launching the packaged app.
uv run roadrunner build examples/greeting.scm -o build/greeting
uv run roadrunner serve build/greeting
```

Building runs application initialization. See [Build and deploy](docs/deployment.md)
for the artifact layout, static mounts and runtime requirements.

After the first PyPI release, install with `uv add ocotillo-roadrunner`.
The package advertises `(roadrunner)` through Ocotillo's installed library
discovery mechanism; consumers need no custom library paths.

Run `make check` for the integration tests, strict documentation build and
installed-wheel tests. See [Testing and releases](docs/development.md).
