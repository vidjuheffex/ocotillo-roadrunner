;;> Browser-side procedures for explicitly exposed Roadrunner services.
(define-library (roadrunner rpc)
  (export remote-service)
  (import (scheme base) (roadrunner wire) (only (srfi 180) json-write)
          (ocotillo fetch) (ocotillo futures) (ocotillo javascript))
  (begin
    ;;> Return a browser procedure that calls the named service on this origin.
    ;;> Each invocation returns a future. Awaiting it raises on HTTP failure.
    (define (remote-service name . hooks)
      (define location (js-global "location"))
      (define url (string-append location.origin "/_rpc/" name))
      (define identifier ((js-global "RegExp") "^[A-Za-z_][A-Za-z0-9_-]*$"))
      (unless (.test identifier name)
        (error "remote-service: invalid name"))
      (lambda args
        (let* ((out (open-output-string))
               (register! (and (pair? hooks) ((car hooks))))
               (controller (and register! (make-abort-controller))))
          (json-write (list->vector (map rpc-encode args)) out)
          (when controller (register! (lambda () (abort! controller))))
          (async
            (let ((reply (fetch url
                           `((method . "POST")
                             (redirect . error)
                             (signal . ,(and controller (abort-controller-signal controller)))
                             (headers . (("content-type" . "application/json")))
                             (body . ,(get-output-string out))))))
              (if (response-ok? reply)
                  (rpc-decode (response-json reply))
                  (error "remote-service: HTTP failure" name (response-status reply))))))))))
