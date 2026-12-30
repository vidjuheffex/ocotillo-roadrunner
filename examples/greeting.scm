(import (scheme base) (roadrunner))

(define-app app
  (define-service (greet name)
    (unless (string? name) (error "Expected a name"))
    (string-append "Hello, " name "!"))

  (define-page (home request) "/"
    `(html
       (head (title "Greeting"))
       (body
         (label "Name " (input (@ (id "name"))))
         (button
           (@ (onclick
                ,(client
                   (set! reply.textContent
                     (guard (e (else "Could not greet you."))
                       (await (greet name.value)))))))
           "Greet")
         (output (@ (id "reply")) " ")))))

(serve app)
