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
