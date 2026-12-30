;; This demo wires up a button by hand. See clicks.scm for the reactive version.
(import (scheme base) (roadrunner))

;; Compile a standalone browser module once when the server starts.
(define counter
  (client-module "/client/counter.mjs"
    (import (scheme base) (ocotillo javascript))
    ;; Inside client-module, Scheme runs in the browser. The dot calls a DOM method.
    (define document (js-global "document"))
    (define button (.getElementById document "counter"))
    ;; Read the per-request label from the script tag below.
    (define script (.querySelector document "script[data-initial]"))
    (define label (.getAttribute script "data-initial"))
    ;; Each tab starts at zero. Reloading the page creates a fresh count.
    (define count 0)
    (.addEventListener button "click"
      (lambda (event)
        (set! count (+ count 1))
        ;; Write plain text so a label containing HTML stays visible as text.
        (set! button.textContent
              (string-append label " " (number->string count)))))))

;; Serve the shared module and a page that supplies its initial label.
;; Try /?label=Visits and click the button.
(define app
  (make-app
    ;; The browser requests the module at /client/counter.mjs.
    (client-route counter)
    (get "/"
      (lambda (request)
        (sxml-response
          `(html
             (head (title "Counter"))
             (body
               (button (@ (id "counter")) "0")
               ;; Put the label on this page’s script tag so every visitor can share the module.
               ,(client-script counter
                  (or (request-query-param request "label") "Clicks")))))))))

(serve app)
