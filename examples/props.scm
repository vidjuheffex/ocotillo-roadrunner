;; Try /?name=Jason. Each request supplies fresh data to the same browser module.
(import (scheme base) (roadrunner))

(define-app app
  ;; who is a snapshot from the page request. Clicking changes only the punctuation.
  (define-client (greeting who)
    (define-reactive excited? #f)
    `(button (@ (onclick ,(lambda (event) (set! excited? (not excited?)))))
       "Hello, " ,who ,(if excited? "!" ".")))

  (define-page (index request)
    ;; This runs on the server. Omitting the name parameter gives the visitor a default greeting.
    (let ((name (or (request-query-param request "name") "Visitor")))
      `(html
         (head (title "Server values"))
         (body
           ;; Only pass values the visitor may see. The inputs travel in the HTML.
           ;; These arguments are evaluated on the server.
           ,(greeting name)
           ,(greeting "Friend")
           ;; Transfer name once. The browser builds the message and handles clicks.
           ;; In ((who name)), the browser would call this value who. Here both sides use name.
           ,(client (name)
              (define-reactive message (string-append "Welcome, " name))
              ;; Click to replace "Welcome, Jason" with "Jason" without contacting the server.
              `(button (@ (onclick ,(lambda (event) (set! message name))))
                 ,message)))))))

(serve app)
