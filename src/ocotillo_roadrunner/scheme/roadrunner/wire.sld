;;> Shared Scheme value codec for Roadrunner services.
(define-library (roadrunner wire)
  (export rpc-encode rpc-decode register-rpc-record!)
  (import (scheme base))
  (begin
    (define-record-type codec
      (make-codec predicate fields constructor)
      codec?
      (predicate matches?)
      (fields project)
      (constructor construct))
    (define codecs '())

    ;;> Register a stable type name, predicate, record-to-list procedure and
    ;;> constructor on both targets. Only registered constructors are called.
    (define (register-rpc-record! name predicate fields constructor)
      (unless (and (string? name) (positive? (string-length name))
                   (procedure? predicate) (procedure? fields) (procedure? constructor)
                   (not (assoc name codecs)))
        (error "RPC: invalid or duplicate record registration" name))
      (set! codecs (cons (cons name (make-codec predicate fields constructor)) codecs)))

    (define (scalar? value)
      (or (string? value) (boolean? value)
          (and (exact-integer? value) (<= -9007199254740991 value 9007199254740991))))

    ;;> Encode a bounded tree, preserving proper lists and vectors distinctly.
    (define (rpc-encode value)
      (define (walk x depth)
        (define (children xs)
          (map (lambda (item) (walk item (+ depth 1))) xs))
        (when (> depth 32) (error "RPC: value too deep"))
        (cond
          ((scalar? x) x)
          ((vector? x) (list->vector (cons "vector" (children (vector->list x)))))
          ((list? x) (list->vector (cons "list" (children x))))
          (else
           (let find ((rest codecs))
             (when (null? rest) (error "RPC: unsupported value"))
             (let ((codec (car rest)))
               (if ((matches? (cdr codec)) x)
                   (list->vector
                     (cons "record" (cons (car codec) (children ((project (cdr codec)) x)))))
                   (find (cdr rest))))))))
      (walk value 0))

    ;;> Decode tagged values without resolving any name supplied by a peer as code.
    (define (rpc-decode value)
      (define (walk x depth)
        (define (children xs)
          (map (lambda (item) (walk item (+ depth 1))) xs))
        (when (> depth 32) (error "RPC: value too deep"))
        (cond
          ((scalar? x) x)
          ((and (vector? x) (> (vector-length x) 0))
           (let* ((parts (vector->list x)) (tag (car parts)) (data (cdr parts)))
             (cond
               ((equal? tag "list") (children data))
               ((equal? tag "vector") (list->vector (children data)))
               ((and (equal? tag "record") (pair? data) (string? (car data)))
                (let ((codec (assoc (car data) codecs)))
                  (unless codec (error "RPC: unknown record"))
                  (apply (construct (cdr codec)) (children (cdr data)))))
               (else (error "RPC: invalid tag")))))
          (else (error "RPC: invalid value"))))
      (walk value 0))))
