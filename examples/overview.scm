(import (scheme base) (roadrunner))

(define-app app
  ;; Roadrunner exposes greet as POST /_rpc/greet.
  ;; Anyone can call it, so check the argument on the server.
  (define-service (greet name)
    (unless (string? name) (error "Expected a name"))
    (string-append "Hello, " name "!"))

  ;; Each greeting component has its own input and reply.
  (define-client (greeting)
    (define-reactive name "")
    (define-reactive reply "")

    ;; The click runs in the browser. Calling greet sends the name
    ;; to the server. When the answer arrives, set! updates the output.
    (define (send! event)
      (set! reply (guard (e (else "Could not reach the server."))
                    (await (greet name)))))

    ;; bind keeps name in sync with what the visitor types.
    `(div
       (label "Name " (input (@ (value ,(bind name)))))
       (button (@ (onclick ,send!)) "Greet")
       (output ,reply)))

  ;; The page named index handles GET /. The server renders the
  ;; initial HTML, then the browser connects the click handler.
  (define-page (index)
    `(html
       (head (title "Greeting"))
       (body ,(greeting)))))

(serve app)
