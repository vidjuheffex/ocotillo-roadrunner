;; Start here for plain HTTP. Follow the link, then try /hello/Ada.
(import (scheme base) (roadrunner))

;; Each route pairs an HTTP method and a path with a request handler.
(define app
  (make-app
    ;; The home page is a quoted list. A tag starts each element.
    (get "/" (lambda (request)
               (sxml-response
                 '(html (head (title "Roadrunner"))
                        (body (h1 "Hello from Scheme")
                              ;; The @ list holds attributes. Following this link sends another GET.
                              (a (@ (href "/hello/world")) "Say hello"))))))
    ;; The path captures one segment. SXML escapes it when rendering the heading.
    (get "/hello/{name}"
         (lambda (request)
           (sxml-response
             ;; Backquote lets the comma insert the name from this request.
             `(html (body (h1 "Hello, " ,(request-path-param request "name")))))))
    ;; POST plain text to /echo to get the same text back.
    (post "/echo" (lambda (request) (text-response (request-body-text request))))))

;; Start listening only after all three routes are in place.
(serve app)
