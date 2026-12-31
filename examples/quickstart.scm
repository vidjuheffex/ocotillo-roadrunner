(import (scheme base) (roadrunner))

(define-app app
  (define-client (counter)
    (define-reactive count 0)
    `(button
       (@ (onclick
            ,(lambda (e)
               (set! count
                 (+ count 1)))))
       "Clicks " ,count))

  (define-page (index)
    `(html
       (body ,(counter) ,(counter)))))

(serve app)
