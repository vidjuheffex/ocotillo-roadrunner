;; Enter a name and click Greet. The page stays open while the browser calls Scheme.
(import (scheme base) (roadrunner))

(define-app app
  ;; Expose this server procedure to the page. Validate browser input here.
  (define-service (greet name)
    ;; Anyone can call this endpoint directly, so check the argument on the server.
    (unless (string? name) (error "Expected a name"))
    (string-append "Hello, " name "!"))

  ;; index serves /. Literal IDs become browser bindings inside the event lambda.
  (define-page (index)
    `(html
       (head (title "Greeting"))
       (body
         ;; The browser reads name.value at click time, after the visitor has typed.
         (label "Name " (input (@ (id "name"))))
         (button
           (@ (onclick
                ;; Await the generated service call and display its result as text.
                ,(lambda (event)
                   (set! reply.textContent
                     ;; guard supplies a message if the request fails. await resumes when it finishes.
                     (guard (e (else "Could not greet you."))
                       (await (greet name.value)))))))
           "Greet")
         ;; Writing textContent keeps names such as <Ada> as plain text.
         (output (@ (id "reply")) " ")))))

(serve app)
