(define-library (roadrunner)
  (export make-app route get post put patch delete static-route serve
          request-method request-path request-path-param
          request-query-values request-query-param
          request-header-values request-header
          request-body request-body-text
          make-response text-response sxml-response)
  (import (scheme base) (scheme case-lambda)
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

    (define (route method path handler)
      (unless (procedure? handler) (error "route: expected a procedure" handler))
      (host:make-route (require-string "route" method)
                       (require-string "route" path) handler))
    (define (get path handler) (route "GET" path handler))
    (define (post path handler) (route "POST" path handler))
    (define (put path handler) (route "PUT" path handler))
    (define (patch path handler) (route "PATCH" path handler))
    (define (delete path handler) (route "DELETE" path handler))
    (define (static-route prefix directory)
      (host:static-route (require-string "static-route" prefix)
                         (require-string "static-route" directory)))

    (define make-app
      (case-lambda
        ((routes) (make-app routes 1048576))
        ((routes max-body-bytes)
         (host:make-app (list->python-list routes) max-body-bytes))))
    (define serve
      (case-lambda
        ((app) (serve app "127.0.0.1" 8000))
        ((app host port) (host:serve app (require-string "serve" host) port))))

    (define request-method host:request-method)
    (define request-path host:request-path)
    (define request-body host:request-body)
    (define request-body-text host:request-body-text)
    (define (request-path-param request name)
      (host:request-path-param request (require-string "request-path-param" name)))
    (define (request-query-values request name)
      (python-list->list
        (host:request-query-values request (require-string "request-query-values" name))))
    (define (request-header-values request name)
      (python-list->list
        (host:request-header-values request (require-string "request-header-values" name))))
    (define (first-or-false values)
      (if (null? values) #f (car values)))
    (define (request-query-param request name)
      (first-or-false (request-query-values request name)))
    (define (request-header request name)
      (first-or-false (request-header-values request name)))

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

    (define text-response
      (case-lambda
        ((text) (text-response text 200))
        ((text status)
         (make-response status '(("Content-Type" . "text/plain; charset=utf-8"))
                        (require-string "text-response" text)))))
    (define sxml-response
      (case-lambda
        ((tree) (sxml-response tree 200))
        ((tree status)
         (make-response status '(("Content-Type" . "text/html; charset=utf-8"))
                        (let ((html (srl:sxml->html-noindent tree)))
                          (if (and (pair? tree) (eq? (car tree) 'html))
                              (string-append "<!doctype html>" html)
                              html))))))))
