;;> HTTP applications, SXML rendering and browser Scheme for Ocotillo.
(define-library (roadrunner)
  (export define-app define-page url-for client
          client-module compile-client-module client-route client-script
          define-service service-route service-module
          make-app route get post put patch delete static-route serve
          request-method request-path request-path-param
          request-query-values request-query-param
          request-header-values request-header
          request-body request-body-text
          make-response text-response sxml-response)
  (import (scheme base) (scheme case-lambda) (scheme char) (scheme write)
          (only (srfi 180) json-write)
          (prefix (only ocotillo_roadrunner.rpc service-name service-route) host:)
          (prefix (only ocotillo_roadrunner.staging compile-client client-url) host:)
          (only (ocotillo python) list->python-list python-list->list make-tuple)
          (only (sxml serializer) srl:sxml->html-noindent)
          (prefix (only ocotillo_roadrunner.transport
                        make-app make-route static-route serve page-url module-route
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

    ;;> Declare a fixed-arity server procedure. Inside \code{define-app} this
    ;;> exposes a POST endpoint. Otherwise register it with \code{service-route}.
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

    (define-record-type <page>
      (make-page name path setup template render)
      page?
      (name page-name)
      (path page-path)
      (setup page-setup)
      (template page-template)
      (render page-render))

    (define (default-page-path name)
      (if (eq? name 'index) "/"
          (string-append "/" (symbol->string name))))

    ;;> Declare a GET page inside \code{define-app}. The name \code{index}
    ;;> maps to \code{/}, other names to \code{/name}. Optionally supply
    ;;> a request binding after the name and a path before the SXML template.
    ;;> An optional \code{(client form ...)} before the template initializes
    ;;> the page module once. Its definitions are shared by the event handlers.
    (define-syntax define-page
      (syntax-rules (client)
        ((_ (name) body ...)
         (define-page (name ignored-request) body ...))
        ((_ (name request) template)
         (define-page (name request) (default-page-path 'name) template))
        ((_ (name request) (client form ...) template)
         (define-page (name request) (default-page-path 'name) (client form ...) template))
        ((_ (name request) path template)
         (define-page (name request) path (client) template))
        ((_ (name request) path (client form ...) template)
         (define name
           (make-page (symbol->string 'name) (string-copy (require-string "define-page" path))
                      '(form ...) 'template (lambda (request) template))))))

    ;;> Return the root-relative URL for a page binding. Pass one string per
    ;;> path parameter in declaration order. Values are URL-encoded.
    (define (url-for page . values)
      (unless (page? page) (error "url-for: expected a page"))
      (host:page-url (page-path page)
        (list->python-list (map (lambda (s) (require-string "url-for" s)) values))))

    ;;> Define an isolated application. Services and pages in the body are
    ;;> registered automatically. Ordinary definitions remain private.
    (define-syntax define-app
      (syntax-rules ()
        ((_ name declaration ...)
         (define name
           (let () (collect-app () () declaration ...))))))

    ;; Collect lexical bindings separately so a page may use a later service.
    (define-syntax collect-app
      (syntax-rules (define-service define-page define)
        ((_ (defs ...) (items ...))
         (begin defs ... (build-app (list items ...))))
        ((_ (defs ...) (items ...) (define-service (name arg ...) body ...) rest ...)
         (collect-app (defs ... (define-service (name arg ...) body ...))
                      (items ... name) rest ...))
        ((_ (defs ...) (items ...) (define-page (name arg ...) body ...) rest ...)
         (collect-app (defs ... (define-page (name arg ...) body ...))
                      (items ... name) rest ...))
        ((_ (defs ...) items (define head body ...) rest ...)
         (collect-app (defs ... (define head body ...)) items rest ...))
        ((_ defs (items ...) route-expr rest ...)
         (collect-app defs (items ... route-expr) rest ...))))

    (define-record-type <handler>
      (make-handler forms)
      handler?
      (forms handler-forms))

    ;;> Stage browser expressions in a page setup clause or an SXML event
    ;;> attribute. Both can use literal element IDs and services. An event
    ;;> callback also receives \code{event} and sees the setup definitions.
    (define-syntax client
      (syntax-rules ()
        ((_ expr rest ...) (make-handler '(expr rest ...)))))

    (define (tagged? form tag)
      (and (pair? form) (eq? (car form) tag)))

    (define (event-name key)
      (let ((name (symbol->string key)))
        (and (> (string-length name) 2)
             (string-ci=? (substring name 0 2) "on")
             (string-downcase (substring name 2 (string-length name))))))

    ;; Inspect the literal template once. Never run the request handler here.
    (define (page-bindings template)
      (define bindings '())
      (define ids '())
      (define (attribute field)
        (let ((key (car field)) (value (and (pair? (cdr field)) (cadr field))))
          (cond
            ((and (eq? key 'id) (string? value))
             (set! ids (cons value ids)))
            ((event-name key)
             (unless (and (tagged? value 'unquote) (tagged? (cadr value) 'client))
               (error "define-page: expected a client expression" key))
             (let ((handler (cons key (cdr (cadr value)))))
               (unless (assoc handler bindings)
                 (let* ((index (+ 1 (length bindings)))
                        (marker (string-append "data-rr-" (number->string index))))
                   (set! bindings (cons (cons handler marker) bindings)))))))))
      (define (visit node)
        (when (pair? node)
          (cond
            ((tagged? node '@) (for-each attribute (cdr node)))
            ((memq (car node) '(unquote unquote-splicing)) #f)
            (else (for-each visit (cdr node))))))
      (when (or (tagged? template 'quasiquote) (tagged? template 'quote))
        (visit (cadr template)))
      (values (reverse bindings) ids))

    ;; Only markers for precompiled handlers can reach the serialized page.
    (define (render-page page request bindings module)
      (define (attribute field)
        (let ((key (car field)) (value (and (pair? (cdr field)) (cadr field))))
          (if (event-name key)
              (let ((binding (and (handler? value)
                                  (assoc (cons key (handler-forms value)) bindings))))
                (unless binding (error "define-page: unexpected event attribute" key))
                (list (string->symbol (cdr binding)) ""))
              field)))
      (define (visit node)
        (cond
          ((not (pair? node)) node)
          ((tagged? node '@) (cons '@ (map attribute (cdr node))))
          (else (map visit node))))
      (define (add-script children)
        (cond
          ((null? children) (list (client-script module)))
          ((tagged? (car children) 'body)
           (cons (append (car children) (list (client-script module))) (cdr children)))
          (else (cons (car children) (add-script (cdr children))))))
      (let ((tree (visit ((page-render page) request))))
        (sxml-response
          (cond ((not module) tree)
                ((tagged? tree 'html) (cons 'html (add-script (cdr tree))))
                (else (list tree (client-script module)))))))

    ;; Match either a direct reference or the receiver in Ocotillo dot syntax.
    (define (mentions? forms name)
      (cond
        ((symbol? forms)
         (let ((s (symbol->string forms)) (n (string-length name)))
           (or (string=? s name)
               (and (> (string-length s) n)
                    (char=? (string-ref s n) #\.)
                    (string=? (substring s 0 n) name)))))
        ((pair? forms)
         (or (mentions? (car forms) name) (mentions? (cdr forms) name)))
        (else #f)))

    (define (page-module page services bindings ids)
      (define setup (page-setup page))
      (define imports (and (pair? setup) (tagged? (car setup) 'import)))
      (define body (if imports (cdr setup) setup))
      (define expressions (cons body (map (lambda (binding) (cdar binding)) bindings)))
      (define (referenced names)
        (cond ((null? names) '())
              ((mentions? expressions (car names))
               (cons (car names) (referenced (cdr names))))
              (else (referenced (cdr names)))))
      (define proxies (referenced (map service-name services)))
      (define elements (referenced ids))
      (define (listener binding)
        (define handler (car binding))
        `(.forEach (.querySelectorAll document ,(string-append "[" (cdr binding) "]"))
           (lambda (rr:node . rr:ignored)
             (.addEventListener rr:node ,(event-name (car handler))
               (lambda (event) ,@(cdr handler))))))
      (let check ((names (append proxies elements '("event" "document"))))
        (unless (null? names)
          (when (member (car names) (cdr names))
            (error "define-page: ambiguous browser binding" (car names)))
          (check (cdr names))))
      (compile-client-module
        (string-append "/_rr/" (page-name page) ".mjs")
        `((import (scheme base) (ocotillo javascript) (ocotillo futures)
                  ,@(if imports (cdar setup) '())
                  ,@(if (null? proxies) '() '((prefix (roadrunner rpc) rpc:))))
          (define document (js-global "document"))
          ,@(map (lambda (name)
                   `(define ,(string->symbol name) (rpc:remote-service ,name))) proxies)
          ,@(map (lambda (id)
                   `(define ,(string->symbol id) (.getElementById document ,id))) elements)
          ,@body
          ,@(map listener bindings))))

    (define (page-routes page services)
      (let-values (((bindings ids) (page-bindings (page-template page))))
        (let ((module (and (or (pair? bindings) (pair? (page-setup page)))
                           (page-module page services bindings ids))))
          (append
            (if module (list (client-route module)) '())
            (list (get (page-path page)
                       (lambda (request) (render-page page request bindings module))))))))

    (define (build-app items)
      (define services
        (let loop ((rest items))
          (cond ((null? rest) '())
                ((service? (car rest)) (cons (car rest) (loop (cdr rest))))
                (else (loop (cdr rest))))))
      (define (routes item)
        (cond ((service? item) (list (service-route item)))
              ((page? item) (page-routes item services))
              (else (list item))))
      (make-app (apply append (map routes items))))

    (define-record-type <client>
      (make-client path url response)
      client?
      (path client-path)
      (url client-url)
      (response client-response))

    ;;> Compile literal Scheme forms as an independent browser program at
    ;;> \var{path}. Server bindings are unavailable. Declare imports explicitly.
    (define-syntax client-module
      (syntax-rules ()
        ((_ path form ...)
         (compile-client-module path '(form ...)))))

    ;;> Compile a list of trusted program datums once for \var{path}.
    ;;> Additional strings are Scheme library search directories.
    ;;> Production builds supply the compiled module at startup.
    (define (compile-client-module path forms . roots)
      (let ((out (open-output-string))
            (url (string-copy (require-string "client-module" path))))
        (for-each (lambda (form) (write form out) (newline out)) forms)
        (let ((code (host:compile-client url (get-output-string out)
                      (list->python-list
                        (map (lambda (root) (require-string "library root" root)) roots)))))
          (make-client url (host:client-url url)
            (make-response 200 '(("Content-Type" . "text/javascript; charset=utf-8")) code)))))

    ;;> Return a GET route serving the precompiled module, with HEAD support.
    (define (client-route module)
      (host:module-route (client-path module) (client-url module) (client-response module)))

    ;;> Return an external module script as SXML. An optional initial string
    ;;> is serialized as the \code{data-initial} attribute. Packaged applications
    ;;> use the content-hashed URL.
    (define client-script
      (case-lambda
        ((module)
         `(script (@ (type "module") (src ,(string-copy (client-url module)))) ""))
        ((module initial)
         `(script (@ (type "module") (src ,(string-copy (client-url module)))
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
    ;;> Paths escaping the root are not served. Builds copy the mounted directory.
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
