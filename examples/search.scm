;; A read-only search. The latest query wins even if an older call finishes later.
(import (scheme base) (scheme char) (roadrunner))

(define-app app
  ;; The server scans the city names in order. An empty prefix matches the first city.
  (define-service (search query)
    (unless (string? query) (error "Expected a search string"))
    (let ((n (string-length query)))
      (let loop ((cities '("Albuquerque" "Flagstaff" "Phoenix" "Santa Fe" "Tucson")))
        (cond
          ((null? cities) "No matches")
          ;; Check the length before taking a prefix from a shorter city name.
          ((and (<= n (string-length (car cities)))
                (string-ci=? query (substring (car cities) 0 n)))
           (car cities))
          (else (loop (cdr cities)))))))

  (define-client (city-search)
    ;; This browser library provides define-resource and the request controls below.
    (import (reactive resource))
    (define-reactive query "")
    (define (edit! event)
      (undoable (set! query event.target.value)))
    ;; The server renders "Searching…". The browser makes the first request.
    ;; Each edit or undo starts a search and cancels the previous request.
    (define-resource results (search query))
    `(div
       (label "City prefix " (input (@ (value ,query) (oninput ,edit!))))
       ;; Retry repeats the current query even when the input has stayed the same.
       (button (@ (onclick ,(lambda (event) (refresh! results)))) "Retry")
       (button (@ (disabled ,(not (loading? results)))
                  (onclick ,(lambda (event) (cancel! results)))) "Cancel")
       ;; Undo restores the previous query, which starts a fresh search.
       (button (@ (onclick ,(lambda (event) (undo)))) "Undo")
       ;; Read the result only after handling loading, failure and cancellation.
       (output
         ,(cond ((loading? results) "Searching…")
                ((failed? results) "Search failed")
                ((eq? (resource-status results) 'cancelled) "Cancelled")
                (else (resource-value results))))))

  (define-page (index)
    `(html
       (head (title "City search"))
       (body ,(city-search)))))

(serve app)
