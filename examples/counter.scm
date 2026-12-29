(import (scheme base) (roadrunner))

(define counter
  (client-module "/client/counter.mjs"
    (import (scheme base) (ocotillo javascript))
    (define document (js-global "document"))
    (define button (.getElementById document "counter"))
    (define script (.querySelector document "script[data-initial]"))
    (define label (.getAttribute script "data-initial"))
    (define count 0)
    (.addEventListener button "click"
      (lambda (event)
        (set! count (+ count 1))
        (set! button.textContent
              (string-append label " " ((js-global "String") count)))))))

(define app
  (make-app
    (list
      (client-route counter)
      (get "/"
        (lambda (request)
          (sxml-response
            `(html
               (head (title "Counter"))
               (body
                 (button (@ (id "counter")) "0")
                 ,(client-script counter
                    (or (request-query-param request "label") "Clicks"))))))))))

(serve app)
