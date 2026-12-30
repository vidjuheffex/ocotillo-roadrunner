;; Keep class lists identical during server rendering and browser updates.
(define-library (roadrunner classes)
  (export class-names join-classes)
  (import (scheme base))
  (begin
    (define (class-names value)
      (join-classes value (lambda (item) #f) #f))

    (define (join-classes value style? resolve)
      (define (add item names)
        (cond ((or (not item) (null? item)) names)
              ((style? item) (add (resolve item) names))
              ((string? item)
               (if (or (string=? item "") (member item names)) names (cons item names)))
              ((list? item)
               (let loop ((rest item) (out names))
                 (if (null? rest) out (loop (cdr rest) (add (car rest) out)))))
              (else (error "class: expected a string, style, list or #f" item))))
      (let loop ((names (add value '())) (text ""))
        (if (null? names) text
            (loop (cdr names)
                  (if (string=? text "") (car names)
                      (string-append (car names) " " text))))))))
