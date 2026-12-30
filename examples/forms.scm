;; Run with roadrunner dev examples/forms.scm. Try turning JavaScript off.
(import (scheme base) (roadrunner))

(define-app app
  ;; This demo keeps signups in memory until the server restarts.
  (define subscribers '())
  (define-service (subscribe email)
    ;; Both submission paths run this check. Use invalid for a public field error.
    (cond
      ((not (string? email)) (invalid 'email "Enter an email address."))
      ((member email subscribers) (invalid 'email "Already subscribed."))
      ((not (memv #\@ (string->list email))) (invalid 'email "Include an @ sign."))
      (else
       (set! subscribers (cons email subscribers))
       (string-append "Subscribed " email "."))))

  (define-page (index)
    `(html
       (head
         (title "Newsletter")
         ;; The form exposes its state as an attribute. Styling is optional.
         (style "body { max-width: 30rem; margin: 12vh auto; padding: 1rem;
                        font: 1.1rem/1.5 system-ui; color: #25283d }
                 form, label { display: grid; gap: .7rem }
                 input, button { font: inherit; padding: .6rem; border-radius: .4rem }
                 input { border: 1px solid #757575 }
                 button { border: 0; color: white; background: #4137aa; cursor: pointer }
                 button:disabled { opacity: .6; cursor: progress }
                 [aria-invalid] { border-color: #a21c35 }
                 [data-rr-state=invalid], [data-rr-state=error] { color: #a21c35 }
                 [data-rr-state=success] { color: #126042 }"))
       (body
         (h1 "Newsletter")
         ;; The action is the service itself. The name matches its parameter.
         ;; Roadrunner adds POST, a live status message and pending state.
         (form (@ (action ,subscribe))
           (label "Email " (input (@ (name "email") (required "required"))))
           (button "Subscribe"))))))

(serve app)
