;; Each call creates a separate counter in the browser.
(import (scheme base) (roadrunner))

(define-app app
  (define-client (counter)
    ;; The browser initializes count once when this button appears.
    (define-reactive count 0)
    ;; The lambda runs on click. Reading count below makes the label follow it.
    `(button (@ (onclick ,(lambda (e) (set! count (+ count 1)))))
       ,count))

  ;; View source at /. The server sends the buttons with their initial labels.
  ;; The browser reuses those buttons and connects the click handlers.
  (define-page (index)
    `(html
       (head (title "Clicks"))
       (body
         ;; Click the first button twice. The second should still read zero.
         (h1 "Independent counters")
         ,(counter)
         ,(counter)
         ;; A one-off view can live directly in the page.
         ,(client
            (define-reactive visible? #f)
            `(button (@ (onclick ,(lambda (e) (set! visible? (not visible?)))))
               ;; Changing visible? makes the browser evaluate this ordinary if again.
               ,(if visible? "Hide" "Show")))))))

(serve app)
