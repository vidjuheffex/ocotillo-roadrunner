;;> HTTP applications, SXML rendering and browser Scheme for Ocotillo.
(define-library (roadrunner)
  (export styles define-styles style-link style-class
          define-app define-client define-page url-for client action bind reactive boundary
          client-module compile-client-module client-route client-script
          define-service service-route service-module invalid feedback redirect
          make-app route get post put patch delete static-route serve
          request-method request-path request-path-param
          request-query-values request-query-param
          request-header-values request-header
          request-body request-body-text
          make-response text-response sxml-response)
  (import (only (css) define-style) (roadrunner styles) (scheme base) (scheme case-lambda) (scheme char) (scheme write)
          (srfi 211 explicit-renaming) (only (srfi 211 low-level) identifier->symbol)
          (only (srfi 180) json-read json-write) (roadrunner wire) (roadrunner preview)
          (roadrunner forms)
          (prefix (only ocotillo_roadrunner.forms form-route validation-error local-redirect) host:)
          (prefix (only ocotillo_roadrunner.rpc service-name service-route) host:)
          (prefix (only ocotillo_roadrunner.staging compile-client compile-renderer client-url inline-identity) host:)
          (only (ocotillo python) list->python-list python-list->list make-tuple)
          (only (sxml serializer) srl:sxml->html-noindent)
          (prefix (only ocotillo_roadrunner.transport
                        make-app make-route static-route serve page-url module-route
                        request-method request-path request-path-param
                        request-query-values request-header-values
                        request-body request-body-text make-response response-p)
                  host:))
  (begin
    (define (require-string who value)
      (if (string? value) value (error who "expected a string" value)))

    (define-record-type <service>
      (make-service name fields procedure)
      service?
      (name service-name)
      (fields service-fields)
      (procedure service-procedure))

    ;;> Declare a fixed-arity server procedure. Inside \code{define-app} this
    ;;> exposes a POST endpoint. Otherwise register it with \code{service-route}.
    (define-syntax define-service
      (syntax-rules ()
        ((_ (name arg ...) body ...)
         (define name
           (make-service (host:service-name (symbol->string 'name))
                         (map symbol->string '(arg ...)) (lambda (arg ...) body ...))))))

    (define (service-result value)
      (let ((out (open-output-string)))
        (json-write (rpc-encode value) out)
        (get-output-string out)))

    ;;> Return a public validation message for one service argument.
    (define-record-type <invalid>
      (make-invalid field message)
      invalid?
      (field invalid-field)
      (message invalid-message))
    (define (invalid field message)
      (make-invalid (symbol->string field) (require-string "invalid" message)))

    ;;> After a successful form submission, navigate to a local URL.
    (define-record-type <redirect>
      (make-redirect location)
      redirect?
      (location redirect-location))
    (define (redirect location)
      (make-redirect (host:local-redirect (require-string "redirect" location))))

    (define (invoke-service service encode)
      (lambda args
        (let ((result (apply (service-procedure service) args)))
          (cond ((redirect? result) (redirect-location result))
                ((invalid? result)
                 (host:validation-error (invalid-field result) (invalid-message result)))
                (else (encode result))))))

    ;;> Return the POST route for a declared service at \code{/_rpc/name}.
    (define (service-route service)
      (host:service-route (service-name service) (length (service-fields service))
                          (lambda (text) (rpc-decode (json-read (open-input-string text))))
                          (invoke-service service service-result)))

    ;; Only programs importing resources need the cancellation hook.
    (define (resource-import? spec)
      (or (equal? spec '(reactive resource))
          (and (pair? spec) (memq (car spec) '(prefix only except rename))
               (resource-import? (cadr spec)))))
    (define (resource-hooks imports)
      (if (and imports (member #t (map resource-import? (cdr imports))))
          '(rr:resource-cancel-hook) '()))
    (define (rpc-imports hooks)
      `(import (prefix (roadrunner rpc) rpc:)
               ,@(if (null? hooks) '()
                     '((prefix (only (reactive resource) resource-cancel-hook) rr:)))))

    ;;> Compile a client module with local future-returning procedures for
    ;;> the listed services. Supply one import form followed by browser code.
    (define-syntax service-module
      (syntax-rules ()
        ((_ path (service ...) imports form ...)
         (compile-client-module path
           (let ((hooks (resource-hooks 'imports)))
             (append (list 'imports (rpc-imports hooks))
                     (list (list 'define 'service
                                 (cons 'rpc:remote-service (cons (service-name service) hooks))) ...)
                     '(form ...)))))))

    (define-record-type <page>
      (make-page name path setup template initialize render)
      page?
      (name page-name)
      (path page-path)
      (setup page-setup)
      (template page-template)
      (initialize page-initialize)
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
         (stage-page (name request path (form ...)) template))))

    ;; Stage only literal event lambdas. Other unquotes belong to the server,
    ;; including the inputs of nested client views. Use the same normalized
    ;; template for binding discovery and request rendering.
    (define-syntax stage-page
      (er-macro-transformer
        (lambda (form rename compare)
          (define (tag x)
            (and (pair? x) (identifier? (car x)) (identifier->symbol (car x))))
          (define (attribute field)
            (if (and (tag field) (event-name (tag field))
                     (pair? (cdr field)) (eq? (tag (cadr field)) 'unquote)
                     (eq? (tag (cadr (cadr field))) 'lambda))
                (let ((callback (cadr (cadr field))))
                  (list (car field)
                        (list (car (cadr field))
                              (list (rename 'action) (list callback 'event)))))
                field))
          (define (visit node)
            (case (tag node)
              ((unquote unquote-splicing) node)
              ((@) (cons (car node) (map attribute (cdr node))))
              (else (if (list? node) (map visit node) node))))
          (define (normalize template)
            (case (tag template)
              ((quasiquote) (list (car template) (visit (cadr template))))
              ((if) (cons (car template) (cons (cadr template) (map normalize (cddr template)))))
              ;; A layout procedure takes the page template as its last argument.
              ((quote) template)
              (else
               (if (and (list? template) (pair? template) (pair? (cdr template)))
                   (let ((parts (reverse template)))
                     (reverse (cons (normalize (car parts)) (cdr parts))))
                   template))))
          (list (rename 'declare-page) (cadr form) (normalize (car (cddr form)))))))

    (define-syntax declare-page
      (syntax-rules ()
        ((_ (name request path (form ...)) template)
         (define name
           (make-page (symbol->string 'name) (string-copy (require-string "define-page" path))
                      (car (split-client '(form ...))) 'template
                      (lambda (request) (handler-data (client form ...)))
                      (lambda (request) template))))))

    ;;> Return the root-relative URL for a page binding. Pass one string per
    ;;> path parameter in declaration order. Values are URL-encoded.
    (define (url-for page . values)
      (unless (page? page) (error "url-for: expected a page"))
      (host:page-url (page-path page)
        (list->python-list (map (lambda (s) (require-string "url-for" s)) values))))

    ;;> Register a fingerprinted sheet for an explicit style-link.
    (define-syntax define-styles
      (syntax-rules ()
        ((_ name item more ...) (define name (make-sheet (list item more ...))))))

    ;;> Define an isolated application. Services and pages in the body are
    ;;> registered automatically. Ordinary definitions remain private.
    (define-syntax define-app
      (syntax-rules ()
        ((_ name declaration ...)
         (define name
           (let () (collect-app () () declaration ...))))))

    ;; Collect lexical bindings separately so a page may use a later service.
    (define-syntax collect-app
      (syntax-rules (define-service define-page define-client define-styles define-style define)
        ((_ (defs ...) (items ...) (define-style name part ...) rest ...)
         (collect-app (defs ... (define-style name part ...)) (items ... (named-style 'name name)) rest ...))
        ((_ (defs ...) (items ...) (define-styles name part ...) rest ...)
         (collect-app (defs ... (define-styles name part ...)) (items ... name) rest ...))
        ((_ (defs ...) (items ...))
         (begin defs ... (build-app (list items ...) '(defs ...))))
        ((_ (defs ...) (items ...) (define-service (name arg ...) body ...) rest ...)
         (collect-app (defs ... (define-service (name arg ...) body ...))
                      (items ... name) rest ...))
        ((_ (defs ...) (items ...) (define-client (name arg ...) body ...) rest ...)
         (collect-app (defs ... (define-client (name arg ...) body ...))
                      (items ... (make-factory 'name '(arg ...) '(body ...))) rest ...))
        ((_ (defs ...) (items ...) (define-page (name arg ...) body ...) rest ...)
         (collect-app (defs ... (define-page (name arg ...) body ...))
                      (items ... name) rest ...))
        ((_ (defs ...) items (define head body ...) rest ...)
         (collect-app (defs ... (define head body ...)) items rest ...))
        ((_ defs (items ...) route-expr rest ...)
         (collect-app defs (items ... route-expr) rest ...))))

    (define-record-type <factory>
      (make-factory name args body)
      factory?
      (name factory-name)
      (args factory-args)
      (body factory-body))

    ;;> Declare a reusable browser view inside define-app. Each mount runs
    ;;> its setup once and watches the last expression for reactive reads.
    (define-syntax define-client
      (syntax-rules ()
        ((_ (name arg ...) body ...)
         (define (name arg ...)
           (make-directive 'mount (list 'name arg ...))))))

    ;; At the page boundary component arguments are server expressions.
    ;; Only the arity and procedure name belong in the compiled module.
    (define (factory-binding call)
      (define (refs args index)
        (if (null? args) '()
            (cons (list 'vector-ref 'rr:props index)
                  (refs (cdr args) (+ index 1)))))
      (list 'mount (cons (car call) (refs (cdr call) 0))))

    ;; A page boundary uses the same prop slots as a bare component call.
    ;; Neither the fallback lambda nor the component itself runs on the server
    ;; until the isolated renderer receives the serialized arguments.
    (define (protected-forms fallback call)
      (list (list 'boundary fallback (cadr (factory-binding call)))))

    ;;> Supply a fallback procedure and a named component call in page SXML.
    (define-syntax boundary
      (syntax-rules ()
        ((_ fallback (name arg ...))
         (make-handler (protected-forms 'fallback '(name arg ...)) (list arg ...)))))

    ;; Keep local definitions outside the watch so rendering preserves state.
    (define (view-body forms)
      (cond ((null? forms) (error "define-client: expected a view"))
            ((null? (cdr forms)) (list (list 'rr:reactive (car forms))))
            ((equal? (car forms) '(browser-only)) (view-body (cdr forms)))
            ;; Keep Reactive's existing (on-dispose) parameter API intact.
            ((and (tagged? (car forms) 'on-dispose) (pair? (cdar forms)))
             (cons `((on-dispose) (lambda () ,@(cdar forms))) (view-body (cdr forms))))
            (else (cons (car forms) (view-body (cdr forms))))))

    (define (inline-view forms)
      (cons 'let (cons '() forms)))

    (define-record-type <handler>
      (make-handler forms data)
      handler?
      (forms handler-forms)
      (data handler-data))

    ;; A single form is always browser code. In a longer body, reserve
    ;; leading declarations and special forms for existing setup clauses.
    ;; An explicit () disambiguates a body starting with a procedure call.
    (define (split-client forms)
      (define (name x) (and (identifier? x) (identifier->symbol x)))
      (define (inputs? first)
        (or (null? first)
            (and (list? first)
                 (or (pair? (car first))
                     (and (name (car first))
                          (not (memq (name (car first))
                                     '(browser-only on-mount on-dispose import define define-syntax define-reactive
                                       define-computed set! begin if when unless
                                       let let* letrec lambda quote quasiquote
                                       cond case and or)))
                          (let loop ((xs first))
                            (or (null? xs)
                                (and (or (name (car xs)) (pair? (car xs)))
                                     (loop (cdr xs))))))))))
      (define (lower inputs body)
        (define (declaration id i)
          (list 'define id (list 'vector-ref 'rr:props i)))
        (define (emit defs)
          (if (and (pair? (car body)) (eq? (name (caar body)) 'import))
              (cons (car body) (append defs (cdr body)))
              (append defs body)))
        (let loop ((xs inputs) (names '()) (defs '()) (values '()))
          (if (null? xs)
              (cons (emit (reverse defs)) (reverse values))
              (let* ((input (car xs))
                     (short? (name input))
                     (id (if short? input (and (list? input) (= (length input) 2)
                                                (car input))))
                     (key (name id)))
                (unless key (error "client: expected a name or (name expression)" input))
                (when (or (eq? key 'rr:props) (memq key names))
                  (error "client: duplicate or reserved input" key))
                (loop (cdr xs) (cons key names)
                      (cons (declaration key (length names)) defs)
                      (cons (if short? input (cadr input)) values))))))
      (if (and (pair? forms) (pair? (cdr forms)) (inputs? (car forms)))
          (lower (car forms) (cdr forms))
          (list forms)))

    ;;> Stage a browser view or event handler. An optional leading list
    ;;> supplies server values by name or as (local-name server-expression).
    (define-syntax client
      (er-macro-transformer
        (lambda (form rename compare)
          (let ((parts (split-client (cdr form))))
            (list (rename 'make-handler)
                  (list (rename 'quote) (car parts))
                  (cons (rename 'list) (cdr parts)))))))

    ;;> Stage an event handler using the same syntax as browser SXML.
    (define-syntax action
      (syntax-rules ()
        ((_ expr rest ...) (make-handler '(expr rest ...) '()))))

    (define-record-type <directive>
      (make-directive kind expression)
      directive?
      (kind directive-kind)
      (expression directive-expression))

    ;;> Synchronize a value or checked attribute with a browser variable.
    (define-syntax bind
      (syntax-rules () ((_ variable) (make-directive 'bind 'variable))))
    ;;> Watch browser text, SXML or a supported DOM property in a page template.
    (define-syntax reactive
      (syntax-rules () ((_ expression) (make-directive 'reactive 'expression))))
    (define (writer kind key)
      (or (case kind
            ((bind) (case key ((value) 'sync-value!) ((checked) 'sync-checked!) (else #f)))
            ((reactive)
             (case key
               ((#f) 'bind-sxml!) ((value) 'bind-value!) ((checked) 'bind-checked!)
               ((hidden) 'bind-hidden!) ((disabled) 'bind-disabled!) (else #f)))
            (else #f))
          (error "define-page: unsupported reactive binding" kind key)))

    (define (tagged? form tag)
      (and (pair? form) (eq? (car form) tag)))

    (define (event-name key)
      (let ((name (symbol->string key)))
        (and (> (string-length name) 2)
             (string-ci=? (substring name 0 2) "on")
             (string-downcase (substring name 2 (string-length name))))))

    ;; Inspect the literal template once. Never run the request handler here.
    (define (page-bindings template factories services declarations)
      (define actions '())
      (define main? #f)
      (define bindings '())
      (define ids '())
      (define (register! handler)
        (unless (assoc handler bindings)
          (let ((marker (string-append "data-rr-" (number->string (+ 1 (length bindings))))))
            (set! bindings (cons (cons handler marker) bindings)))))
      (define (directive! key value)
        (and (tagged? value 'unquote)
             (let ((form (cadr value)))
               (and (pair? form) (memq (car form) '(bind reactive))
                    (begin
                      (unless (and (= (length form) 2)
                                   (or (not (eq? (car form) 'bind)) (symbol? (cadr form))))
                        (error "define-page: invalid reactive expression" form))
                      (register! (list (writer (car form) key) (cadr form)))
                      #t)))))
      (define (attribute field)
        (let ((key (car field)) (value (and (pair? (cdr field)) (cadr field))))
          (cond
            ((and (eq? key 'id) (string? value))
             (set! ids (cons value ids)))
            ((event-name key)
             (unless (and (tagged? value 'unquote) (or (tagged? (cadr value) 'client) (tagged? (cadr value) 'action)))
               (error "define-page: expected a client expression" key))
             (let ((form (cadr value)))
               (register! (cons key (if (tagged? form 'action) (cdr form)
                                        (car (split-client (cdr form))))))))
            (else (directive! key value)))))
      ;; Register only direct references on literal forms. Never choose a
      ;; service by looking up an arbitrary name from a request.
      (define (discover-form node)
        (let* ((attrs (cdr (cadr node)))
               (action (assq 'action attrs))
               (value (and action (cadr action))))
          (when (and (tagged? value 'unquote) (symbol? (cadr value)))
            (for-each
              (lambda (service)
                (when (string=? (service-name service) (symbol->string (cadr value)))
                  (when (or (assq 'method attrs) (assq 'enctype attrs) (assq 'onsubmit attrs))
                    (error "service form: omit method, enctype and onsubmit"))
                  (let ((key (form-key (service-name service) (map cdr actions))))
                    (set! actions (cons (cons service key) actions)))))
              services))))
      (define (visit node)
        (when (pair? node)
          (when (tagged? node 'main) (set! main? #t))
          (when (and (tagged? node 'form) (pair? (cdr node)) (tagged? (cadr node) '@))
            (discover-form node))
          (cond
            ((tagged? node '@) (for-each attribute (cdr node)))
            ((tagged? node 'unquote)
             (let ((form (cadr node)))
               (cond ((tagged? form 'client)
                      (register! (list 'mount (inline-view (car (split-client (cdr form)))))))
                     ((tagged? form 'boundary)
                      (unless (and (= (length form) 3) (pair? (car (cddr form)))
                                   (memq (car (car (cddr form))) (map factory-name factories)))
                        (error "boundary: expected fallback and component call"))
                      (register! (list 'mount (inline-view
                        (protected-forms (cadr form) (car (cddr form)))))))
                     ((and (pair? form) (memq (car form) (map factory-name factories)))
                      (register! (factory-binding form)))
                     (else (directive! #f node)))))
            ((tagged? node 'unquote-splicing) #f)
            (else (for-each visit (cdr node))))))
      ;; Inspect the literal body of a layout defined in this application.
      ;; Only follow calls in template position, never execute a server helper.
      (define (layout-body name)
        (let find ((rest declarations))
          (and (pair? rest)
               (let ((d (car rest)))
                 (if (and (tagged? d 'define) (tagged? (cadr d) name))
                     (car (reverse d))
                     (find (cdr rest)))))))
      (define (scan form seen)
        (cond ((or (tagged? form 'quasiquote) (tagged? form 'quote))
               (visit (cadr form)))
              ((tagged? form 'if) (for-each (lambda (branch) (scan branch seen)) (cddr form)))
              ((and (list? form) (pair? form) (pair? (cdr form)))
               (let ((body (and (not (memq (car form) seen)) (layout-body (car form)))))
                 (when body (scan body (cons (car form) seen))))
               (scan (car (reverse form)) seen))))
      (scan template '())
      (values (reverse bindings) ids actions main?))

    ;; Only markers for precompiled handlers can reach the serialized page.
    (define (render-page page request bindings module renderer render-form navigate?)
      (define (form-service node)
        (and (tagged? node 'form) (pair? (cdr node)) (tagged? (cadr node) '@)
             (let ((action (assq 'action (cdr (cadr node)))))
               (and action (service? (cadr action)) (cadr action)))))
      (define (marker handler data)
        (let ((binding (assoc handler bindings)))
          (unless binding (error "define-page: unexpected binding" (car handler)))
          (list (string->symbol (cdr binding))
                (if (null? data) "" (service-result (list->vector data))))))
      (define (property key value)
        (marker (list (writer (directive-kind value) key) (directive-expression value)) '()))
      (define (attribute field)
        (let ((key (car field)) (value (and (pair? (cdr field)) (cadr field))))
          (cond
            ((event-name key)
             (unless (handler? value) (error "define-page: unexpected event attribute" key))
             (marker (cons key (handler-forms value)) (handler-data value)))
            ((directive? value) (property key value))
            ((and (eq? key 'class) (not (string? value))) (list key (class-value value)))
            (else field))))
      ;; Keep each range delimited even when a component returns zero or
      ;; several siblings. The end template carries this instance's inputs.
      (define (mount handler data)
        (define field
          (marker handler (map (lambda (arg) (if (style? arg) (class-value arg) arg)) data)))
        (define html (preview renderer (symbol->string (car field)) (cadr field)))
        ;; The same marker number can designate different factories on two
        ;; pages. Keep the identity and serialized props in the shared shell.
        (define view (cadr handler))
        (define attrs
          (append (list field)
                  (if navigate?
                      (list (list 'data-rr-component
                                  (if (tagged? view 'let) (host:inline-identity (program-source (list view)))
                                      (symbol->string (car view))))) '())
                  (if html '((data-rr-hydrate "")) '())))
        (append (if html (cons '(*COMMENT* "rr:start") html) '())
                (list (list 'template (cons '@ attrs) ""))))
      (define (children node)
        (cond
          ((form-service node) =>
           (lambda (service) (children (render-form node (service-name service)))))
          ((handler? node)
           (mount (list 'mount (inline-view (handler-forms node))) (handler-data node)))
          ((directive? node)
           (let ((form (directive-expression node)))
             (if (eq? (directive-kind node) 'mount)
                 (mount (factory-binding form) (cdr form))
                 (list (list 'template (list '@ (property #f node)) "")))))
          ((not (pair? node)) (list node))
          ((tagged? node '@) (list (cons '@ (map attribute (cdr node)))))
          ((symbol? (car node))
           (list (cons (car node) (apply append (map children (cdr node))))))
          (else (apply append (map children node)))))
      (define (visit node)
        (let ((result (children node)))
          (if (and (pair? result) (null? (cdr result))) (car result) result)))
      (define (script)
        (let ((data ((page-initialize page) request)))
          (cond (navigate?
                 `(script (@ (type "module") (data-rr-navigation "")
                             (src ,(string-copy (client-url module)))) ""))
                ((null? data) (client-script module))
                (else
                 `(script (@ (type "module") (src ,(string-copy (client-url module)))
                             (data-rr-setup ,(service-result (list->vector data)))) "")))))
      (define (add-script children)
        (cond
          ((null? children) (list (script)))
          ((tagged? (car children) 'body)
           (cons (append (car children) (list (script))) (cdr children)))
          (else (cons (car children) (add-script (cdr children))))))
      (let ((result ((page-render page) request)))
        (if (host:response-p result) result
            (let ((tree (visit result)))
              (html-response
                (page-styles
                  (cond ((not module) tree)
                        ((tagged? tree 'html) (cons 'html (add-script (cdr tree))))
                        (else (list tree (script)))))
                200)))))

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

    ;; Neither request data nor server lexical bindings enter this program.
    ;; Each branch receives its own vector of inputs at request time.
    (define (render-program used libraries bindings)
      (define (server-imports specs)
        (if (null? specs) '()
            (let ((spec (car specs)) (rest (server-imports (cdr specs))))
              (if (or (resource-import? spec)
                      (member spec '((reactive) (reactive dom) (ocotillo javascript)
                                     (ocotillo futures))))
                  rest (cons spec rest)))))
      (define (server-body forms)
        (cond ((member '(browser-only) forms) '((error "browser-only")))
              ((tagged? (car forms) 'import) (cdr forms))
              (else forms)))
      (define (branches rest)
        (if (null? rest) '()
            (let* ((binding (car rest)) (handler (car binding))
                   (tail (branches (cdr rest))))
              (if (eq? (car handler) 'mount)
                  (let ((view (cadr handler)))
                    (cons `((string=? rr:marker ,(cdr binding))
                            ,(if (tagged? view 'let)
                                 (inline-view (server-body (cddr view))) view))
                          tail))
                  tail))))
      `((import (scheme base) (roadrunner snapshot) ,@(server-imports libraries))
        (define (render rr:marker rr:props)
          ,@(map (lambda (f)
                   `(define (,(factory-name f) ,@(factory-args f))
                      ,@(server-body (factory-body f)))) used)
          (cond ,@(branches bindings) (else (error "unknown mount"))))))

    (define (program-source forms)
      (let ((out (open-output-string)))
        (for-each (lambda (form) (write form out) (newline out)) forms)
        (get-output-string out)))

    (define (page-module page services bindings ids factories forms? navigate?)
      (define setup (page-setup page))
      (define imports (and (pair? setup) (tagged? (car setup) 'import)))
      (define body (if imports (cdr setup) setup))
      (define mounts? (assoc 'mount (map car bindings)))
      (define expressions (cons body (map (lambda (binding) (cdar binding)) bindings)))
      ;; Include only factories reachable from this page, including helpers.
      (define (reachable pending forms)
        (let loop ((rest pending) (unused '()))
          (cond ((null? rest) '())
                ((mentions? forms (symbol->string (factory-name (car rest))))
                 (let ((f (car rest)))
                   (cons f (reachable (append unused (cdr rest))
                                      (cons (factory-body f) forms)))))
                (else (loop (cdr rest) (cons (car rest) unused))))))
      ;; Imports belong to the compiled module, even when declared next
      ;; to the component that uses them. Skip unused components entirely.
      (define used (if mounts? (reachable factories expressions) '()))
      (define (has-import? forms)
        (and (pair? forms) (tagged? (car forms) 'import)))
      (define (component-imports server?)
        (let loop ((rest used) (specs (if imports (cdar setup) '())))
          (if (null? rest) specs
              (let ((forms (factory-body (car rest))))
                (loop (cdr rest)
                      (if (and (has-import? forms)
                               (not (and server? (member '(browser-only) forms))))
                          (append specs (cdar forms)) specs))))))
      (define libraries (component-imports #f))
      (define definitions
        (map (lambda (f)
               (let ((forms (factory-body f)))
                 `(define (,(factory-name f) ,@(factory-args f))
                    ,@(view-body (if (has-import? forms) (cdr forms) forms)))))
             used))
      (define all-forms (append definitions expressions))
      (define (referenced names)
        (cond ((null? names) '())
              ((mentions? all-forms (car names))
               (cons (car names) (referenced (cdr names))))
              (else (referenced (cdr names)))))
      (define proxies (referenced (map service-name services)))
      (define elements (referenced ids))
      (define hooks (resource-hooks (cons 'import libraries)))
      (define (read-props node attribute)
        `(rr:rpc-decode
           (rr:json-read (open-input-string (.getAttribute ,node ,attribute)))))
      (define (listener binding)
        (define handler (car binding))
        (define event-type (event-name (car handler)))
        (define attach
          ;; Mount setup outside the parent watch. Reading a reactive value
          ;; during initialization must never subscribe the whole factory.
          (cond ((eq? (car handler) 'mount)
                  (let* ((view (cadr handler))
                        (name (if (tagged? view 'let) (page-name page)
                                  (symbol->string (car view)))))
                   `(rr:hydrate-sxml! rr:node
                      (rr:boundary
                        (lambda (reason) (rr:unhandled ,name reason))
                        (rr:component 0 (lambda ()
                          ,(if (tagged? view 'let)
                               (inline-view (view-body (cddr view)))
                               view)))))))
                (event-type
                 `(.addEventListener rr:node ,event-type (lambda (event) ,@(cdr handler))))
                (else
                 `(,(string->symbol (string-append "rr:" (symbol->string (car handler))))
                   rr:node ,(cadr handler)))))
        (define mount
          (if navigate?
              `(set! rr:node.rrDispose ,attach)
              attach))
        `(.forEach (.querySelectorAll ,(if navigate? 'rr:root 'document) ,(string-append "[" (cdr binding) "]"))
           (lambda (rr:node . rr:ignored)
             ,(if (mentions? handler "rr:props")
                  `(let ((rr:props ,(read-props 'rr:node (cdr binding))))
                     ,mount)
                  mount))))
      (define (needs-dom? rest)
        (and (pair? rest)
             (or (not (event-name (car (caar rest)))) (needs-dom? (cdr rest)))))
      (define program
        `(,@(map (lambda (id)
                     `(define ,(string->symbol id) (.getElementById document ,id))) elements)
            ,@(if (mentions? setup "rr:props")
                  `((define rr:props
                      ,(read-props '(.querySelector document "script[data-rr-setup]")
                                   "data-rr-setup")))
                  '())
            ,@(if mounts?
                  '((define (rr:unhandled name reason)
                      (.error (js-global "console") name
                        (if (error-object? reason) (error-object-message reason) "Component failed"))
                      '(p "This component could not be displayed."))) '())
            ,@definitions
            ,@body
            ,@(map listener bindings)))
      (let check ((names (append proxies elements '("event" "document"))))
        (unless (null? names)
          (when (member (car names) (cdr names))
            (error "define-page: ambiguous browser binding" (car names)))
          (check (cdr names))))
      (values
        (compile-module forms? '()
          (string-append "/_rr/" (page-name page) ".mjs")
          (style-program `((import (scheme base) (ocotillo javascript) (ocotillo futures)
                    ,@(if (needs-dom? bindings) '((prefix (reactive dom) rr:)) '())
                    ,@(if (mentions? expressions "rr:props")
                          '((prefix (only (roadrunner wire) rpc-decode) rr:)
                            (prefix (only (srfi 180) json-read) rr:)) '())
                    ,@(if mounts? '((reactive) (reactive dom)) '())
                    ,@(if (mentions? all-forms "css-vars") '((roadrunner variables)) '())
                    ,@libraries
                    ,@(if (null? proxies) '() (cdr (rpc-imports hooks))))
            (define document (js-global "document"))
            ,@(map (lambda (name)
                     `(define ,(string->symbol name) (rpc:remote-service ,name ,@hooks))) proxies)
            ,@(if navigate?
                  ;; Resolve element references anew even when the ES module is cached.
                  `((define (rr:visit rr:first?)
                      (define rr:root (if rr:first? document (.querySelector document "main")))
                      ,@program)
                    rr:visit)
                  program))))
        (and mounts?
             (host:compile-renderer (page-name page)
               (program-source (style-program (render-program used (component-imports #t) bindings)))))))

    (define (page-routes page services factories declarations styled)
      (let-values (((bindings ids actions main?) (page-bindings (page-template page) factories services declarations)))
        (define staged? (or (pair? bindings) (pair? (page-setup page))))
        ;; Only component roots have a well-defined disposal lifetime.
        (define navigate?
          (and main? (null? (page-setup page))
               (let check ((rest bindings))
                 (or (null? rest)
                     (and (eq? (car (caar rest)) 'mount) (check (cdr rest)))))))
        (let-values (((module renderer)
                      (cond (staged?
                             (page-module page services bindings ids factories
                                          (or navigate? (pair? actions)) navigate?))
                            ((or main? (pair? actions))
                             (values (compile-module #t '()
                               (string-append "/_rr/" (page-name page) ".mjs") '()) #f))
                            (else (values #f #f)))))
          (define (render request submitted state field message lookup)
            (styled (lambda ()
              (render-page page request bindings module renderer
                (form-renderer (map cdr actions) submitted state field message lookup)
                navigate?))))
          (define (form-message value)
            (if (string? value) value "Submitted."))
          (define (entry action)
            (let ((service (car action)))
              (make-tuple (cdr action) (list->python-list (service-fields service))
                          (invoke-service service form-message))))
          (append
            (if module (list (client-route module)) '())
            (if (null? actions) '()
                (list (host:form-route (page-path page)
                        (list->python-list (map entry actions)) render)))
            (list (get (page-path page)
                       (lambda (request) (render request #f #f #f #f #f))))))))

    (define (build-app items declarations)
      (define (select predicate)
        (let loop ((rest items))
          (cond ((null? rest) '())
                ((predicate (car rest)) (cons (car rest) (loop (cdr rest))))
                (else (loop (cdr rest))))))
      (define services (select service?))
      (define factories (select factory?))
      (with-page-styles (select styles?)
        (lambda (sheet styled)
          (define (routes item)
            (cond ((service? item) (list (service-route item)))
                  ((or (factory? item) (styles? item)) '())
                  ((page? item) (page-routes item services factories declarations styled))
                  (else (list item))))
          (make-app (append (if sheet (list sheet) '()) (apply append (map routes items)))))))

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
      (compile-module #f roots path forms))
    (define (compile-module forms? roots path forms)
      (let ((url (string-copy (require-string "client-module" path))))
        (let ((code (host:compile-client url (if (and forms? (null? forms)) "" (program-source forms))
                      (list->python-list
                        (map (lambda (root) (require-string "library root" root)) roots)) forms?)))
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
    (define (html-response tree status)
      (let ((html (srl:sxml->html-noindent tree)))
        (make-response status '(("Content-Type" . "text/html; charset=utf-8"))
          (if (tagged? tree 'html) (string-append "<!doctype html>" html) html))))

    ;;> Serialize \var{tree} with Ocotillo's \code{(sxml serializer)} and return
    ;;> UTF-8 HTML. An explicit html root receives an HTML5 doctype. Status defaults to 200.
    (define sxml-response
      (case-lambda
        ((tree) (sxml-response tree 200))
        ((tree status) (html-response (style-response tree) status))))))
