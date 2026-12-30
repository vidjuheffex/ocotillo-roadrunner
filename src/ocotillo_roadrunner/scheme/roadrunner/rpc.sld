;;> Browser-side procedures for explicitly exposed Roadrunner services.
(define-library (roadrunner rpc)
  (export remote-service)
  (import (scheme base) (only (srfi 180) json-write)
          (ocotillo fetch) (ocotillo futures) (ocotillo javascript))
  (begin
    (define (wire-value value)
      (if (or (string? value) (boolean? value)
              (and (exact-integer? value)
                   (<= -9007199254740991 value 9007199254740991)))
          value
          (error "remote-service: unsupported value")))

    ;;> Return a browser procedure that calls the named service on this origin.
    ;;> Each invocation returns a future. Awaiting it raises on HTTP failure.
    (define (remote-service name)
      (define location (js-global "location"))
      (define url (string-append location.origin "/_rpc/" name))
      (define identifier ((js-global "RegExp") "^[A-Za-z_][A-Za-z0-9_-]*$"))
      (unless (.test identifier name)
        (error "remote-service: invalid name"))
      (lambda args
        (let ((out (open-output-string)))
          (json-write (list->vector (map wire-value args)) out)
          (async
            (let ((reply (fetch url
                           `((method . "POST")
                             (redirect . error)
                             (headers . (("content-type" . "application/json")))
                             (body . ,(get-output-string out))))))
              (if (response-ok? reply)
                  (wire-value (response-json reply))
                  (error "remote-service: HTTP failure" name (response-status reply))))))))))
