(import (scheme base) (roadrunner))

(define-app app
  (define-page (index)
    (client
      (import (scheme char))
      (define points 0)
      (define (render!)
        (set! score.textContent
              (string-append (string-upcase "score") " " (number->string points))))
      (render!))
    `(html
       (head (title "Score"))
       (body
         (output (@ (id "score")) "0")
         (button (@ (onclick ,(client (set! points (+ points 1)) (render!)))) "Add")
         (button (@ (onclick ,(client (set! points 0) (render!)))) "Reset")))))

(serve app)
