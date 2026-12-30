;; Run with uv run --extra reactive roadrunner dev examples/components.scm. Each counter owns its own cells.
(import (scheme base) (roadrunner))

(define-app app
  (define-client (counter label)
    ;; Setup runs once per mount. The final expression follows reactive reads.
    ;; In dev, click + and change the button label below. Save to see the
    ;; new label with the same count. Change this zero to reset the counts.
    (define-reactive count 0)
    ;; Copy the starting label so editing the title leaves the original key intact.
    (define-reactive title label)
    (define-reactive locked? #f)
    `(fieldset
       (legend ,(string-append title ": " (number->string count)))
       ;; Try typing while the script is still loading. Hydration keeps the edit.
       ;; bind works both ways. Typing updates title, and title supplies the field value.
       (label "Name " (input (@ (value ,(bind title)))))
       (label (input (@ (type "checkbox") (checked ,(bind locked?)))) " Lock")
       ;; The checkbox writes locked?. The button and message only read it.
       (button (@ (disabled ,locked?)
                  (onclick ,(lambda (e) (set! count (+ count 1)))))
         "+")
       ,(if locked? '(small "Locked") '())))

  (define-page (index)
    `(html
       (head (title "Independent counters"))
       (body
         (h1 "Counters")
         ,(client
            ;; Rename North and click +. Reverse moves that counter with its edits.
            (define-reactive names '("North" "South"))
            ;; A stable key keeps each counter mounted through a reorder.
            (define (row name) (keyed name (counter name)))
            `(div
               (button (@ (onclick ,(lambda (e) (set! names (reverse names))))) "Reverse")
               (button (@ (onclick ,(lambda (e) (set! names (cdr names))))
                          (disabled ,(null? names))) "Remove first")
               ;; A removed key loses its state. Restoring it creates a fresh counter.
               (button (@ (onclick ,(lambda (e) (set! names '("North" "South"))))) "Restore")
               ;; Comma-at inserts each row from the list as a sibling.
               (section ,@(map row names))))
         ;; Spare sits outside the list, so the three list controls leave it alone.
         (aside ,(counter "Spare"))))))

(serve app)
