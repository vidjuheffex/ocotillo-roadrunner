# Getting started

From this checkout:

```sh
uv sync
uv run ocotillo examples/hello.scm
```

Open http://127.0.0.1:8000 or try `curl http://127.0.0.1:8000/hello/Scheme`.

```scheme
(import (scheme base) (roadrunner))

(define app
  (make-app
    (list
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
          (text-response (request-body-text request)))))))

(serve app)
```

The package advertises `(roadrunner)` through Ocotillo's installed library
discovery mechanism; consumers do not need to configure library paths.
Install from PyPI after the first release with `uv add ocotillo-roadrunner`.
To use an unreleased checkout, run `uv add /path/to/ocotillo-roadrunner`.

See [HTTP applications](http.md) for the routing and response model.
