(import (scheme base) (roadrunner))

(define-app app
  (define-client (bad n)
    (if (= n 0) (error "No zero") `(p ,n)))

  (define-client (timed label)
    (define (log! prefix)
      (set! logbook.textContent (string-append logbook.textContent prefix label)))
    (on-mount (log! "+"))
    (on-dispose (log! "-"))
    `(li ,label))

  (define-client (rows)
    (define-reactive names '("A" "B"))
    (define (row name) (keyed name (timed name)))
    `(section
       (button (@ (onclick ,(lambda (e) (set! names (reverse names))))) "Move")
       (button (@ (onclick ,(lambda (e) (set! names (cdr names))))) "Drop")
       (ul ,@(map row names))))

  (define-client (mount-error)
    (on-mount (error "Mount failed"))
    '(p "Before mount"))

  (define-client (nested)
    (boundary (lambda (outer) '(p "Outer caught"))
      (boundary (lambda (inner) (error "Bad fallback")) (bad 0))))

  (define-page (index)
    `(html (body
       (output (@ (id "logbook")) "")
       ,(boundary (lambda (e) '(p "Invalid argument")) (bad 0))
       ,(bad 0)
       ,(boundary (lambda (e) '(p "Failed to mount")) (mount-error))
       ,(nested)
       ,(rows)))))
(serve app)
