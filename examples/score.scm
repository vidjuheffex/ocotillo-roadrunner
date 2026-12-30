;; Try Add in two tabs. Reset affects only the tab where you click it.
(import (scheme base) (roadrunner))

(define-app app
  (define-page (index)
    ;; Each tab runs this setup once. Both buttons share its points variable.
    (client
      ;; This import makes string-upcase available in the browser module.
      (import (scheme char))
      (define points 0)
      ;; points is an ordinary variable. Call render! after each change to update the DOM.
      (define (render!)
        (set! score.textContent
              (string-append (string-upcase "score") " " (number->string points))))
      ;; Draw the initial value before the user clicks either button.
      (render!))
    `(html
       (head (title "Score"))
       (body
         ;; The literal ID gives render! its browser reference to this element.
         (output (@ (id "score")) "0")
         ;; Roadrunner attaches these lambdas as listeners. The browser supplies the event.
         (button (@ (onclick ,(lambda (event) (set! points (+ points 1)) (render!)))) "Add")
         (button (@ (onclick ,(lambda (event) (set! points 0) (render!)))) "Reset")))))

(serve app)
