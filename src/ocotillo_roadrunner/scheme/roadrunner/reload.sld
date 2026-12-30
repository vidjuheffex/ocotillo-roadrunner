;; Development only. Each compiled module owns its own Scheme runtime.
;; Cross the generation boundary only with values the wire codec understands.
(define-library (roadrunner reload)
  (export retained)
  (import (scheme base) (ocotillo javascript) (only (reactive) on-dispose)
          (reactive dom) (roadrunner wire) (only (srfi 180) json-read json-write))
  (begin
    (define (encode value)
      (guard (reason (else #f))
        (let ((out (open-output-string)))
          (json-write (rpc-encode value) out)
          (get-output-string out))))

    (define (restore key initial)
      (guard (reason (else initial))
        (let ((saved (and key ((js-global "__rrRestore") key))))
          (if saved (rpc-decode (json-read (open-input-string saved))) initial))))

    (define (register key read)
      (when key
        (let ((remove! ((js-global "__rrRegister") key (lambda () (encode (read))))))
          ((on-dispose) (lambda () (remove!))))))

    ;; Evaluate the initializer once. Include its value to detect changed props.
    (define-syntax retained
      (syntax-rules ()
        ((_ site (declare name expression))
         (begin
           (define initial expression)
           (define key (encode (list site (component-path) initial)))
           (declare name (restore key initial))
           (define cleanup (register key (lambda () name)))))))))
