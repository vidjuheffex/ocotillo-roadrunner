;; Click the header counter, then change pages. The header stays mounted.
;; Each page gets a new counter, including when you use Back and Forward.
(import (scheme base) (roadrunner))

(define-app app
  (define-client (counter label)
    (define-reactive count 0)
    `(button (@ (onclick ,(lambda (event) (set! count (+ count 1)))))
       ,label " " ,count))

  ;; Layouts are ordinary procedures. Keep shared components outside main.
  (define (layout title content)
    `(html
       (head (title ,title))
       (body
         (header
           ,(counter "Shared")
           (nav (a (@ (href ,(url-for index))) "Home") " · "
                (a (@ (href ,(url-for notes))) "Notes")))
         ,content)))

  (define-page (index)
    (layout "Home" `(main (h1 "Home") ,(counter "Home"))))

  (define-page (notes)
    (layout "Notes"
      `(main
         (h1 "Notes")
         ,(counter "Notes")
         ;; This inline view belongs only to Notes. Type here, go Home,
         ;; then return. The draft starts empty and the header is unchanged.
         ,(client
            (define-reactive draft "")
            `(section
               (label "Draft " (input (@ (value ,(bind draft)))))
               (output ,draft)))))))

(serve app)
