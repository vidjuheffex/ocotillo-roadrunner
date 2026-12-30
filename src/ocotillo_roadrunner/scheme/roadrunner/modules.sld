(define-library (roadrunner modules)
  (export program-source client-module compile-client-module compile-module
          client-route client-script client-url)
  (import (scheme base) (scheme case-lambda) (scheme write)
          (only (roadrunner http) require-string make-response)
          (only (ocotillo python) list->python-list)
          (prefix (only ocotillo_roadrunner.staging compile-client client-url) host:)
          (prefix (only ocotillo_roadrunner.transport module-route) host:))
  (begin
    (define (program-source forms)
      (let ((out (open-output-string)))
        (for-each (lambda (form) (write form out) (newline out)) forms)
        (get-output-string out)))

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
                     (data-initial ,(require-string "client-script" initial))) ""))))))
