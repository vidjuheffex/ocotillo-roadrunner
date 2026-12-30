;;> HTTP applications, SXML rendering and browser Scheme for Ocotillo.
(define-library (roadrunner)
  (export client-module compile-client-module client-route client-script
          define-service service-route service-module
          make-app route get post put patch delete static-route serve
          request-method request-path request-path-param
          request-query-values request-query-param
          request-header-values request-header
          request-body request-body-text
          make-response text-response sxml-response)
  (import (scheme base) (scheme case-lambda) (scheme write)
          (only (srfi 180) json-write)
          (prefix (only ocotillo_roadrunner.rpc service-name service-route) host:)
          (prefix (only ocotillo_roadrunner.staging compile-client) host:)
          (only (ocotillo python) list->python-list python-list->list make-tuple)
          (only (sxml serializer) srl:sxml->html-noindent)
          (prefix (only ocotillo_roadrunner.transport
                        make-app make-route static-route serve
                        request-method request-path request-path-param
                        request-query-values request-header-values
                        request-body request-body-text make-response)
                  host:))
  (begin
    (define (require-string who value)
      (if (string? value) value (error who "expected a string" value)))

    (define-record-type <service>
      (make-service name arity procedure)
      service?
      (name service-name)
      (arity service-arity)
      (procedure service-procedure))

    ;;> Declare a fixed-arity Scheme service. Register it with \code{service-route}
    ;;> to allow HTTP calls. The body runs only on the server.
    (define-syntax define-service
      (syntax-rules ()
        ((_ (name arg ...) body ...)
         (define name
           (make-service (host:service-name (symbol->string 'name))
                         (length '(arg ...)) (lambda (arg ...) body ...))))))

    (define (service-result value)
      (unless (or (string? value) (boolean? value)
                  (and (exact-integer? value)
                       (<= -9007199254740991 value 9007199254740991)))
        (error "Unsupported service result"))
      (let ((out (open-output-string)))
        (json-write value out)
        (get-output-string out)))

    ;;> Return the POST route for a declared service at \code{/_rpc/name}.
    (define (service-route service)
      (host:service-route (service-name service) (service-arity service)
                          (lambda args
                            (service-result (apply (service-procedure service) args)))))

    ;;> Compile a client module with local future-returning procedures for
    ;;> the listed services. Supply one import form followed by browser code.
    (define-syntax service-module
      (syntax-rules ()
        ((_ path (service ...) imports form ...)
         (compile-client-module path
           (append (list 'imports '(import (prefix (roadrunner rpc) rpc:)))
                   (list (list 'define 'service
                               (list 'rpc:remote-service (service-name service))) ...)
                   '(form ...))))))

    (define-record-type <client>
      (make-client path response)
      client?
      (path client-path)
      (response client-response))

    ;;> Compile literal Scheme forms as an independent browser program at
    ;;> \var{path}. Server bindings are unavailable. Declare imports explicitly.
    (define-syntax client-module
      (syntax-rules ()
        ((_ path form ...)
         (compile-client-module path '(form ...)))))

    ;;> Compile a list of trusted program datums once for \var{path}.
    ;;> Additional strings are Scheme library search directories.
    (define (compile-client-module path forms . roots)
      (let ((out (open-output-string))
            (url (string-copy (require-string "client-module" path))))
        (for-each (lambda (form) (write form out) (newline out)) forms)
        (make-client url
          (make-response 200 '(("Content-Type" . "text/javascript; charset=utf-8"))
            (host:compile-client url (get-output-string out)
              (list->python-list
                (map (lambda (root) (require-string "library root" root)) roots)))))))

    ;;> Return a GET route serving the precompiled module, with HEAD support.
    (define (client-route module)
      (get (client-path module) (lambda (request) (client-response module))))

    ;;> Return an external module script as SXML. An optional initial string
    ;;> is serialized as the \code{data-initial} attribute.
    (define client-script
      (case-lambda
        ((module)
         `(script (@ (type "module") (src ,(string-copy (client-path module)))) ""))
        ((module initial)
         `(script (@ (type "module") (src ,(string-copy (client-path module)))
                     (data-initial ,(require-string "client-script" initial))) ""))))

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
    ;;> Paths escaping the root are not served.
    (define (static-route prefix directory)
      (host:static-route (require-string "static-route" prefix)
                         (require-string "static-route" directory)))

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
    ;;> Serialize \var{tree} with Ocotillo's \code{(sxml serializer)} and return
    ;;> UTF-8 HTML. An explicit html root receives an HTML5 doctype. Status defaults to 200.
    (define sxml-response
      (case-lambda
        ((tree) (sxml-response tree 200))
        ((tree status)
         (make-response status '(("Content-Type" . "text/html; charset=utf-8"))
                        (let ((html (srl:sxml->html-noindent tree)))
                          (if (and (pair? tree) (eq? (car tree) 'html))
                              (string-append "<!doctype html>" html)
                              html))))))))
