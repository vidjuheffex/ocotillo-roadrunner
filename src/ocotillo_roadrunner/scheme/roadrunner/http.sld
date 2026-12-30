(define-library (roadrunner http)
  (export require-string html-response
          make-app route get post put patch delete static-route static-paths serve
          request-method request-path request-path-param
          request-query-values request-query-param
          request-header-values request-header
          request-body request-body-text
          make-response text-response sxml-response)
  (import (scheme base) (scheme case-lambda) (only (roadrunner styles) style-response)
          (only (ocotillo python) list->python-list python-list->list make-tuple)
          (only (sxml serializer) srl:sxml->html-noindent)
          (prefix (only ocotillo_roadrunner.transport
                        make-app make-route static-route static-paths serve
                        request-method request-path request-path-param
                        request-query-values request-header-values
                        request-body request-body-text make-response)
                  host:))
  (begin
    (define (require-string who value)
      (if (string? value) value (error who "expected a string" value)))

    ;;> Create a route for uppercase HTTP method \var{method} and URL path pattern \var{path}.
    ;;> Call \var{handler} with one request; it must return a response.
    (define (route method path handler)
      (unless (procedure? handler) (error "route: expected a procedure" handler))
      (host:make-route (require-string "route" method)
                       (require-string "route" path) handler))
    ;;> Create a GET route. HEAD falls back to this handler unless explicitly routed.
    (define (get path handler) (route "GET" path handler))
    ;;> Create a POST route.
    (define (post path handler) (route "POST" path handler))
    ;;> Create a PUT route.
    (define (put path handler) (route "PUT" path handler))
    ;;> Create a PATCH route.
    (define (patch path handler) (route "PATCH" path handler))
    ;;> Create a DELETE route.
    (define (delete path handler) (route "DELETE" path handler))
    ;;> Serve files under literal URL \var{prefix} from an existing local \var{directory}.
    ;;> Paths escaping the root are not served. Builds copy the mounted directory.
    (define (static-route prefix directory)
      (host:static-route (require-string "static-route" prefix)
                         (require-string "static-route" directory)))

    ;;> Enumerate concrete URLs for parameterized GET routes during static export.
    ;;> Pass a list of paths, typically generated with url-for.
    (define (static-paths paths)
      (host:static-paths
        (list->python-list (map (lambda (path) (require-string "static-paths" path)) paths))))

    (define make-app-from-list
      (case-lambda
        ((routes) (make-app-from-list routes 1048576))
        ((routes max-body-bytes)
         (host:make-app (list->python-list routes) max-body-bytes))))

    ;;> Create an application from zero or more routes in declaration order.
    ;;> Alternatively, pass a list of routes followed by an optional request
    ;;> body limit in bytes (default 1048576).
    (define (make-app . routes)
      (if (and (pair? routes) (list? (car routes)))
          (apply make-app-from-list routes)
          (make-app-from-list routes)))

    ;;> Run the application on Uvicorn until shutdown. The default host and port
    ;;> are 127.0.0.1 and 8000. Handlers run synchronously on the server thread.
    (define serve
      (case-lambda
        ((app) (serve app "127.0.0.1" 8000))
        ((app host port) (host:serve app (require-string "serve" host) port))))

    ;;> \code{(request-method request)}: Return the HTTP method as a string.
    (define request-method host:request-method)
    ;;> \code{(request-path request)}: Return the decoded URL path as a string.
    (define request-path host:request-path)
    ;;> \code{(request-body request)}: Return a fresh bytevector of the buffered request body.
    (define request-body host:request-body)
    ;;> \code{(request-body-text request)}: Decode the buffered body as UTF-8; invalid input raises an error.
    (define request-body-text host:request-body-text)
    ;;> Return the named URL path parameter, or \code{#f} when missing.
    (define (request-path-param request name)
      (host:request-path-param request (require-string "request-path-param" name)))
    ;;> Return all values of the named query parameter as a list of strings in order.
    (define (request-query-values request name)
      (python-list->list
        (host:request-query-values request (require-string "request-query-values" name))))
    ;;> Return matching header values as a list of strings. Names are case-insensitive.
    (define (request-header-values request name)
      (python-list->list
        (host:request-header-values request (require-string "request-header-values" name))))
    (define (first-or-false values)
      (if (null? values) #f (car values)))
    ;;> Return the first named query value, or \code{#f} when missing.
    (define (request-query-param request name)
      (first-or-false (request-query-values request name)))
    ;;> Return the first matching header value, or \code{#f} when missing.
    (define (request-header request name)
      (first-or-false (request-header-values request name)))

    ;;> Construct a response with final HTTP \var{status}, an association list of
    ;;> string header name/value pairs, and a string or bytevector \var{body}.
    ;;> Strings are encoded as UTF-8. Invalid statuses and headers raise errors.
    (define (make-response status headers body)
      (unless (or (string? body) (bytevector? body))
        (error "make-response: expected a string or bytevector" body))
      (host:make-response
        status
        (list->python-list
          (map (lambda (field)
                 (make-tuple (require-string "make-response header name" (car field))
                             (require-string "make-response header value" (cdr field))))
               headers))
        body))

    ;;> Return UTF-8 plain text. Status defaults to 200.
    (define text-response
      (case-lambda
        ((text) (text-response text 200))
        ((text status)
         (make-response status '(("Content-Type" . "text/plain; charset=utf-8"))
                        (require-string "text-response" text)))))
    (define (html-response tree status)
      (let ((html (srl:sxml->html-noindent tree)))
        (make-response status '(("Content-Type" . "text/html; charset=utf-8"))
          (if (and (pair? tree) (eq? (car tree) 'html)) (string-append "<!doctype html>" html) html))))

    ;;> Serialize \var{tree} with Ocotillo's \code{(sxml serializer)} and return
    ;;> UTF-8 HTML. An explicit html root receives an HTML5 doctype. Status defaults to 200.
    (define sxml-response
      (case-lambda
        ((tree) (sxml-response tree 200))
        ((tree status) (html-response (style-response tree) status))))))
