(import (scheme base) (roadrunner))

(define-service (greet name)
  (unless (string? name) (error "Expected a name"))
  (string-append "Hello, " name "!"))

(define greeting
  (service-module "/greeting.mjs" (greet)
    (import (scheme base) (ocotillo javascript) (ocotillo futures))
    (define document (js-global "document"))
    (define input (.getElementById document "name"))
    (define button (.getElementById document "send"))
    (define output (.getElementById document "reply"))
    (.addEventListener button "click"
      (lambda (event)
        (guard (e (else (set! output.textContent "Could not greet you.")))
          (set! output.textContent (await (greet input.value))))))))

(define app
  (make-app
    (list
      (service-route greet)
      (client-route greeting)
      (get "/" (lambda (request)
        (sxml-response
          `(html (head (title "Greeting"))
                 (body
                   (label "Name " (input (@ (id "name"))))
                   (button (@ (id "send")) "Greet")
                   (output (@ (id "reply")))
                   ,(client-script greeting)))))))))

(serve app)
