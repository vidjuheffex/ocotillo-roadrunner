# Ocotillo Roadrunner

Build HTTP applications in Scheme. Roadrunner provides routing, request
accessors, response constructors and static files, with HTML rendered by
Ocotillo's existing SXML serializer.

```scheme
(import (scheme base) (roadrunner))

(serve
  (make-app
    (get "/" (lambda (request)
              (sxml-response '(html (body (h1 "Hello from Scheme"))))))))
```

## Using Roadrunner

- [Getting started](getting-started.md) installs the package and runs a small server.
- [HTTP applications](http.md) covers routing, parameters, static assets, response construction and deployment boundaries.
- [Pages and services](rpc.md) shows how to put browser handlers beside SXML and call server procedures.
- [Build and deploy](deployment.md) covers source reload and production artifacts.
- [API reference](api-reference.md) is generated from the library's Scribble comments.
- [Testing and releases](development.md) describes local checks and distribution.

Browser scripting is optional. See [Server and browser Scheme](staging.md) for a clickable counter.
