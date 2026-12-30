;; Try Fail, then Retry. The neighboring counter keeps its own state.
(import (scheme base) (roadrunner))

(define-app app
  (define-client (panel title)
    (define-reactive broken? #f)
    ;; The output element belongs to the surrounding page. Its literal ID
    ;; makes it available to browser code as activity.
    (define (note! text)
      (set! activity.textContent (string-append activity.textContent text)))
    ;; These hooks run once per instance, even if its view renders many times.
    (on-mount (note! "Started "))
    (on-dispose (note! "Stopped "))
    (if broken?
        (error "Panel unavailable")
        `(section
           (h2 ,title)
           (button (@ (onclick ,(lambda (e) (set! broken? #t)))) "Fail"))))

  (define-client (demo)
    (define-reactive attempt 0)
    ;; The fallback can change the parent state to mount a fresh panel.
    (define (recover reason)
      `(button (@ (onclick ,(lambda (e) (set! attempt (+ attempt 1))))) "Retry"))
    `(div
       (p "Attempt " ,(+ 1 attempt))
       ,(boundary recover (keyed attempt (panel "Status")))))

  (define-page (index)
    `(html
       (head (title "Component lifecycle"))
       (body
         (output (@ (id "activity")) "")
         ,(demo)
         ;; This separate view stays interactive while the panel recovers.
         ,(client
            (define-reactive count 0)
            `(button (@ (onclick ,(lambda (e) (set! count (+ count 1)))))
               "Count " ,count))))))

(serve app)
