# Ocotillo Roadrunner

Build HTTP applications in Scheme. Roadrunner provides routing, request
accessors, response constructors and static files, with HTML rendered by
Ocotillo's existing SXML serializer.

```scheme
(import (scheme base) (roadrunner))

(serve
  (make-app
    (list (get "/" (lambda (request)
                    (sxml-response '(html (body (h1 "Hello from Scheme")))))))))
```

## Using Roadrunner

- [Getting started](getting-started.md) installs the package and runs a small server.
- [HTTP applications](http.md) covers routing, parameters, static assets, response construction and deployment boundaries.
- [API reference](api-reference.md) is generated from the library's Scribble comments.
- [Testing and releases](development.md) describes local checks and distribution.

Roadrunner is a server-side library. Browser-side Scheme and unified client/server builds are planned separately.
