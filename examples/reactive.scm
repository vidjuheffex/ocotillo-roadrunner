;; Run with uv run --extra reactive roadrunner dev examples/reactive.scm. Each tab owns its state and history.
(import (scheme base) (roadrunner))

(define-app app
  ;; Only this procedure runs on the server. The client awaits its result.
  (define-service (welcome who)
    (unless (string? who) (error "Expected a name"))
    (string-append "Welcome, " who "!"))

  ;; Everything in this component runs in the browser. welcome is its server call.
  (define-client (greeting)
    (define-reactive name "Visitor")
    (define-reactive excited? #f)
    ;; Each reply pairs a stable numeric ID with the text returned by welcome.
    (define-reactive replies '())
    ;; Allocate IDs outside undo history. Repeated greetings are distinct rows.
    (define-transient next-id 0)
    (define (remember! text)
      (set! next-id (+ next-id 1))
      (set! replies (cons (list next-id text) replies)))
    ;; A note lives in the input. Its row keeps the same key when moved.
    (define (reply-row reply)
      `(li (@ (key ,(car reply)))
         ,(car (cdr reply))
         (input (@ (aria-label "Note") (placeholder "Local note")))))
    ;; Read the latest list after the request completes, even for overlapping clicks.
    ;; Send twice, then reverse the rows. A note should move with its original reply.
    (define (send! event)
      (let ((reply (guard (e (else "Request failed")) (await (welcome name)))))
        (remember! reply)))
    ;; Group both assignments so a single Undo restores the form.
    (define (reset! event)
      (batch (set! name "Visitor") (set! excited? #f)))
    ;; The final expression describes the current view. Edits rerun it with the same state.
    `(div
       ;; bind also updates the inputs when Reset or Undo changes their variables.
       (label "Name " (input (@ (id "person") (value ,(bind name)))))
       (label (input (@ (id "excited") (type "checkbox") (checked ,(bind excited?))))
              " Exclaim")
       (button (@ (id "reset")
                  (disabled ,(and (string=? name "Visitor") (not excited?)))
                  (onclick ,reset!)) "Reset")
       (button (@ (onclick ,(lambda (event) (undo)))) "Undo")
       (p (output (@ (id "greeting")) "Hello, " ,name ,(if excited? "!" ".")))
       ;; Pass the procedure itself so the browser calls it only on click.
       (button (@ (onclick ,send!)) "Send")
       (button (@ (onclick ,(lambda (event) (set! replies (reverse replies))))) "Reverse")
       ;; Keyed rows retain their notes on moves. Removing a row discards its note.
       ,(if (pair? replies)
            `(section (h2 "Server replies") (ul ,@(map reply-row replies)))
            '())))

  (define-page (index)
    `(html
       (head (title "Reactive greeting"))
       (body ,(greeting)))))

(serve app)
